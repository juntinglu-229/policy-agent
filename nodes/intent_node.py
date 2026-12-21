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
    "以旧换新", "补贴", "换新", "家电", "数码", "汽车", "政策",
    "申请", "条件", "流程", "金额", "标准", "手机", "电视",
    "冰箱", "洗衣机", "空调", "平板", "消费券", "活动",
}

# ── L2 意图正则表 ────────────────────────────────────────────
_INTENT_PATTERNS = {
    "CALCULATION": [
        r"补贴.*多少钱", r"能.*补.*多少", r"最[高多].*补贴",
        r"\d+元", r"计算", r"测算",
    ],
    "DATA_QUERY": [
        r"型号", r"品牌", r"参数", r"哪些.*可以",
        r"支持.*品牌", r"适用.*产品",
    ],
    "RECOMMENDATION": [
        r"推荐", r"建议", r"最[优好]", r"怎么.*划算",
        r"选.*还是", r"方案",
    ],
    "COMPLEX": [
        r"对比", r"区别", r"比较", r".*和.*有什么",
        r"不同.*政策",
    ],
    "POLICY_QA": [
        r"补贴标准", r"标准", r"细则", r"如何.*申请",
        r"流程", r"条件", r"范围", r"什么.*时候",
        r"在哪", r"怎么.*办",
    ],
}

# 置信度最低阈值：低于此值路由到 fallback
CONFIDENCE_THRESHOLD = 0.4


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
                "timings": {**state.get("timings", {}),
                            "intent_ms": (time.time() - t0) * 1000},
            }

    # ── L1: 领域相关性快判 ─────────────────────────────────
    has_keyword = any(kw in question for kw in _POLICY_KEYWORDS)
    if not has_keyword:
        # 尝试 LLM 兜底（只在关键词全未命中时调用）
        relevant = _llm_relevance_check(question)
        if not relevant:
            return {
                "intent_type": "POLICY_QA",   # 给个默认值让 fallback 分支能处理
                "intent_confidence": 0.1,
                "should_reject": True,
                "rejection_reason": "问题似乎与政策无关",
                "node_path": path,
                "timings": {**state.get("timings", {}),
                            "intent_ms": (time.time() - t0) * 1000},
            }

    # ── L2: 正则打分 ────────────────────────────────────────
    intent_type, confidence = _l2_routing(question)

    return {
        "intent_type": intent_type,
        "intent_confidence": confidence,
        "should_reject": False,
        "rejection_reason": None,
        "node_path": path,
        "timings": {**state.get("timings", {}),
                    "intent_ms": (time.time() - t0) * 1000},
    }


# ── 内部函数 ─────────────────────────────────────────────────

def _l2_routing(question: str) -> Tuple[str, float]:
    """正则打分 → 返回 (intent_type, confidence)"""
    scores: dict[str, int] = {}
    for intent, patterns in _INTENT_PATTERNS.items():
        scores[intent] = sum(1 for p in patterns if re.search(p, question))

    max_score = max(scores.values())
    if max_score == 0:
        # 正则全未命中，调 LLM
        return _llm_routing(question)

    best = max(scores, key=scores.get)  # type: ignore[arg-type]
    # 置信度：每多一条命中加 0.3，最高 0.95（给 LLM 兜底留余地）
    confidence = min(max_score * 0.3, 0.95)
    return best, confidence


def _llm_relevance_check(question: str) -> bool:
    """仅在关键词全未命中时调用；返回 True 表示相关"""
    try:
        from llm_client import LLMClient
        llm = LLMClient()
        resp = llm.chat([{"role": "user", "content":
            f'判断以下问题是否与"消费品以旧换新政策"相关，只回答"是"或"否"。\n问题：{question}'}])
        return "是" in resp
    except Exception:
        return True  # LLM 失败时保守策略：认为相关


def _llm_routing(question: str) -> Tuple[str, float]:
    """正则全未命中时调用 LLM 判断意图"""
    intent_desc = "\n".join(f"{k}: {v}" for k, v in config.INTENT_TYPES.items())
    try:
        from llm_client import LLMClient
        llm = LLMClient()
        resp = llm.chat([{"role": "user", "content":
            f"请判断以下问题属于哪类需求，只回答类型代码（如 POLICY_QA）。\n"
            f"问题：{question}\n类型：\n{intent_desc}"}]).strip()
        for k in config.INTENT_TYPES:
            if k in resp:
                return k, 0.65   # LLM 兜底置信度固定 0.65，高于阈值 0.4 但低于正则高分
        return "POLICY_QA", 0.5
    except Exception:
        return "POLICY_QA", 0.5
