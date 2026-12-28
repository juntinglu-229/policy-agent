"""
plan_execute_node.py — COMPLEX 意图的 Plan-and-Execute（真实 Send 并行）

流程（LangGraph Send API 扇出 / 扇入）：
  plan_node  ──Planner 拆 2~4 个子任务──▶ fan_out_subtasks（条件边，返回 List[Send]）
                │
                ├── Send("execute_subtask", {subtask_id:1,...})  ┐
                ├── Send("execute_subtask", {subtask_id:2,...})  ├ 并行执行
                └── Send("execute_subtask", {subtask_id:3,...})  ┘
                │  （Annotated[List, operator.or_] 自动合并结果）
          synthesize_node ──▶ END

与旧实现的区别（旧版名不副实）：
  - 旧版：单个节点内 `for st in subtasks:` 串行检索，却在 docstring 里写「并行 Send」
  - 新版：LangGraph 真的派生独立分支并行执行，每个子任务是独立节点实例
"""

import json
import re
import time
from typing import List

from langgraph.graph import StateGraph, END
from langgraph.types import Send

from nodes.state import AgentState

# ── Planner Prompt ───────────────────────────────────────────
_PLAN_PROMPT = """你是一个任务规划专家。把用户的复杂问题拆分为 2-4 个可以独立在政策文档中检索的子任务。

用户问题：{question}

要求：
1. 每个子任务是一个独立的检索查询（能直接搜索到答案）
2. 子任务之间覆盖不同角度，不要重复
3. 子任务数量 2-4 个，不要过多

严格按以下 JSON 格式输出，不要有其他内容：
{{
  "subtasks": [
    {{"id": 1, "query": "检索查询1", "aspect": "说明这个子任务关注什么角度"}},
    {{"id": 2, "query": "检索查询2", "aspect": "说明这个子任务关注什么角度"}}
  ]
}}"""

# ── Synthesizer Prompt ───────────────────────────────────────
_SYNTHESIZE_PROMPT = """你是一个政策分析专家。基于以下多个角度的检索结果，回答用户的综合问题。

用户问题：{question}

各角度检索结果：
{subtask_results}

要求：
1. 综合各角度信息，给出完整准确的答案
2. 如有对比，明确列出异同
3. 结构化输出（分点、序号）
4. 所有数据必须来自检索结果，不要编造"""


# ══════════════════════════════════════════════════════════════
# 节点 1：Planner
# ══════════════════════════════════════════════════════════════


def plan_node(state: AgentState) -> dict:
    """Planner：把复杂问题拆成 2-4 个子任务，只写 subtasks 字段。"""
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("plan")

    from llm_client import get_llm_client

    question = state.get("question", "")
    try:
        subtasks = _plan(get_llm_client(), question)
    except Exception as e:
        print(f"[plan_node] Planner 失败，降级单任务: {e}")
        subtasks = [{"id": 1, "query": question, "aspect": "综合查询"}]

    print(f"[plan_node] 拆解为 {len(subtasks)} 个子任务：")
    for st in subtasks:
        print(f"  子任务{st['id']}: [{st['aspect']}] {st['query']}")

    return {
        "subtasks": subtasks,
        "node_path": path,
        "timings": {**state.get("timings", {}), "plan_ms": (time.time() - t0) * 1000},
    }


# ══════════════════════════════════════════════════════════════
# 节点 2：Send 扇出（条件边函数，返回 List[Send] → 真并行）
# ══════════════════════════════════════════════════════════════


def fan_out_subtasks(state: AgentState):
    """条件边：为每个子任务返回一个 Send，LangGraph 会并行执行 execute_subtask。"""
    subtasks = state.get("subtasks") or []
    if not subtasks:
        subtasks = [{"id": 1, "query": state.get("question", ""), "aspect": "综合查询"}]

    sends = [
        Send(
            "execute_subtask",
            {
                # execute_subtask 只需要子任务自己的输入，不携带父 state，避免键冲突
                "subtask_id": st["id"],
                "subtask_query": st["query"],
                "subtask_aspect": st.get("aspect", ""),
            },
        )
        for st in subtasks
    ]
    print(f"[fan_out] 扇出 {len(sends)} 个并行子任务")
    return sends


