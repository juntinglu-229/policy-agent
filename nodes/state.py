"""
AgentState — LangGraph 全局状态定义
贯穿所有节点，每个节点只读需要的字段，只写自己的字段。
node_path 字段记录执行路径，调试时一眼看清走了哪条链路。
"""
from typing import TypedDict, Optional, List, Annotated
import operator


class AgentState(TypedDict):
    # === 输入 ===
    question: str
    user_location: Optional[dict]           # {"province": .., "city": .., "district": ..}

    # === 意图识别结果 ===
    intent_type: Optional[str]              # POLICY_QA / CALCULATION / RECOMMENDATION / COMPLEX / DATA_QUERY
    intent_confidence: float
    should_reject: bool
    rejection_reason: Optional[str]

    # === 查询改写 ===
    original_question: Optional[str]        # 保留原始问题（rewrite 前）

    # === 检索结果 ===
    retrieved_docs: List[dict]              # [{content, source, score}, ...]
    retrieval_latency_ms: float

    # === 工具调用结果 ===
    tool_name: Optional[str]
    tool_result: Optional[dict]
    tool_success: bool

    # === 生成结果 ===
    answer: str
    sources: List[dict]
    confidence: float                       # 真实计算：检索分均值 or 工具确定性

    # === 多轮记忆 ===
    conversation_summary: Optional[str]     # 历史对话摘要

    # === 可观测性 ===
    timings: dict                           # {intent_ms, retrieval_ms, tool_ms, generate_ms}
    token_usage: dict                       # {prompt_tokens, completion_tokens, cost_cny}
    node_path: List[str]                    # 经过节点列表，调试用
    error: Optional[str]                    # 节点级错误
