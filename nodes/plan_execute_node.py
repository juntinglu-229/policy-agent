"""
plan_execute_node.py — COMPLEX 意图的多 Agent Plan-and-Execute 节点
替换原来"多检索 + 一次 LLM 生成"的弱实现。

流程：
  1. Planner   — LLM 把复杂问题拆成 2-4 个可独立检索的子任务（JSON）
  2. Executor  — 并行执行每个子任务的检索（复用 KnowledgeBase 单例）
  3. Synthesizer — LLM 汇总多路结果，生成对比/综合答案

LangGraph Send API 实现并行：
  plan_node → [Send("execute_subtask", task) for task in subtasks] → synthesize_node

示意图（在 agent_graph.py 里的 COMPLEX 分支）：
  intent → rewrite → plan_node
                        │  (并行 Send)
              execute_subtask_0  execute_subtask_1  execute_subtask_2
                        │  (Join: 等所有子任务完成)
                    synthesize_node → format → memory
"""
import json
import re
import time
from typing import List, Any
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
# 对外接口：plan_and_execute_node（在 agent_graph.py 里作为单节点使用）
# 内部串行执行子任务（简化版，避免 LangGraph Send API 的状态合并复杂性）
# ══════════════════════════════════════════════════════════════

def plan_and_execute_node(state: AgentState) -> dict:
    """
    COMPLEX 意图专用节点：Planner → 并行 Executor → Synthesizer
    输出覆盖 answer / retrieved_docs / confidence / timings
    """
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("plan_execute")

    question = state.get("question", "")

    try:
        from llm_client import LLMClient
        from nodes.retrieve_node import _get_kb
        import config

        llm = LLMClient()
        kb = _get_kb()

        # ── Step 1: Planner ──────────────────────────────────
        t_plan = time.time()
        subtasks = _plan(llm, question)
        plan_ms = (time.time() - t_plan) * 1000
        print(f"[plan_execute] 拆解为 {len(subtasks)} 个子任务，耗时 {plan_ms:.0f}ms")
        for st in subtasks:
            print(f"  子任务{st['id']}: [{st['aspect']}] {st['query']}")

        # ── Step 2: Executor（串行检索，共用 KB 单例）────────
        t_exec = time.time()
        subtask_results = []
        all_docs = []
        for st in subtasks:
            docs = kb.search_with_score(st["query"], top_k=config.RERANK_TOP_K)
            snippets = [
                {"source": d.metadata.get("source", ""), "content": d.page_content[:300]}
                for d, _ in docs[:3]
            ]
            subtask_results.append({
                "id": st["id"],
                "aspect": st["aspect"],
                "query": st["query"],
                "snippets": snippets,
            })
            all_docs.extend(docs)
        exec_ms = (time.time() - t_exec) * 1000
        print(f"[plan_execute] 子任务检索完成，耗时 {exec_ms:.0f}ms")

        # ── Step 3: Synthesizer ──────────────────────────────
        t_synth = time.time()
        answer, usage = _synthesize(llm, question, subtask_results,
                                    state.get("conversation_summary", ""))
        synth_ms = (time.time() - t_synth) * 1000

        # 去重 + 取前3来源
        seen = set()
        retrieved = []
        for d, s in all_docs:
            src = d.metadata.get("source", "")
            if src not in seen:
                seen.add(src)
                retrieved.append({"content": d.page_content, "source": src, "score": float(s)})
            if len(retrieved) >= 3:
                break

        total_ms = (time.time() - t0) * 1000
        return {
            "answer": answer,
            "retrieved_docs": retrieved,
            "sources": retrieved,
            "confidence": 0.75,          # COMPLEX 类置信度固定适中
            "token_usage": usage,
            "node_path": path,
            "timings": {
                **state.get("timings", {}),
                "plan_ms": plan_ms,
                "exec_ms": exec_ms,
                "generate_ms": synth_ms,
                "total_plan_execute_ms": total_ms,
            },
            "error": None,
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        total_ms = (time.time() - t0) * 1000
        return {
            "answer": "",
            "retrieved_docs": [],
            "sources": [],
            "confidence": 0.0,
            "token_usage": {},
            "node_path": path,
            "timings": {**state.get("timings", {}), "total_plan_execute_ms": total_ms},
            "error": f"plan_execute_node error: {e}",
        }


# ── 内部函数 ─────────────────────────────────────────────────

def _plan(llm, question: str) -> List[dict]:
    """Planner：拆分子任务，返回 subtasks 列表"""
    prompt = _PLAN_PROMPT.format(question=question)
    try:
        resp = llm.chat([{"role": "user", "content": prompt}])
        m = re.search(r'\{.*\}', resp, re.DOTALL)
        if m:
            data = json.loads(m.group())
            subtasks = data.get("subtasks", [])
            if subtasks and len(subtasks) >= 2:
                return subtasks[:4]   # 最多4个
    except Exception as e:
        print(f"[Planner] 解析失败: {e}")

    # Planner 失败降级：直接用原始问题作为单个子任务
    return [{"id": 1, "query": question, "aspect": "综合查询"}]


def _synthesize(llm, question: str, subtask_results: List[dict],
                memory: str = "") -> tuple[str, dict]:
    """Synthesizer：汇总多路结果生成最终答案"""
    # 格式化子任务结果
    results_text = ""
    for r in subtask_results:
        results_text += f"\n【角度{r['id']}：{r['aspect']}】\n"
        for s in r["snippets"]:
            results_text += f"  来源：{s['source']}\n"
            results_text += f"  内容：{s['content']}\n"

    memory_prefix = f"【对话历史】\n{memory}\n\n" if memory else ""
    prompt = memory_prefix + _SYNTHESIZE_PROMPT.format(
        question=question,
        subtask_results=results_text,
    )

    import config
    from openai import OpenAI
    client: OpenAI = llm.client
    resp = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.5,    # 综合分析用低温度，更准确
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
                + resp.usage.completion_tokens * _PRICE_OUTPUT / 1000, 5
            ),
        }
    return answer, usage