# ══════════════════════════════════════════════════════════════
# 节点 3：并行子任务执行（每个 Send 一个实例）
# ══════════════════════════════════════════════════════════════


def execute_subtask(substate: dict) -> dict:
    """单个子任务：检索并返回结构化片段。返回值通过 operator.add 合并到 subtask_results。"""
    t0 = time.time()
    subtask_id = substate.get("subtask_id")
    query = substate.get("subtask_query", "")
    aspect = substate.get("subtask_aspect", "")

    try:
        from nodes.retrieve_node import _get_kb, _bm25_search, _rrf_fuse
        import config

        kb = _get_kb()
        vec_scored = kb.search_with_score(query, top_k=config.TOP_K)
        bm25_scored = _bm25_search(query, top_k=config.TOP_K)
        fused = _rrf_fuse(vec_scored, bm25_scored, top_k=config.RERANK_TOP_K)
        snippets = [
            {
                "source": doc.metadata.get("source", ""),
                "content": doc.page_content[:300],
            }
            for doc, _, _ in fused[:3]
        ]
        # 原始文档也带回去，供 synthesize 去重拼接 sources
        raw = [
            {
                "source": doc.metadata.get("source", ""),
                "content": doc.page_content[:500],
                "score": float(rrf_score),
            }
            for doc, rrf_score, _ in fused
        ]
    except Exception as e:
        print(f"[execute_subtask#{subtask_id}] 检索失败: {e}")
        snippets, raw = [], []

    elapsed = (time.time() - t0) * 1000
    print(
        f"[execute_subtask#{subtask_id}] {aspect} 完成，{len(snippets)} 条，{elapsed:.0f}ms"
    )
    return {
        "subtask_results": [
            {
                "id": subtask_id,
                "aspect": aspect,
                "query": query,
                "snippets": snippets,
                "raw_docs": raw,
                "elapsed_ms": round(elapsed, 1),
            }
        ]
    }


# ══════════════════════════════════════════════════════════════
# 节点 4：Synthesizer（扇入后汇总）
# ══════════════════════════════════════════════════════════════


def synthesize_node(state: AgentState) -> dict:
    """汇总所有并行子任务结果，生成最终答案。"""
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("synthesize")

    question = state.get("question", "")
    results = sorted(state.get("subtask_results") or [], key=lambda r: r.get("id", 0))

    try:
        from llm_client import get_llm_client

        answer, usage = _synthesize(
            get_llm_client(), question, results, state.get("conversation_summary", "")
        )

        # 去重来源（跨子任务）
        seen, retrieved = set(), []
        for r in results:
            for d in r.get("raw_docs", []):
                src = d.get("source", "")
                if src and src not in seen:
                    seen.add(src)
                    retrieved.append(
                        {
                            "content": d.get("content", ""),
                            "source": src,
                            "score": d.get("score", 0.0),
                        }
                    )

        timings = dict(state.get("timings", {}))
        timings["synthesize_ms"] = (time.time() - t0) * 1000
        # 并行段的真实耗时 = 最慢子任务，而非各子任务之和
        if results:
            timings["subtasks_parallel_ms"] = max(
                r.get("elapsed_ms", 0) for r in results
            )
            timings["subtasks_sum_ms"] = sum(r.get("elapsed_ms", 0) for r in results)

        # 置信度：用各子任务 raw_docs 的 RRF score 均值估算（归一化到 0-1）
        all_scores = [
            d.get("score", 0.0) for r in results for d in r.get("raw_docs", [])
        ]
        if all_scores:
            raw_confidence = sum(all_scores) / len(all_scores)
            # RRF score 通常在 0.01-0.05 范围，归一化映射到 0.5-0.9
            computed_confidence = min(0.5 + raw_confidence * 10, 0.9)
        else:
            # 无任何检索得分时不编造置信度
            computed_confidence = 0.0

        return {
            "answer": answer,
            "retrieved_docs": retrieved,
            "sources": [
                {"source": d["source"], "content": d["content"][:200]}
                for d in retrieved[:3]
            ],
            "confidence": round(computed_confidence, 3),
            "token_usage": usage,
            "node_path": path,
            "timings": timings,
            "error": None,
        }
    except Exception as e:
        import traceback

        traceback.print_exc()
        return {
            "answer": "",
            "retrieved_docs": [],
            "sources": [],
            "confidence": 0.0,
            "token_usage": {},
            "node_path": path,
            "timings": {
                **state.get("timings", {}),
                "synthesize_ms": (time.time() - t0) * 1000,
            },
            "error": f"synthesize_node error: {e}",
        }


