"""
Web服务 - FastAPI后端接口
企业级政策咨询智能体API
"""

from fastapi import FastAPI, HTTPException, APIRouter, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uvicorn
import time
import os
import json
import asyncio
import threading
from collections import defaultdict
from datetime import datetime, timedelta
import hashlib

AGENT_MODE = os.getenv("POLICY_AGENT_MODE", "agent").lower()
if AGENT_MODE not in {"agent", "evidence", "online_evaluation", "online_assisted"}:
    raise RuntimeError("POLICY_AGENT_MODE 只支持 agent、evidence、online_evaluation 或 online_assisted")

def agent_unavailable_detail():
    return ("当前为本机离线证据模式；通用 Agent 和模型未启用。历史政策请使用 /api/answer。"
            if AGENT_MODE in ("evidence","online_evaluation","online_assisted") else "智能体未初始化")

# 创建FastAPI应用
app = FastAPI(
    title="问政济南 - 政务政策咨询智能体 API",
    version="2.0.0",
    description="基于 LangGraph 多智能体编排：双层意图识别、混合检索、工具链计算、智能推荐",
)

# 配置CORS - 优化版
ALLOWED_ORIGINS = [
    "http://localhost:5173",  # Vite开发服务器
    "http://localhost:8000",  # FastAPI
    "http://127.0.0.1:5173",
    "http://127.0.0.1:8000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,  # 限制允许的源
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],  # 只允许必要的方法
    allow_headers=["*"],
    max_age=3600,  # 预检请求缓存1小时
)

# 全局智能体实例
agent = None

# 创建API路由器
api_router = APIRouter(prefix="/api")

# 限流器:基于IP的简单限流
rate_limit_store = defaultdict(list)
RATE_LIMIT = 60  # 每分钟最多60次请求
RATE_WINDOW = 60  # 60秒窗口

# 新增：请求去重缓存（防止短时间内重复查询）
request_processing = {}  # {request_hash: timestamp}
REQUEST_DEDUP_WINDOW = 3  # 3秒内的相同请求视为重复
_request_lock = threading.Lock()  # 保护 check-then-set 原子性（事件循环+线程池双路径）


def get_request_hash(question: str, location: Optional[dict] = None) -> str:
    """生成请求的唯一标识"""
    cache_key = question.strip().lower()
    if location and location.get("city"):
        cache_key += f"_{location['city']}"
    return hashlib.md5(cache_key.encode()).hexdigest()


def _safe_docs_path(p: str) -> str:
    """校验路径必须在 DOCS_DIR 内且是文件，防止路径穿越（relative_to 严格包含）

    每次调用现读 config.DOCS_DIR，便于测试 mock。
    """
    import pathlib as _pathlib
    import config

    allowed_base = _pathlib.Path(config.DOCS_DIR).resolve()
    if not p or not p.strip():
        raise HTTPException(status_code=400, detail="路径不能为空")
    resolved = (allowed_base / p).resolve()
    try:
        resolved.relative_to(allowed_base)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"非法路径：{p}")
    if not resolved.is_file():
        raise HTTPException(
            status_code=400, detail=f"非法路径（文件不存在或为目录）：{p}"
        )
    return str(resolved)


def is_duplicate_request(request_hash: str) -> bool:
    """检查是否是重复请求（线程安全：锁保护清理→检查→写入的原子性）"""
    now = time.time()

    with _request_lock:
        # 清理过期的处理记录
        expired_keys = [
            k for k, v in request_processing.items() if now - v > REQUEST_DEDUP_WINDOW
        ]
        for k in expired_keys:
            del request_processing[k]

        # 检查是否正在处理
        if request_hash in request_processing:
            elapsed = now - request_processing[request_hash]
            if elapsed < REQUEST_DEDUP_WINDOW:
                print(f"[去重] 检测到{elapsed:.2f}秒内的重复请求，已拦截")
                return True

        # 记录新请求
        request_processing[request_hash] = now
        return False


def _release_request(request_hash: str) -> None:
    """请求结束清理：持锁移除处理标记（与 is_duplicate_request 的 check-then-set 互斥）"""
    with _request_lock:
        request_processing.pop(request_hash, None)


