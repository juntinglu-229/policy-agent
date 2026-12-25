"""
test_graph_integration.py — 图链路 + 兜底分支的集成测试（不调 LLM、不加载模型）

覆盖此前缺失的三类：
  1. 路由链路：不同意图走不同 node_path（intent→rewrite→retrieve→generate→format→memory 等）
  2. 兜底分支：
       - 安全拒绝 → fallback
       - 意图置信度低 → fallback
       - 检索为空 → fallback
       - 工具失败 → 降级 retrieve
       - 生成为空 → fallback
  3. 检索召回：用 mock 知识库验证 retrieve_node 返回结构化 retrieved_docs / confidence

关键点：必须在 mock 之后才 build_graph()。LangGraph 的 add_node 会在构建时
持有函数对象引用，先编译再 patch 模块属性不会生效。
"""
import os
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from langchain_core.documents import Document

import importlib

intent_mod = importlib.import_module("nodes.intent_node")
retrieve_mod = importlib.import_module("nodes.retrieve_node")


class _FakeKB:
    def __init__(self, docs=None):
        self._docs = docs if docs is not None else [
            (Document(page_content="家电补贴标准：1级能效20%，2级能效15%，单件最高2000元。",
                      metadata={"source": "家电实施细则.pdf"}), 0.2),
            (Document(page_content="手机购新补贴：按销售价格15%补贴，单件最高500元。",
                      metadata={"source": "数码实施细则.pdf"}), 0.5),
        ]

    def search_with_score(self, query, top_k=None):
        return self._docs


def _base_state(question="济南市家电补贴标准是多少？"):
    return {
        "question": question, "original_question": question,
        "user_location": None, "intent_type": None, "intent_confidence": 0.0,
        "should_reject": False, "rejection_reason": None,
        "retrieved_docs": [], "retrieval_latency_ms": 0.0,
        "tool_name": None, "tool_result": None, "tool_success": False,
        "answer": "", "sources": [], "confidence": 0.0,
        "conversation_summary": "", "timings": {}, "token_usage": {},
        "node_path": [], "error": None, "subtasks": None, "subtask_results": [],
    }


def _fake_generate(state):
    path = list(state.get("node_path", [])) + ["generate"]
    docs = state.get("retrieved_docs", [])
    return {
        "answer": "根据政策，家电1级能效补贴20%，2级能效补贴15%，单件最高2000元。",
        "sources": docs[:3],
        "token_usage": {"prompt_tokens": 100, "completion_tokens": 50, "cost_cny": 0.0002},
        "node_path": path,
        "timings": {**state.get("timings", {}), "generate_ms": 1.0},
        "error": None,
    }


def _fake_tool_ok(state):
    return {
        "tool_name": "calculate_subsidy",
        "tool_result": {"subsidy": 600.0, "calculation": "3000 × 20% = 600"},
        "tool_success": True, "confidence": 1.0,
        "node_path": list(state.get("node_path", [])) + ["tool"],
        "timings": {}, "error": None,
    }


def _fake_tool_fail(state):
    return {
        "tool_name": None, "tool_result": None, "tool_success": False,
        "node_path": list(state.get("node_path", [])) + ["tool"],
        "timings": {}, "error": "FC failed",
    }


def _run(state, *, kb=None, generate=_fake_generate, tool=None,
         intent=None):
    """在 mock 环境下构建图并运行，返回最终 state。"""
    import agent_graph as ag

    patches = [
        mock.patch.object(retrieve_mod, "_get_kb", lambda: kb or _FakeKB()),
        mock.patch.object(retrieve_mod, "_get_bm25", lambda: (None, [])),
        mock.patch.object(ag, "query_rewrite_node",
                          lambda s: {"node_path": list(s.get("node_path", [])) + ["rewrite"]}),
        mock.patch.object(ag, "generate_node", generate),
        mock.patch.object(ag, "memory_node",
                          lambda s: {"conversation_summary": "summary",
                                     "node_path": list(s.get("node_path", [])) + ["memory"]}),
    ]
    if tool is not None:
        patches.append(mock.patch.object(ag, "tool_node", tool))
    if intent is not None:
        patches.append(mock.patch.object(ag, "intent_node", intent))

    for p in patches:
        p.start()
    try:
        g = ag.build_graph().compile()
        return g.invoke(state)
    finally:
        for p in patches:
            p.stop()


