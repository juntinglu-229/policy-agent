"""
retrieve_node — 混合检索节点
向量检索（FAISS/BGE）+ BM25 双路召回 → 去重合并 → CrossEncoder 重排
全部组件模块级单例，避免每次请求重新加载 BGE/CrossEncoder 模型。
"""
import time
import math
from nodes.state import AgentState


# ── 模块级单例（进程内只初始化一次）────────────────────────────
_kb_instance = None
_reranker_instance = None
_retriever_instance = None


def _get_kb():
    global _kb_instance
    if _kb_instance is None:
        from knowledge_base import KnowledgeBase
        _kb_instance = KnowledgeBase()
        _kb_instance.build_knowledge_base(force_rebuild=False)
    return _kb_instance


def _get_retriever():
    """HybridRetriever 单例（含 BM25 索引，只建一次）"""
    global _reranker_instance, _retriever_instance
    if _retriever_instance is None:
        from reranker import Reranker, HybridRetriever
        _reranker_instance = Reranker()          # CrossEncoder 只加载一次
        kb = _get_kb()
        _retriever_instance = HybridRetriever(kb.vectorstore, _reranker_instance)
    return _retriever_instance


# ── 节点函数 ─────────────────────────────────────────────────

def retrieve_node(state: AgentState) -> dict:
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("retrieve")

    question = state["question"]
    user_location = state.get("user_location")

    try:
        import config
        retriever = _get_retriever()
        kb = _get_kb()

        # 一次检索：先拿带分数的结果（用于置信度），再通过 retriever 重排
        # 避免对同一查询调两次 BGE 编码
        scored = kb.search_with_score(question, top_k=config.TOP_K)
        confidence = _compute_confidence(scored[:config.RERANK_TOP_K])

        # 把 scored 结果传给 reranker 重排（不再重新检索）
        raw_docs = [d for d, _ in scored]
        if _reranker_instance:
            ranked = _reranker_instance.rerank(question, raw_docs, top_k=config.RERANK_TOP_K)
            docs = [d for d, _ in ranked]
            # 用重排后的文档 + CrossEncoder 分数（越高越相关）
            retrieved = [
                {
                    "content": d.page_content,
                    "source": d.metadata.get("source", "Unknown"),
                    "score": float(s),
                }
                for d, s in ranked
            ]
        else:
            docs = raw_docs[:config.RERANK_TOP_K]
            retrieved = [
                {
                    "content": d.page_content,
                    "source": d.metadata.get("source", "Unknown"),
                    "score": float(s),
                }
                for d, s in scored[:config.RERANK_TOP_K]
            ]

        # 地理位置重排（可选）
        if user_location and docs:
            try:
                from location_service import LocationService
                loc_svc = LocationService()
                doc_dicts = [{"content": d.page_content,
                              "source": d.metadata.get("source", ""),
                              "score": 0.7, "original_doc": d} for d in docs]
                reranked = loc_svc.rerank_by_location(doc_dicts, user_location,
                                                      location_weight=0.3)
                docs = [r["original_doc"] for r in reranked]
            except Exception:
                pass

        latency = (time.time() - t0) * 1000
        return {
            "retrieved_docs": retrieved,
            "confidence": confidence,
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
    """FAISS L2 距离 → [0,1] 置信度（exp(-dist)）"""
    if not scored_docs:
        return 0.0
    scores = [math.exp(-float(dist)) for _, dist in scored_docs]
    return round(sum(scores) / len(scores), 3)
