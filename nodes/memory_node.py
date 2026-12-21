"""
memory_node — 多轮记忆节点
维护对话摘要（Summarization Memory），超过阈值时压缩。
设计为轻量异步：不阻塞主答案返回，仅在 generate 完成后追加。

摘要策略：
  - 历史 < 500 字：直接追加 "Q: ... A: ..."
  - 历史 ≥ 500 字：调 LLM 压缩为 100 字以内摘要
"""
from nodes.state import AgentState

_MAX_HISTORY_LEN = 500   # 超过此长度触发 LLM 压缩


def memory_node(state: AgentState) -> dict:
    path = list(state.get("node_path", []))
    path.append("memory")

    question = state.get("question", "")
    answer = state.get("answer", "")
    history = state.get("conversation_summary", "") or ""

    # 本轮对话片段
    new_turn = f"Q: {question}\nA: {answer[:200]}"

    if len(history) + len(new_turn) < _MAX_HISTORY_LEN:
        # 直接追加
        updated = (history + "\n" + new_turn).strip()
    else:
        # 调 LLM 压缩
        updated = _compress_history(history, new_turn)

    return {
        "conversation_summary": updated,
        "node_path": path,
    }


def _compress_history(history: str, new_turn: str) -> str:
    """把历史 + 本轮压缩为 ≤100 字摘要"""
    try:
        from llm_client import LLMClient
        llm = LLMClient()
        full = history + "\n" + new_turn
        summary = llm.chat([{
            "role": "user",
            "content": f"请把以下对话历史压缩为100字以内的摘要，保留关键信息（产品类型、金额、政策结论）：\n{full}"
        }])
        return summary.strip()[:300]   # 保险截断
    except Exception:
        # 压缩失败时只保留最新一轮
        return new_turn