async def check_rate_limit(request: Request):
    """限流检查"""
    client_ip = request.client.host
    now = datetime.now()

    # 清理过期记录
    rate_limit_store[client_ip] = [
        ts
        for ts in rate_limit_store[client_ip]
        if (now - ts).total_seconds() < RATE_WINDOW
    ]

    # 检查是否超限
    if len(rate_limit_store[client_ip]) >= RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"请求过于频繁,每{RATE_WINDOW}秒最多{RATE_LIMIT}次请求",
        )

    # 记录本次请求
    rate_limit_store[client_ip].append(now)


@app.on_event("startup")
async def startup_event():
    """启动时初始化智能体"""
    global agent
    if AGENT_MODE in ("evidence","online_evaluation","online_assisted"):
        print("本机离线证据模式：跳过 Agent、BGE 和 FAISS 初始化。")
        return
    from agent import PolicyAgent
    print("正在初始化政策咨询智能体...")
    agent = PolicyAgent()
    agent.initialize(force_rebuild=False)
    print("智能体初始化完成！")


# 请求模型
class LocationInfo(BaseModel):
    """地理位置信息"""

    province: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    latitude: Optional[float] = None  # 纬度
    longitude: Optional[float] = None  # 经度


class QuestionRequest(BaseModel):
    question: str
    return_sources: bool = True
    location: Optional[LocationInfo] = None  # 新增位置信息


class EvalCase(BaseModel):
    question: str
    expected_keywords: List[str] = []


class EvalRequest(BaseModel):
    cases: List[EvalCase]


# 响应模型
class BatchQuestionRequest(BaseModel):
    questions: List[str]


class ApplianceEstimateRequest(BaseModel):
    product_category: str
    purchase_amount: float
    energy_level: str
    purchase_date: str


class AnswerResponse(BaseModel):
    question: str
    answer: str
    confidence: float
    intent_type: Optional[str] = None
    rejected: bool = False
    sources: Optional[List[dict]] = []
    recommendation: Optional[dict] = None  # 推荐详情
    algorithm: Optional[str] = None  # 算法类型（dp/greedy）
    is_optimal: Optional[bool] = None  # 是否全局最优
    node_path: Optional[List[str]] = None  # 执行轨迹（前端 TracePanel）
    timings: Optional[dict] = None  # 各节点耗时
    token_usage: Optional[dict] = None  # token 用量与成本（含 cost_cny）


# 已由lifespan初始化


# 根路径由静态前端提供


@api_router.get("/health")
async def health_check():
    """健康检查"""
    kb_ready = False
    kb_doc_count = 0

    if agent is not None:
        try:
            stats = await asyncio.to_thread(agent.kb.get_stats)
            kb_ready = stats.get("total_documents", 0) > 0
            kb_doc_count = stats.get("total_documents", 0)
        except:
            kb_ready = False

    assistance={"state":"disabled","transport":"none","external_connection_verified":False,
                "confirmation_required":True,"budget_limit_micro_yuan":0,"ledger_state":"not_applicable"}
    if AGENT_MODE=="online_assisted":
        from policy_online_assisted import local_status
        assistance=await asyncio.to_thread(local_status)
    elif AGENT_MODE=="online_evaluation":
        assistance={**assistance,"state":"frozen_evaluation"}
    return {
        "assistance": assistance,
        "status": "healthy" if agent is not None or AGENT_MODE in ("evidence","online_evaluation","online_assisted") else "initializing",
        "mode": AGENT_MODE if AGENT_MODE in ("online_evaluation","online_assisted") else "offline_evidence" if AGENT_MODE == "evidence" else "agent",
        "agent_ready": agent is not None,
        "kb_ready": kb_ready,
        "kb_doc_count": kb_doc_count,
    }



class EvidenceFacts(BaseModel):
    product_category: str | None = Field(default=None, max_length=100)
    purchase_date: str | None = Field(default=None, max_length=40)
    energy_level: str | None = Field(default=None, max_length=40)
    purchase_amount: float | None = Field(default=None, allow_inf_nan=False, strict=True)

class EvidenceRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2048)
    mode: str = Field(default="estimate", pattern="^(estimate|documents)$")
    facts: EvidenceFacts | None = None

