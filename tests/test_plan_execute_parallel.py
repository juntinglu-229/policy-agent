"""
test_plan_execute_parallel.py — 证明 COMPLEX 分支的 Send 扇出是真并行

验收标准（不是"看着像"）：
  1. 子任务在不同线程执行（ThreadPoolExecutor-*）
  2. 扇出段耗时 ≈ 单个子任务耗时，而不是 N 倍
  3. subtask_results 通过 operator.add 正确合并，数量 = 子任务数

历史背景：2026-12-25 之前 plan_execute_node 是单节点内 for 循环串行，
docstring 却写"并行 Send"，名不副实。本测试防止回退。
"""
import os
import sys
import threading
import time
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from langchain_core.documents import Document

SUBTASK_SLEEP = 0.5
SUBTASK_COUNT = 3

_seen_threads = set()


class _FakeKB:
    """假知识库：每个子任务 sleep 固定时长，记录执行线程。"""

    def search_with_score(self, query, top_k=None):
        _seen_threads.add(threading.current_thread().name)
        time.sleep(SUBTASK_SLEEP)
        return [(Document(page_content=f"内容:{query}",
                          metadata={"source": f"{query}.pdf"}), 0.3)]


def _fake_plan(llm, question):
    return [
        {"id": i + 1, "query": f"子查询{i + 1}", "aspect": f"角度{i + 1}"}
        for i in range(SUBTASK_COUNT)
    ]


def _fake_synthesize(llm, question, results, memory=""):
    return "汇总答案：" + "、".join(r["aspect"] for r in results), {}


@pytest.fixture
def compiled_graph():
    import nodes.plan_execute_node as pe
    from agent_graph import build_graph

    with mock.patch("nodes.retrieve_node._get_kb", lambda: _FakeKB()), \
         mock.patch("nodes.retrieve_node._bm25_search", lambda q, top_k=5: []), \
         mock.patch("llm_client.get_llm_client", lambda: object()), \
         mock.patch.object(pe, "_plan", _fake_plan), \
         mock.patch.object(pe, "_synthesize", _fake_synthesize):
        yield build_graph().compile()


def _initial_state():
    return {
        "question": "家电和手机补贴有什么不同？",
        "intent_type": "COMPLEX", "intent_confidence": 0.75,
        "should_reject": False, "original_question": "x", "user_location": None,
        "retrieval_latency_ms": 0, "retrieved_docs": [],
        "tool_name": None, "tool_result": None, "tool_success": False,
        "answer": "", "sources": [], "confidence": 0.0,
        "conversation_summary": "", "timings": {}, "token_usage": {},
        "node_path": [], "error": None, "subtasks": None, "subtask_results": [],
    }


def test_subtasks_run_concurrently(compiled_graph):
    _seen_threads.clear()
    out = compiled_graph.invoke(_initial_state())

    parallel_ms = out["timings"]["subtasks_parallel_ms"]
    sum_ms = out["timings"]["subtasks_sum_ms"]

    # 扇出段耗时应接近单个子任务（0.5s），而非 N × 0.5s
    assert parallel_ms < SUBTASK_SLEEP * 1000 * 1.8, (
        f"扇出段 {parallel_ms:.0f}ms 接近串行值 {sum_ms:.0f}ms，Send 并行未生效"
    )
    # 各子任务耗时之和应约为单个的 N 倍（说明每个都真的做了完整工作）
    assert sum_ms >= SUBTASK_SLEEP * 1000 * SUBTASK_COUNT * 0.8


def test_subtasks_use_multiple_threads(compiled_graph):
    _seen_threads.clear()
    compiled_graph.invoke(_initial_state())
    assert len(_seen_threads) >= 2, f"只用了 {_seen_threads}，说明没有并行"


def test_subtask_results_merged(compiled_graph):
    out = compiled_graph.invoke(_initial_state())
    results = out.get("subtask_results") or []
    assert len(results) == SUBTASK_COUNT, f"合并后 {len(results)} 条，应为 {SUBTASK_COUNT}"
    assert sorted(r["id"] for r in results) == list(range(1, SUBTASK_COUNT + 1))


def test_node_path_includes_plan_and_synthesize(compiled_graph):
    out = compiled_graph.invoke(_initial_state())
    path = out.get("node_path", [])
    assert "plan" in path and "synthesize" in path
