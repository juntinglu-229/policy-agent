"""
retrieve_node — 混合检索节点
向量检索（FAISS）+ BM25 双路召回 → 去重合并 → CrossEncoder 重排
真实计算文档相似度，写入 retrieved_docs 供 generate_node 使用。
"""
import time
from nodes.state import AgentState


def retrieve_node(state: AgentState) -> dict:
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("retrieve")

    question = state["question"]
    user_location = state.get("user_location")

    try:
        from knowledge_base import KnowledgeBase
        from reranker import HybridRetriever, Reranker
        import config

        kb = _get_kb()
        reranker = Reranker()
        retriever = HybridRetriever(kb.vectorstore, reranker)

        # 混合检索（向量 + BM25）→ 重排
        docs = retriever.retrieve(question, top_k=config.TOP_K)

        # 地理位置重排（若有）
        if user_location and docs:
            from location_service import LocationService
            loc_svc = LocationService()
            doc_dicts = [{"content": d.page_content,
                          "source": d.metadata.get("source", ""),
                          "score": 0.7, "original_doc": d} for d in docs]
            reranked = loc_svc.rerank_by_location(doc_dicts, user_location, location_weight=0.3)
            docs = [r["original_doc"] for r in reranked]

        # 拿带分数的结果计算真实置信度
        scored = kb.search_with_score(question, top_k=config.RERANK_TOP_K)
        avg_score = _compute_confidence(scored)

        retrieved = [
            {
                "content": d.page_content,
                "source": d.metadata.get("source", "Unknown"),
                "score": float(s),
            }
            for d, s in scored
        ]

        latency = (time.time() - t0) * 1000
        return {
            "retrieved_docs": retrieved,
            "confidence": avg_score,
            "retrieval_latency_ms": latency,
            "node_path": path,
            "timings": {**state.get("timings", {}), "retrieval_ms": latency},
            "error": None,
        }

    except Exception as e:
        latency = (time.time() - t0) * 1000
        return {
            "retrieved_docs": [],
            "confidence": 0.0,
            "retrieval_latency_ms": latency,
            "node_path": path,
            "timings": {**state.get("timings", {}), "retrieval_ms": latency},
            "error": f"retrieve_node error: {e}",
        }


def _compute_confidence(scored_docs: list) -> float:
    """
    把 FAISS L2 距离转换为 [0,1] 置信度。
    FAISS 距离越小越相似，用 exp(-dist) 做归一化。
    """
    import math
    if not scored_docs:
        return 0.0
    scores = []
    for _, dist in scored_docs:
        sim = math.exp(-float(dist))   # dist=0 → sim=1，dist大 → sim→0
        scores.append(sim)
    return round(sum(scores) / len(scores), 3)


# ── 单例 KB，避免每次请求重新加载索引 ────────────────────────
_kb_instance = None

def _get_kb():
    global _kb_instance
    if _kb_instance is None:
        from knowledge_base import KnowledgeBase
        _kb_instance = KnowledgeBase()
        _kb_instance.build_knowledge_base(force_rebuild=False)
    return _kb_instance
