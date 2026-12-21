"""
format_node — 输出格式化节点（纯代码，0ms）
统一格式：结构化内容 + 政策来源标注 + 置信度 + 耗时摘要
"""
from nodes.state import AgentState


def format_node(state: AgentState) -> dict:
    path = list(state.get("node_path", []))
    path.append("format")

    answer = state.get("answer", "")
    sources = state.get("retrieved_docs", [])[:3]
    confidence = state.get("confidence", 0.0)
    timings = state.get("timings", {})
    usage = state.get("token_usage", {})

    # ── 来源标注 ──────────────────────────────────────────────
    source_lines = []
    for i, s in enumerate(sources, 1):
        name = s.get("source", "Unknown")
        score = s.get("score", 0)
        # FAISS 距离转相似度展示
        import math
        sim_pct = int(math.exp(-float(score)) * 100)
        source_lines.append(f"{i}. {name}（相关度 {sim_pct}%）")

    footer_parts = []
    if source_lines:
        footer_parts.append("📚 参考来源：\n" + "\n".join(source_lines))

    if confidence > 0:
        conf_pct = int(confidence * 100) if confidence <= 1 else int(confidence)
        footer_parts.append(f"📊 置信度：{conf_pct}%")

    total_ms = sum(v for v in timings.values() if isinstance(v, (int, float)))
    cost = usage.get("cost_cny", 0)
    if total_ms > 0:
        footer_parts.append(f"⏱ 耗时：{total_ms:.0f}ms | 💰 本次成本：¥{cost:.5f}")

    if footer_parts:
        answer = answer.rstrip() + "\n\n---\n" + "\n".join(footer_parts)

    return {
        "answer": answer,
        "sources": [{"source": s.get("source"), "content": s.get("content", "")[:200]}
                    for s in sources],
        "node_path": path,
    }