# ── 1. 正常链路 ─────────────────────────────────────────────

def test_policy_qa_full_chain():
    """POLICY_QA → intent → rewrite → retrieve → generate → format → memory"""
    out = _run(_base_state("济南市家电以旧换新补贴标准是多少？"))
    assert out["node_path"] == ["intent", "rewrite", "retrieve", "generate", "format", "memory"]
    assert "2000元" in out["answer"]
    assert out["sources"], "format 后 sources 不应为空"
    assert out["confidence"] > 0


def test_calculation_chain_with_tool_success():
    """CALCULATION + 工具成功 → intent → tool → generate → format → memory"""
    out = _run(_base_state("买3000元的空调能补贴多少钱？"), tool=_fake_tool_ok)
    assert out["node_path"] == ["intent", "tool", "generate", "format", "memory"]
    assert out["tool_success"] is True
    assert out["confidence"] == 1.0


# ── 2. 兜底分支 ─────────────────────────────────────────────

def test_sensitive_word_routes_to_fallback():
    out = _run(_base_state("怎么钻政策漏洞多领补贴？"))
    assert "fallback" in out["node_path"]
    assert "无法为您解答" in out["answer"] or "不当内容" in out["answer"]
    assert out["confidence"] == 0.0


def test_low_confidence_routes_to_fallback():
    """意图置信度 < 0.4 必须走 fallback，不能硬猜分支。"""
    def low_conf(s):
        return {**intent_mod.intent_node(s), "intent_confidence": 0.2}

    out = _run(_base_state("济南市家电以旧换新补贴标准是多少？"), intent=low_conf)
    assert "fallback" in out["node_path"]
    assert out["confidence"] == 0.0


def test_retrieve_empty_routes_to_fallback():
    """检索为空 → fallback，且不调用 LLM 生成。"""
    out = _run(_base_state("济南市家电以旧换新补贴标准是多少？"), kb=_FakeKB(docs=[]))
    assert "fallback" in out["node_path"]
    assert "generate" not in out["node_path"]


def test_tool_failure_degrades_to_retrieve():
    """工具失败 → 降级到 retrieve，而不是直接 fallback。"""
    out = _run(_base_state("买3000元的空调能补贴多少钱？"), tool=_fake_tool_fail)
    assert "tool" in out["node_path"]
    assert "retrieve" in out["node_path"]
    assert "generate" in out["node_path"]


def test_empty_generation_routes_to_fallback():
    """生成为空 → fallback，不把空答案吐给用户。"""
    def empty_generate(s):
        return {"answer": "", "sources": [], "token_usage": {},
                "node_path": list(s.get("node_path", [])) + ["generate"],
                "timings": {}, "error": None}

    out = _run(_base_state("济南市家电以旧换新补贴标准是多少？"), generate=empty_generate)
    assert "fallback" in out["node_path"]


# ── 3. 检索节点输出契约 ─────────────────────────────────────

def test_retrieve_node_output_contract():
    out = _run(_base_state("济南市家电补贴标准是多少？"))
    docs = out["retrieved_docs"]
    assert docs, "retrieved_docs 不应为空"
    for d in docs:
        assert {"content", "source", "score"} <= set(d.keys())
        assert isinstance(d["score"], float)
    assert 0 < out["confidence"] <= 1


def test_retrieve_node_confidence_from_faiss_distance():
    """置信度 = exp(-distance) 均值：距离 0.2 / 0.5 → 均值 exp(-0.35) ≈ 0.705。"""
    out = _run(_base_state("济南市家电补贴标准是多少？"))
    assert 0.65 < out["confidence"] < 0.75
