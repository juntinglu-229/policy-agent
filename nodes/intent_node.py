"""
intent_node — 双层意图识别节点
L1: 关键词黑名单 + 政策关键词快速判定（无 LLM 调用，~0ms）
L2: 正则特征打分取最高分（~0ms）；全 0 时 LLM 兜底（~800ms）
置信度由匹配分数真实计算，不再硬编码。
"""

import re
import time
from typing import Tuple
from nodes.state import AgentState
import config


# ── L1 关键词表 ──────────────────────────────────────────────
_REJECTION_KEYWORDS = set(config.REJECTION_KEYWORDS)

_POLICY_KEYWORDS = {
    "以旧换新",
    "补贴",
    "换新",
    "家电",
    "数码",
    "汽车",
    "政策",
    "申请",
    "条件",
    "流程",
    "金额",
    "标准",
    "手机",
    "电视",
    "冰箱",
    "洗衣机",
    "空调",
    "平板",
    "消费券",
    "活动",
}

# ── L2 意图正则表（正则, 权重）──────────────────────────────
# 权重用于解决跨意图歧义，例如「15000元预算，想买冰箱和手机，哪种方案补贴最多」
# 同时命中 CALCULATION(\d+元) 与 RECOMMENDATION(预算/方案) —— 预算权重更高。
_INTENT_PATTERNS = {
    "CALCULATION": [
        (r"补贴.*多少钱", 1),
        (r"能.{0,4}补.{0,4}多少", 1),
        (r"计算", 1),
        (r"测算", 1),
        (r"\d+元", 1),
    ],
    "DATA_QUERY": [
        (r"型号", 2),
        (r"品牌", 2),
        (r"参数", 2),
        (r"支持.*品牌", 1),
        (r"适用.*产品", 1),
        (r"销售企业|参与企业|参与门店", 2),
        (r"规格", 1),
        (r"能效等级", 1),
    ],
    "RECOMMENDATION": [
        (r"推荐", 1),
        (r"建议", 1),
        (r"最[优好]", 1),
        (r"方案", 1),
        (r"预算", 3),
        (r"选.*还是", 1),
        (r"(怎么|如何).{0,4}(买|选|搭配)", 2),
    ],
    "COMPLEX": [
        (r"对比", 1),
        (r"区别", 1),
        (r"比较", 1),
        (r"不同", 1),
        (r"变化", 1),
        (r"差异", 1),
        (r"有什么", 1),
        (r"同时使用|同时享受|叠加|一起用", 2),
    ],
    "POLICY_QA": [
        (r"补贴标准", 1),
        (r"标准", 1),
        (r"细则", 1),
        (r"如何", 1),
        (r"怎么", 1),
        (r"流程", 1),
        (r"条件", 1),
        (r"范围", 1),
        (r"什么时候", 1),
        (r"在哪", 1),
        (r"上限", 1),
        (r"比例", 1),
        (r"是什么", 1),
        (r"目标", 1),
        (r"哪些", 1),
        (r"包含", 1),
        (r"材料", 1),
        (r"是否", 1),
        (r"多久", 1),
        (r"截止", 1),
        (r"限制", 1),
        (r"多少补贴", 1),
        (r"需要.*吗|要不要|可以.*吗", 1),
        (r"最高.{0,6}(多少|补贴|补)", 2),
    ],
}

# 置信度最低阈值：从 config.CONFIDENCE_THRESHOLD 读取，统一管理
CONFIDENCE_THRESHOLD = getattr(config, "CONFIDENCE_THRESHOLD", 0.4)


