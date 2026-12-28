"""
memory_node — 多轮记忆节点
维护对话摘要（Summarization Memory）。主链路只做轻量追加（纯字符串操作），
LLM 压缩移到响应返回后的后台线程执行（触发逻辑见 agent.py），不阻塞答案返回。

摘要策略：
  - 主链路：直接追加 "Q: ... A: ..."
  - 摘要 ≥ 500 字：agent.py 在写回摘要后启动后台线程调 compress_history 压缩
    （prompt 要求 100 字以内，返回前保险截断 300 字）
"""

from nodes.state import AgentState

_MAX_HISTORY_LEN = 500  # 超过此长度触发后台 LLM 压缩


def memory_node(state: AgentState) -> dict:
    path = list(state.get("node_path", []))
    path.append("memory")

    # 记录用户原话而非检索改写句（question 可能已被 query_rewrite_node 覆盖）
    question = state.get("original_question") or state.get("question", "")
    answer = state.get("answer", "")
    history = state.get("conversation_summary", "") or ""

    # 本轮对话片段
    new_turn = f"Q: {question}\nA: {answer[:200]}"

    # 主链路只追加，不调 LLM；压缩由 agent.py 在响应返回后后台触发
    updated = (history + "\n" + new_turn).strip()

    return {
        "conversation_summary": updated,
        "node_path": path,
    }


def compress_history(history: str) -> str:
    """把历史压缩为短摘要（prompt 要求 100 字以内，保险截断 300 字）。仅供后台线程调用；失败时返回原文，绝不抛异常。"""
    try:
        import config
        from llm_client import get_llm_client

        llm = get_llm_client()
        # 直接用裸 client 让异常冒泡：llm.chat() 会吞异常并返回"抱歉…"话术，
        # 那类字符串会被当摘要写回
        resp = llm.client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": f"请把以下对话历史压缩为100字以内的摘要，保留关键信息（产品类型、金额、政策结论）：\n{history}",
                }
            ],
            temperature=0.3,
            max_tokens=200,
        )
        result = (resp.choices[0].message.content or "").strip()[:300]
        return result or history
    except Exception as e:
        print(f"[memory] 后台压缩失败，保留原摘要: {e}")
        return history


def needs_compression(summary: str) -> bool:
    """摘要长度是否达到后台压缩阈值"""
    return len(summary or "") >= _MAX_HISTORY_LEN
