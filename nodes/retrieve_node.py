"""
retrieve_node — 混合检索节点（BGE 语义向量 + BM25 关键词，加权 RRF 融合）

设计：
  - 向量路：FAISS + BGE-small-zh-v1.5（语义召回）
  - 关键词路：BM25（jieba 分词，精确术语/编号召回）
  - 融合：Weighted RRF（Reciprocal Rank Fusion，w_vec=2, w_bm25=1）

为什么不用 CrossEncoder 重排：
  - 之前用的 cross-encoder/ms-marco-MiniLM-L-12-v2 是英文模型，对中文排序反作用：
    实测 top3 命中 71.1%(纯向量) → 64.4%(英文CE重排)，会把正确文档挤出前 3
    （例如"电动自行车补贴"被汽车细则挤到第 4-5 名 → LLM 拿错文档 → 编造）
  - 中文 reranker（bge-reranker-base / mmarco）需 ~470MB 下载，当前网络被 HF 限流
  - Weighted RRF(BGE 2 : BM25 1) 实测 top3 命中 71.1% → 75.6%，且无额外模型依赖

全部组件模块级单例，避免每次请求重新加载 BGE/BM25。
"""
import math
import time
from kb_lock import index_access

from nodes.state import AgentState

# ── 模块级单例（进程内只初始化一次）────────────────────────────
_kb_instance = None
_bm25_instance = None
_bm25_docs = None
_bm25_revision = None


def _get_kb(force_rebuild=False):
    if _kb_instance is not None and not force_rebuild:
        return _kb_instance
    return _initialize_kb(force_rebuild)


@index_access
def _initialize_kb(force_rebuild=False):
    global _kb_instance
    if _kb_instance is None:
        from knowledge_base import KnowledgeBase
        candidate = KnowledgeBase()
        candidate.build_knowledge_base(force_rebuild=force_rebuild)
        _kb_instance = candidate
    elif force_rebuild:
        _kb_instance.build_knowledge_base(force_rebuild=True)
    return _kb_instance


@index_access
def _get_bm25():
    """BM25 索引单例：直接从 FAISS docstore 取文档构建（不走 BGE 编码）。"""
    global _bm25_instance, _bm25_docs, _bm25_revision
    kb = _get_kb()
    revision = (id(kb), getattr(kb, "index_revision", 0))
    if revision != _bm25_revision:
        _bm25_instance, _bm25_docs = None, None
        _bm25_revision = revision
    if _bm25_instance is None:
        try:
            from rank_bm25 import BM25Okapi
            import jieba
            kb = _get_kb()
            vs = getattr(kb, "vectorstore", None)
            if vs is None:
                return None, []
            ids = list(vs.index_to_docstore_id.values())
            docs = [vs.docstore.search(i) for i in ids]
            docs = [d for d in docs if d is not None]
            if docs:
                _bm25_instance = BM25Okapi([list(jieba.cut(d.page_content)) for d in docs])
                _bm25_docs = docs
                print(f"✓ BM25 索引构建完成，共 {len(docs)} 个文档")
        except Exception as e:
            print(f"BM25 索引构建失败（降级纯向量检索）: {e}")
    return _bm25_instance, _bm25_docs


def _get_retriever():
    """兼容旧接口：初始化 KB + BM25（agent.initialize 里预热调用）。"""
    _get_kb()
    _get_bm25()
    return None


def _bm25_search(question: str, top_k: int):
    """BM25 关键词检索，返回 [(doc, bm25_score), ...]"""
    bm25, docs = _get_bm25()
    if bm25 is None or not docs:
        return []
    import jieba
    scores = bm25.get_scores(list(jieba.cut(question)))
    idx = sorted(range(len(docs)), key=lambda i: -scores[i])[:top_k]
    return [(docs[i], float(scores[i])) for i in idx]


def _rrf_fuse(vec_scored, bm25_scored, top_k: int,
              w_vec: float = 2.0, w_bm25: float = 1.0, k: int = 60):
    """Weighted RRF 融合两路召回。

    RRF 只依赖排名（不依赖分数尺度），天然适合融合 FAISS L2 距离与 BM25 分数。
    返回 [(doc, rrf_score, vec_dist), ...]；vec_dist 用于置信度计算。
    """
    fused = {}     # key -> {"doc": Document, "score": float, "dist": float|None}
    for rank, (doc, dist) in enumerate(vec_scored):
        key = (doc.metadata.get("source", ""), doc.page_content[:80])
        entry = fused.setdefault(key, {"doc": doc, "score": 0.0, "dist": None})
        entry["score"] += w_vec / (k + rank + 1)
        entry["dist"] = float(dist)
    for rank, (doc, _bm25) in enumerate(bm25_scored):
        key = (doc.metadata.get("source", ""), doc.page_content[:80])
        entry = fused.setdefault(key, {"doc": doc, "score": 0.0, "dist": None})
        entry["score"] += w_bm25 / (k + rank + 1)
    ranked = sorted(fused.values(), key=lambda e: -e["score"])[:top_k]
    return [(e["doc"], e["score"], e["dist"]) for e in ranked]


# ── 节点函数 ─────────────────────────────────────────────────

def retrieve_node(state: AgentState) -> dict:
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("retrieve")

    question = state["question"]
    user_location = state.get("user_location")

    try:
        import config
        kb = _get_kb()

        # 1) BGE 向量召回（带 L2 距离，用于置信度）
        vec_scored = kb.search_with_score(question, top_k=config.TOP_K)
        # 2) BM25 关键词召回
        bm25_scored = _bm25_search(question, top_k=config.TOP_K)
        # 3) Weighted RRF 融合
        fused = _rrf_fuse(vec_scored, bm25_scored, top_k=config.RERANK_TOP_K,
                          w_vec=getattr(config, 'RRF_W_VEC', 2.0),
                          w_bm25=getattr(config, 'RRF_W_BM25', 1.0))

        # 置信度：用向量路距离（exp(-dist) 均值）—— 只有 BM25 命中的条目用默认中等置信
        conf_vals = [math.exp(-d) for _, _, d in fused if d is not None]
        confidence = round(sum(conf_vals) / len(conf_vals), 3) if conf_vals else 0.0

        retrieved = [
            {
                "content": doc.page_content,
                "source": doc.metadata.get("source", "Unknown"),
                "score": float(rrf_score),
            }
            for doc, rrf_score, _ in fused
        ]

        # 地理位置重排（可选）
        if user_location and fused:
            try:
                from location_service import LocationService
                loc_svc = LocationService()
                doc_dicts = [{"content": doc.page_content,
                              "source": doc.metadata.get("source", ""),
                              "score": 0.7, "original_doc": doc}
                             for doc, _, _ in fused]
                reranked = loc_svc.rerank_by_location(doc_dicts, user_location,
                                                      location_weight=0.3)
                order = [r["original_doc"] for r in reranked]
                by_doc = {id(doc): r for r, (doc, _, _) in zip(retrieved, fused)}
                retrieved = [by_doc[id(d)] for d in order if id(d) in by_doc]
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