class EvidenceResponse(BaseModel):
    schema_version: str = Field(alias="schema")
    status: str
    summary: str
    question: str
    mode: str
    assessed_on: str
    inputs: dict
    follow_up: list[dict]
    historical_amount: int | float | None
    formula: dict | None
    eligibility: dict
    validity: dict
    sources: list[dict]
    operations: list[dict]
    limitations: list[str]
    evidence_id: str
    audit_schema: str
    audit_digest: str
    request: dict
    field_provenance: dict
    source_integrity: dict

@api_router.post("/evidence/query", response_model=EvidenceResponse)
async def policy_evidence_query(request: EvidenceRequest):
    from policy_evidence import answer_evidence
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="请输入政策问题")
    facts=request.facts.model_dump(exclude_none=True) if request.facts else {}
    return await asyncio.to_thread(answer_evidence,request.question,request.mode,facts)


from product_answer_api import ProductAnswerRequest, ProductAnswerResponse, build_product_answer

class PolicyLibraryQuery(BaseModel):
    model_config=ConfigDict(extra="forbid")
    question: str=Field(min_length=1,max_length=2048,strict=True)

@api_router.post("/policy-library/query")
async def local_policy_library(request: PolicyLibraryQuery):
    """Read-only deterministic source catalogue. Never invoke online consultation guidance."""
    if not request.question.strip():
        raise HTTPException(status_code=400,detail="Please enter a policy source query")
    local=await asyncio.to_thread(build_product_answer,ProductAnswerRequest(question=request.question,mode="documents"))
    return {"sources":local["sources"],"local_only":True}

class AssistedTicket(BaseModel):
    ticket: str = Field(min_length=32, max_length=32)

class AssistedConfirmation(AssistedTicket):
    digest: str = Field(min_length=64, max_length=64)

@api_router.post("/assist/preview")
async def assisted_preview(request: ProductAnswerRequest):
    if AGENT_MODE != "online_assisted":
        raise HTTPException(status_code=503, detail="在线辅助未启用；本地政策咨询仍可用。")
    from policy_online_assisted import preview
    local = await asyncio.to_thread(build_product_answer, request)
    return await asyncio.to_thread(preview, request, local)

@api_router.post("/assist/confirm")
async def assisted_confirm(request: AssistedConfirmation):
    if AGENT_MODE != "online_assisted":
        raise HTTPException(status_code=503, detail="在线辅助未启用；本地政策咨询仍可用。")
    from policy_online_assisted import confirm
    return await asyncio.to_thread(confirm, request.ticket, request.digest)

@api_router.post("/assist/cancel")
async def assisted_cancel(request: AssistedTicket):
    from policy_online_assisted import cancel
    await asyncio.to_thread(cancel, request.ticket)
    return {"state": "cancelled"}

@api_router.post("/answer", response_model=ProductAnswerResponse)
async def product_answer_query(request: ProductAnswerRequest):
    if not request.question.strip():
        raise HTTPException(status_code=400,detail="请输入政策问题")
    result=await asyncio.to_thread(build_product_answer,request)
    if AGENT_MODE=="online_evaluation":
        from policy_online_guidance import guide
        try:result["online_guidance"]=await asyncio.to_thread(guide,request,result)
        except Exception:result["online_guidance"]={"state":"fallback","code":"service_unavailable"}
    return result


class EvidenceReplayRequest(BaseModel):
    evidence: dict

@api_router.post("/evidence/replay")
async def policy_evidence_replay(request: EvidenceReplayRequest):
    from policy_year_version import SCHEMA,replay_version_audit
    if request.evidence.get("audit_schema")==SCHEMA:return await asyncio.to_thread(replay_version_audit,request.evidence)
    from policy_audit import replay_audit
    from policy_evidence import answer_evidence
    return await asyncio.to_thread(replay_audit,request.evidence,answer_evidence)