# ══════════════════════════════════════════════════════════════
# 装配：供 agent_graph.py 直接 add_node，也提供独立子图给流式路径
# ══════════════════════════════════════════════════════════════


def build_plan_execute_graph() -> StateGraph:
    g = StateGraph(AgentState)
    g.add_node("plan", plan_node)
    g.add_node("execute_subtask", execute_subtask)
    g.add_node("synthesize", synthesize_node)
    g.set_entry_point("plan")
    g.add_conditional_edges("plan", fan_out_subtasks, ["execute_subtask"])
    g.add_edge("execute_subtask", "synthesize")
    g.add_edge("synthesize", END)
    return g


_plan_execute_graph = None


def get_plan_execute_graph():
    global _plan_execute_graph
    if _plan_execute_graph is None:
        _plan_execute_graph = build_plan_execute_graph().compile()
    return _plan_execute_graph


def plan_and_execute_node(state: AgentState) -> dict:
    """流式路径用的独立调用：跑完整子图，把结果 merge 回父 state。"""
    out = get_plan_execute_graph().invoke(
        {
            "question": state.get("question", ""),
            "node_path": list(state.get("node_path", [])),
            "timings": dict(state.get("timings", {})),
            "conversation_summary": state.get("conversation_summary", ""),
            "subtask_results": [],
        }
    )
    merged = dict(out)
    merged["subtask_results"] = []  # 不把中间结果带进主图 state
    return merged


# ── 内部函数 ─────────────────────────────────────────────────


def _plan(llm, question: str) -> List[dict]:
    """Planner：拆分子任务；解析失败降级为单任务。"""
    try:
        resp = llm.chat(
            [{"role": "user", "content": _PLAN_PROMPT.format(question=question)}]
        )
        m = re.search(r"\{.*\}", resp, re.DOTALL)
        if m:
            data = json.loads(m.group())
            subtasks = data.get("subtasks", [])
            if subtasks and len(subtasks) >= 2:
                return subtasks[:4]
    except Exception as e:
        print(f"[Planner] 解析失败: {e}")

    return [{"id": 1, "query": question, "aspect": "综合查询"}]


def _synthesize(
    llm, question: str, subtask_results: List[dict], memory: str = ""
) -> tuple:
    """Synthesizer：汇总多路结果生成最终答案。"""
    results_text = ""
    for r in subtask_results:
        results_text += f"\n【角度{r['id']}：{r['aspect']}】\n"
        for s in r.get("snippets", []):
            results_text += f"  来源：{s['source']}\n"
            results_text += f"  内容：{s['content']}\n"

    memory_prefix = f"【对话历史】\n{memory}\n\n" if memory else ""
    prompt = memory_prefix + _SYNTHESIZE_PROMPT.format(
        question=question,
        subtask_results=results_text,
    )

    import config

    client = llm.client
    resp = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.5,
        max_tokens=2000,
    )
    answer = resp.choices[0].message.content or ""
    usage = {}
    if resp.usage:
        from nodes.generate_node import _PRICE_INPUT, _PRICE_OUTPUT

        usage = {
            "prompt_tokens": resp.usage.prompt_tokens,
            "completion_tokens": resp.usage.completion_tokens,
            "cost_cny": round(
                resp.usage.prompt_tokens * _PRICE_INPUT / 1000
                + resp.usage.completion_tokens * _PRICE_OUTPUT / 1000,
                5,
            ),
        }
    return answer, usage
