"""
agent_graph.py — LangGraph StateGraph 核心编排
把 7 个节点组装成有向图，定义条件路由和兜底链路。

图结构：
    __start__
        │
    intent_node          ← 双层意图识别（规则 + LLM 兜底）
        │
    route_after_intent   ← 条件路由
    ├── → retrieve_node  ← 混合检索（POLICY_QA / DATA_QUERY / COMPLEX）
    ├── → tool_node      ← Function Calling（CALCULATION / RECOMMENDATION）
    └── → fallback_node  ← 置信度低 / 安全拒绝

    retrieve_node
        │
    route_after_retrieve
    ├── → generate_node  ← 检索成功
    └── → fallback_node  ← 检索为空

    tool_node
        │
    route_after_tool
    ├── → generate_node  ← 工具成功
    └── → retrieve_node  ← 工具失败，降级到检索

    generate_node
        │
    route_after_generate
    ├── → format_node    ← 生成成功
    └── → fallback_node  ← 生成为空 / 异常

    fallback_node ──→ format_node
    format_node   ──→ memory_node
    memory_node   ──→ __end__
"""
from typing import Literal
from langgraph.graph import StateGraph, END

from nodes.state import AgentState
from nodes.intent_node import intent_node, CONFIDENCE_THRESHOLD
from nodes.query_rewrite_node import query_rewrite_node
from nodes.retrieve_node import retrieve_node
from nodes.tool_node import tool_node
from nodes.generate_node import generate_node
from nodes.format_node import format_node
from nodes.fallback_node import fallback_node
from nodes.memory_node import memory_node
from nodes.plan_execute_node import (
    plan_node, fan_out_subtasks, execute_subtask, synthesize_node,
)


# ═══════════════════════════════════════════════════════════════
# 条件路由函数
# ═══════════════════════════════════════════════════════════════

def route_after_intent(state: AgentState) -> Literal["retrieve", "tool", "plan_execute", "fallback"]:
    """
    意图识别后决定下一跳：
    - 安全拒绝 / 置信度太低  → fallback
    - CALCULATION / RECOMMENDATION → tool（Function Calling）
    - COMPLEX → plan_execute（多 Agent Plan-and-Execute）
    - 其余意图 → retrieve（混合检索 + Query Rewrite）
    """
    if state.get("should_reject"):
        return "fallback"

    if state.get("intent_confidence", 0.0) < CONFIDENCE_THRESHOLD:
        return "fallback"

    intent = state.get("intent_type", "POLICY_QA")
    if intent in ("CALCULATION", "RECOMMENDATION"):
        return "tool"
    if intent == "COMPLEX":
        return "plan_execute"
    return "retrieve"


def route_after_retrieve(state: AgentState) -> Literal["generate", "fallback"]:
    """检索节点后：有文档 → generate，空 → fallback"""
    if state.get("error") or not state.get("retrieved_docs"):
        return "fallback"
    return "generate"


def route_after_tool(state: AgentState) -> Literal["generate", "retrieve", "format"]:
    """
    工具调用后：
    - 成功 → generate（工具结果 + LLM 解释）
    - 失败 → retrieve（降级到检索，不直接 fallback，尽量给答案）
    """
    result = state.get("tool_result") or {}
    if result.get("kind") in {"clarification", "historical_rule_unavailable"} or (result.get("policy_provenance") or {}).get("status") == "reviewed_historical_estimate":
        return "format"
    if state.get("tool_success"):
        return "generate"
    return "retrieve"


def route_after_generate(state: AgentState) -> Literal["format", "fallback"]:
    """生成后：有内容 → format，空 / 异常 → fallback"""
    answer = state.get("answer", "")
    if state.get("error") or not answer or len(answer) < 10:
        return "fallback"
    return "format"


def route_after_plan_execute(state: AgentState) -> Literal["format", "fallback"]:
    """Plan-and-Execute 后：有答案 → format，失败 → fallback"""
    answer = state.get("answer", "")
    if state.get("error") or not answer or len(answer) < 10:
        return "fallback"
    return "format"


# ═══════════════════════════════════════════════════════════════
# 构建图
# ═══════════════════════════════════════════════════════════════

def build_graph() -> StateGraph:
    g = StateGraph(AgentState)

    # ── 注册节点 ────────────────────────────────────────────────
    g.add_node("intent",        intent_node)
    g.add_node("rewrite",       query_rewrite_node)
    g.add_node("retrieve",      retrieve_node)
    g.add_node("tool",          tool_node)
    g.add_node("plan",          plan_node)           # Planner 拆子任务
    g.add_node("execute_subtask", execute_subtask)   # 并行子任务（Send 扇出）
    g.add_node("synthesize",    synthesize_node)     # 汇总
    g.add_node("generate",      generate_node)
    g.add_node("format",        format_node)
    g.add_node("fallback",      fallback_node)
    g.add_node("memory",        memory_node)

    # ── 入口 ────────────────────────────────────────────────────
    g.set_entry_point("intent")

    # ── 条件边 ──────────────────────────────────────────────────
    g.add_conditional_edges(
        "intent",
        route_after_intent,
        {
            "retrieve":     "rewrite",        # 普通检索先改写
            "tool":         "tool",
            "plan_execute": "plan",           # COMPLEX → Planner → Send 并行
            "fallback":     "fallback",
        },
    )
    g.add_edge("rewrite", "retrieve")

    g.add_conditional_edges(
        "retrieve",
        route_after_retrieve,
        {"generate": "generate", "fallback": "fallback"},
    )
    g.add_conditional_edges(
        "tool",
        route_after_tool,
        {"generate": "generate", "retrieve": "retrieve", "format": "format"},
    )
    g.add_conditional_edges(
        "generate",
        route_after_generate,
        {"format": "format", "fallback": "fallback"},
    )

    # ── Plan-and-Execute：真 Send 扇出 + 扇入 ───────────────────
    g.add_conditional_edges("plan", fan_out_subtasks, ["execute_subtask"])
    g.add_edge("execute_subtask", "synthesize")
    g.add_conditional_edges(
        "synthesize",
        route_after_plan_execute,
        {"format": "format", "fallback": "fallback"},
    )

    # ── 固定边 ──────────────────────────────────────────────────
    g.add_edge("fallback", "format")
    g.add_edge("format",   "memory")
    g.add_edge("memory",   END)

    return g


# ── 编译后的图（单例，整个应用复用）────────────────────────────
_compiled_graph = None

def get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile()
    return _compiled_graph