@api_router.post("/service/appliance-estimate")
async def appliance_service_estimate(request: ApplianceEstimateRequest):
    """Return a transparent estimate using the configured appliance rules."""
    if not request.product_category.strip():
        raise HTTPException(status_code=400, detail="请选择产品品类")
    if request.energy_level not in {"1级能效", "1级水效", "不限", "2级能效", "无能效"}:
        raise HTTPException(status_code=400, detail="请选择有效的能效或水效等级")
    if request.purchase_amount <= 0 or request.purchase_amount > 10000000:
        raise HTTPException(status_code=400, detail="购买金额必须大于0且不超过1000万元")
    try:
        purchase_date = datetime.strptime(request.purchase_date, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="购买日期格式应为 YYYY-MM-DD") from exc

    from tools import SubsidyCalculator

    from policy_provenance import public_appliance_estimate
    calculator = SubsidyCalculator()
    result = public_appliance_estimate(calculator,
        request.purchase_amount,
        category=request.product_category,
        energy_level=request.energy_level,
        purchase_date=purchase_date,
    )
    source = result.get("policy_source", "")
    source_file = result.get("source_file", "")
    if result.get("kind") == "historical_rule_result":
        policy_status = (
            f"按保存的适用规则估算，属于{result.get('category_group', '相应品类')}。"
            "实际资格、产品目录及名额需官方确认；本结果不代表当前可申请。"
        )
        qualification = result.get("qualification_deadline")
        invoice = result.get("invoice_deadline")
        delivery = result.get("delivery_deadline")
        if qualification and invoice and delivery:
            application_status = (
                f"保存的规则期限：资格券使用截止 {qualification}；发票开具截止 {invoice}；"
                f"交货、安装及签收截止 {delivery}。不代表当前可申请。"
            )
        else:
            application_status = "归档规则未保存完整申请期限，请查阅当时官方公告；不代表当前可申请。"
    else:
        policy_status = result.get("policy_status", "当前规则无法确认适用资格。")
        application_status = "请先核实日期、品类及能效/水效条件；系统未接入资格核验和资金余额。"
    return {
        "product_category": request.product_category,
        "purchase_amount": request.purchase_amount,
        "energy_level": request.energy_level,
        "purchase_date": request.purchase_date,
        "subsidy": result.get("subsidy"),
        "calculation": result["calculation"],
        "actual_rate": result.get("actual_rate"),
        "max_subsidy": result.get("max_subsidy"),
        "minimum_purchase": result.get("minimum_purchase"),
        "eligible": result.get("eligible"),
        "missing_fields": result.get("missing_fields", []),
        "category_group": result.get("category_group"),
        "policy_status": policy_status,
        "policy_source": source,
        "policy_provenance": result.get("policy_provenance"),
        "source_file": source_file,
        "source_url": result.get("source_url"),
        "qualification_url": result.get("qualification_url"),
        "qualification_deadline": result.get("qualification_deadline"),
        "invoice_deadline": result.get("invoice_deadline"),
        "delivery_deadline": result.get("delivery_deadline"),
        "application_status": application_status,
    }


@api_router.get("/geocode")
async def reverse_geocode(lat: float, lon: float):
    """逆地理编码：根据经纬度获取地址信息"""
    import httpx

    try:
        # 调用高德地图API（使用免费的开放API）
        async with httpx.AsyncClient() as client:
            # 使用开放的nominatim服务（OpenStreetMap）
            response = await client.get(
                f"https://nominatim.openstreetmap.org/reverse",
                params={
                    "format": "json",
                    "lat": lat,
                    "lon": lon,
                    "zoom": 10,
                    "addressdetails": 1,
                    "accept-language": "zh-CN",
                },
                headers={"User-Agent": "PolicyConsultantApp/1.0"},
            )

            if response.status_code == 200:
                data = response.json()
                address = data.get("address", {})

                # 提取省市信息
                province = address.get("state") or address.get("province") or ""
                city = (
                    address.get("city")
                    or address.get("town")
                    or address.get("county")
                    or ""
                )
                district = address.get("suburb") or address.get("district") or ""

                return {
                    "success": True,
                    "province": province,
                    "city": city,
                    "district": district,
                }
            else:
                return {"success": False, "message": "逆地理编码失败"}
    except Exception as e:
        print(f"逆地理编码错误: {str(e)}")
        return {"success": False, "message": str(e)}