def intent_node(state: AgentState) -> dict:
    """
    意图识别节点：输入 question，输出 intent_type / intent_confidence /
    should_reject / rejection_reason。
    """
    t0 = time.time()
    question = state["question"]
    path = list(state.get("node_path", []))
    path.append("intent")

    # ── L1: 安全检查 ───────────────────────────────────────
    for kw in _REJECTION_KEYWORDS:
        if kw in question:
            return {
                "intent_type": None,
                "intent_confidence": 0.0,
                "should_reject": True,
                "rejection_reason": f"检测到敏感词：{kw}",
                "node_path": path,
                "timings": {
                    **state.get("timings", {}),
                    "intent_ms": (time.time() - t0) * 1000,
                },
            }

    # ── L1: 领域相关性快判 ─────────────────────────────────
    has_keyword = any(kw in question for kw in _POLICY_KEYWORDS)
    if not has_keyword:
        # 尝试 LLM 兜底（只在关键词全未命中时调用）
        relevant = _llm_relevance_check(question)
        if not relevant:
            return {
                # 拒绝即无意图：route_after_intent 按 should_reject 优先路由，
                # 不依赖 intent_type；置 None 避免前端误显示"政策问答"标签
                "intent_type": None,
                "intent_confidence": 0.0,
                "should_reject": True,
                "rejection_reason": "问题似乎与政策无关",
                "node_path": path,
                "timings": {
                    **state.get("timings", {}),
                    "intent_ms": (time.time() - t0) * 1000,
                },
            }

    # ── L2: 正则打分 ────────────────────────────────────────
    intent_type, confidence = _l2_routing(question)

    return {
        "intent_type": intent_type,
        "intent_confidence": confidence,
        "should_reject": False,
        "rejection_reason": None,
        "node_path": path,
        "timings": {**state.get("timings", {}), "intent_ms": (time.time() - t0) * 1000},
    }


# ── 内部函数 ─────────────────────────────────────────────────


def _l2_routing(question: str) -> Tuple[str, float]:
    """正则加权打分 → 返回 (intent_type, confidence)

    置信度公式（修订）：单条命中 = 0.45，之后每多 1 分 +0.15，上限 0.95。
      0 hits → LLM 兜底（走 _llm_routing）
      1 hit  → 0.45（≥ 阈值 0.4，不再被误丢进 fallback）
      2 hits → 0.60（与旧断言「推荐最划算的方案」=0.6 兼容）
      3 hits → 0.75 / 4 hits → 0.90 / ≥5 → 0.95
    """
    scores: dict[str, float] = {}
    for intent, patterns in _INTENT_PATTERNS.items():
        scores[intent] = sum((w if re.search(p, question) else 0) for p, w in patterns)

    max_score = max(scores.values())
    if max_score == 0:
        # 正则全未命中，调 LLM
        return _llm_routing(question)

    best = max(scores, key=scores.get)  # type: ignore[arg-type]
    # 置信度：0.45 + 0.15*(score-1)，避免 1 命中掉到阈值 0.4 以下
    confidence = min(0.45 + 0.15 * (max_score - 1), 0.95)
    return best, round(confidence, 3)


def _llm_relevance_check(question: str) -> bool:
    """仅在关键词全未命中时调用；返回 True 表示相关"""
    try:
        from llm_client import get_llm_client

        llm = get_llm_client()
        resp = llm.chat(
            [
                {
                    "role": "user",
                    "content": f'判断以下问题是否与"消费品以旧换新政策"相关，只回答"是"或"否"。\n问题：{question}',
                }
            ]
        )
        r = (resp or "").strip()
        if r.startswith("抱歉"):
            # llm.chat() 失败路径的话术（吞异常后返回），视为 LLM 不可用 → 保守放行
            return True
        return "是" in r
    except Exception:
        return True  # LLM 失败时保守策略：认为相关


def _llm_routing(question: str) -> Tuple[str, float]:
    """正则全未命中时调用 LLM 判断意图"""
    intent_desc = "\n".join(f"{k}: {v}" for k, v in config.INTENT_TYPES.items())
    try:
        from llm_client import get_llm_client

        llm = get_llm_client()
        resp = llm.chat(
            [
                {
                    "role": "user",
                    "content": f"请判断以下问题属于哪类需求，只回答类型代码（如 POLICY_QA）。\n"
                    f"问题：{question}\n类型：\n{intent_desc}",
                }
            ]
        ).strip()
        for k in config.INTENT_TYPES:
            if k in resp:
                return k, 0.65  # LLM 兜底置信度固定 0.65，高于阈值 0.4 但低于正则高分
        return "POLICY_QA", 0.5
    except Exception:
        return "POLICY_QA", 0.5