@api_router.post("/query", response_model=AnswerResponse)
async def query(request: QuestionRequest, http_request: Request):
    """
    单个问题咨询（企业级）
    支持地理位置优化
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    await check_rate_limit(http_request)

    if not request.question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")

    # 处理位置信息
    user_location = None
    if request.location:
        user_location = {
            "province": request.location.province,
            "city": request.location.city,
            "district": request.location.district,
        }

    # 检查是否为重复请求
    request_hash = get_request_hash(request.question, user_location)
    if is_duplicate_request(request_hash):
        print(f"[去重] 拦截重复请求: {request.question[:30]}...")
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试")

    try:
        start_time = time.time()

        result = agent.query(
            request.question,
            return_sources=request.return_sources,
            user_location=user_location,
        )
        latency = time.time() - start_time

        # 处理完成后移除请求标记
        _release_request(request_hash)

        return AnswerResponse(
            question=request.question,
            answer=result["answer"],
            confidence=result["confidence"],
            intent_type=result.get("intent_type"),
            rejected=result.get("rejected", False),
            sources=result.get("sources", []),
            recommendation=result.get("recommendation"),  # 添加推荐详情
            algorithm=result.get("algorithm"),  # 算法类型
            is_optimal=result.get("is_optimal"),  # 是否最优
            node_path=result.get("node_path"),
            timings=result.get("timings"),
            token_usage=result.get("token_usage"),
        )
    except HTTPException:
        # 重新抛出HTTP异常（包括429去重错误）
        _release_request(request_hash)
        raise
    except Exception as e:
        # 出错时也移除请求标记
        _release_request(request_hash)
        raise HTTPException(status_code=500, detail=f"处理问题时出错: {str(e)}")


@api_router.post("/batch_query")
async def batch_query(request: BatchQuestionRequest):
    """
    批量问题咨询
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    if not request.questions:
        raise HTTPException(status_code=400, detail="问题列表不能为空")

    try:
        results = agent.batch_query(request.questions)
        return {
            "results": [
                {
                    "question": q,
                    "answer": r["answer"],
                    "confidence": r["confidence"],
                    "sources": r.get("sources", []),
                }
                for q, r in zip(request.questions, results)
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"批量处理问题时出错: {str(e)}")


@api_router.post("/evaluate")
async def evaluate(request: EvalRequest):
    """
    评测接口：计算准确率与平均响应时间（粗略基于关键词命中）
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    if not request.cases:
        raise HTTPException(status_code=400, detail="评测用例不能为空")
    try:
        eval_result = agent.evaluate(
            [
                {"question": c.question, "expected_keywords": c.expected_keywords}
                for c in request.cases
            ]
        )
        return eval_result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"评测时出错: {str(e)}")


@api_router.get("/history")
async def get_history():
    """
    获取对话历史
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    return {"history": agent.get_conversation_history()}


@api_router.post("/clear_history")
async def clear_history():
    """
    清空对话历史
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    agent.clear_history()
    return {"message": "对话历史已清空"}


@api_router.post("/rebuild_kb")
async def rebuild_knowledge_base():
    """
    重建知识库（用于政策更新）
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    try:
        await asyncio.to_thread(agent.initialize, force_rebuild=True)
        return {"message": "知识库重建成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"重建知识库时出错: {str(e)}")


@api_router.get("/metrics")
async def get_metrics():
    """获取性能指标"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    return agent.get_metrics()


@api_router.get("/kb_stats")
async def get_kb_stats():
    """获取知识库统计信息"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    try:
        stats = await asyncio.to_thread(agent.kb.get_stats)
        return stats
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"获取知识库统计信息时出错: {str(e)}"
        )


@api_router.get("/policies")
async def list_policies(q: Optional[str] = None, top_k: int = 10):
    """
    列出/检索政策文档
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    try:
        query = q.strip() if q else "以旧换新"
        results = await asyncio.to_thread(agent.kb.search_with_score, query, top_k=top_k)
        # search_with_score 返回的是 FAISS L2 距离（越小越近），转换成 0~1 相似度再给前端
        import math

        return {
            "policies": [
                {
                    "source": doc.metadata.get("source", "Unknown"),
                    "similarity": round(math.exp(-max(float(score), 0.0)), 4),
                    "snippet": doc.page_content[:200],
                }
                for doc, score in results
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"检索政策文档时出错: {str(e)}")


@api_router.post("/sync_policies")
async def sync_policies():
    """
    增量同步政策库：新增文件增量入库，检测到修改则重建索引
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    try:
        await asyncio.to_thread(agent.kb.sync_knowledge_base, force_rebuild_on_modified=True)
        return {"message": "政策库同步完成"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"同步政策库时出错: {str(e)}")


@api_router.post("/compare_policies")
async def compare_policies(file_a: str, file_b: str):
    """
    传入两个相对文档目录（DOCS_DIR）的文件路径，返回简要差异
    """
    try:
        file_a = _safe_docs_path(file_a)
        file_b = _safe_docs_path(file_b)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"路径校验失败: {e}")
    try:
        from document_loader import DocumentLoader
        import difflib, os

        loader = DocumentLoader()
        # 读取文本
        text_a = loader.load_document(file_a)
        text_b = loader.load_document(file_b)
        if not text_a or not text_b:
            raise HTTPException(status_code=400, detail="文件内容为空或不可读取")
        diff_lines = list(
            difflib.unified_diff(
                text_a.splitlines(),
                text_b.splitlines(),
                fromfile=os.path.basename(file_a),
                tofile=os.path.basename(file_b),
                lineterm="",
            )
        )[:200]
        return {"from": file_a, "to": file_b, "diff_preview": diff_lines}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"版本对比失败: {str(e)}")


# === 知识库手动微调与T+0入口 ===
@api_router.post("/kb/index_file")
async def kb_index_file(file_path: str):
    """单文件快速入库（T+0），传入绝对或相对路径"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    try:
        safe_path = _safe_docs_path(file_path)
        result = await asyncio.to_thread(agent.kb.index_file, safe_path)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"单文件入库失败: {str(e)}")


@api_router.get("/kb/boosts")
async def kb_get_boosts():
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    return agent.kb.get_boosts()


@api_router.post("/kb/boost")
async def kb_set_boost(target_type: str, key: str, weight: float):
    """设置boost权重：target_type=source/category，weight建议0~1"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    try:
        boosts = agent.kb.set_boost(target_type, key, weight)
        return {"message": "boost更新成功", "boosts": boosts}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"设置boost失败: {str(e)}")


@api_router.delete("/kb/boost")
async def kb_clear_boost(target_type: str, key: str):
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())
    try:
        boosts = agent.kb.clear_boost(target_type, key)
        return {"message": "boost已移除", "boosts": boosts}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"移除boost失败: {str(e)}")


# ========== 新增: 插件功能API ==========
class KeywordExtractRequest(BaseModel):
    text: str
    extract_types: List[str] = ["keywords", "amounts", "dates", "entities"]
    top_k: int = 10


class PolicyCompareRequest(BaseModel):
    policies: List[dict]
    comparison_type: str = "summary"  # full|key_changes|summary


class DataValidateRequest(BaseModel):
    data: dict
    validation_type: str = "user_input"  # user_input|policy_data|calculation_result
    strict_mode: bool = False


@api_router.post("/plugins/keyword_extract")
async def keyword_extract(request: KeywordExtractRequest):
    """关键词提取插件API"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    try:
        if not agent.plugin_manager:
            raise HTTPException(status_code=501, detail="插件系统未启用")

        agent.plugin_manager.load_plugin("keyword_extractor")
        result = agent.plugin_manager.execute_plugin(
            "keyword_extractor",
            {
                "text": request.text,
                "extract_types": request.extract_types,
                "top_k": request.top_k,
            },
        )

        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"关键词提取失败: {str(e)}")


@api_router.post("/plugins/policy_compare")
async def policy_compare(request: PolicyCompareRequest):
    """政策对比插件API"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    try:
        if not agent.plugin_manager:
            raise HTTPException(status_code=501, detail="插件系统未启用")

        agent.plugin_manager.load_plugin("policy_comparator")
        result = agent.plugin_manager.execute_plugin(
            "policy_comparator",
            {"policies": request.policies, "comparison_type": request.comparison_type},
        )

        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"政策对比失败: {str(e)}")


@api_router.post("/plugins/data_validate")
async def data_validate(request: DataValidateRequest):
    """数据验证插件API"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    try:
        if not agent.plugin_manager:
            raise HTTPException(status_code=501, detail="插件系统未启用")

        agent.plugin_manager.load_plugin("data_validator")
        result = agent.plugin_manager.execute_plugin(
            "data_validator",
            {
                "data": request.data,
                "validation_type": request.validation_type,
                "strict_mode": request.strict_mode,
            },
        )

        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"数据验证失败: {str(e)}")


@api_router.get("/plugins/list")
async def list_plugins():
    """获取可用插件列表"""
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    try:
        if not agent.plugin_manager:
            raise HTTPException(status_code=501, detail="插件系统未启用")

        return {
            "plugins": [
                {
                    "name": "keyword_extractor",
                    "display_name": "关键词提取",
                    "description": "智能提取文本关键词、金额、日期、实体",
                    "category": "功能扩展",
                },
                {
                    "name": "policy_comparator",
                    "display_name": "政策对比",
                    "description": "对比多个政策文档的差异和变更",
                    "category": "功能扩展",
                },
                {
                    "name": "data_validator",
                    "display_name": "数据验证",
                    "description": "验证用户输入、政策数据的合法性",
                    "category": "功能扩展",
                },
                {
                    "name": "query_optimizer",
                    "display_name": "查询优化",
                    "description": "优化用户查询，提升检索准确率",
                    "category": "性能增强",
                },
                {
                    "name": "result_ranker",
                    "display_name": "结果排序",
                    "description": "多维度智能排序检索结果",
                    "category": "性能增强",
                },
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取插件列表失败: {str(e)}")


@api_router.get("/stream_query")
async def stream_query(
    request: Request,
    question: str,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
):
    """
    流式输出接口（SSE）
    前端通过 EventSource 连接
    支持地理位置参数
    """
    if agent is None:
        raise HTTPException(status_code=503, detail=agent_unavailable_detail())

    await check_rate_limit(request)

    if not question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")

    # 处理位置信息
    user_location = None
    if city:  # 至少需要城市信息
        user_location = {
            "province": province or "山东省",
            "city": city,
            "district": district,
        }

    # 检查是否为重复请求
    request_hash = get_request_hash(question, user_location)
    if is_duplicate_request(request_hash):
        print(f"[去重] 拦截重复请求: {question[:30]}...")
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试")

    async def generate():
        try:
            # 真流式：把同步 generator 放到线程里，通过 asyncio.Queue 回传，不阻塞事件循环
            import asyncio

            q = asyncio.Queue()

            def produce():
                for event in agent.query_stream(question, user_location):
                    q.put_nowait(event)
                q.put_nowait(None)  # 结束标记

            loop = asyncio.get_event_loop()
            # 在默认线程池跑 producer
            fut = loop.run_in_executor(None, produce)

            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=300)  # 5分钟超时
                except asyncio.TimeoutError:
                    yield f"data: {json.dumps({'type': 'error', 'message': '处理超时'}, ensure_ascii=False)}\n\n"
                    break

                if event is None:
                    break

                if event["type"] == "chunk":
                    yield f"data: {json.dumps({'type': 'chunk', 'content': event['content']}, ensure_ascii=False)}\n\n"
                elif event["type"] == "complete":
                    yield f"data: {json.dumps({'type': 'complete', 'result': event['result']}, ensure_ascii=False)}\n\n"
                else:
                    yield f"data: {json.dumps({'type': event['type'], 'message': event.get('message', '')}, ensure_ascii=False)}\n\n"

            await fut

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        finally:
            # 正常结束/异常/客户端断开（GeneratorExit）都释放去重标记（幂等 pop）
            _release_request(request_hash)

    return StreamingResponse(generate(), media_type="text/event-stream")


# 挂载API路由
app.include_router(api_router)

# 挂载静态文件（必须在最后）
if os.path.isdir("intelli-policy/dist"):
    app.mount(
        "/", StaticFiles(directory="intelli-policy/dist", html=True), name="frontend"
    )

if __name__ == "__main__":
    print("启动企业级政策咨询智能体服务...")
    print("访问 http://localhost:8000 查看API文档")
    print("访问 http://localhost:8000/docs 查看交互式API文档")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
