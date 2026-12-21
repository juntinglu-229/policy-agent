"""
bge_embeddings.py — BGE-small-zh-v1.5 语义向量封装
替换原 simple_embeddings.py（TF-IDF），兼容 LangChain FAISS 接口。
模型存放在 E:/models/huggingface，不走 C 盘。
"""
import os
os.environ.setdefault("HF_HOME", "E:/models/huggingface")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from typing import List
from sentence_transformers import SentenceTransformer


class BGEEmbeddings:
    """
    BGE-small-zh-v1.5 语义向量化器。
    兼容 LangChain Embeddings 接口（embed_documents / embed_query）。
    BGE 查询前加 'Represent this sentence for searching relevant passages:'
    """

    MODEL_NAME = "BAAI/bge-small-zh-v1.5"
    # BGE-small-zh 官方推荐：查询加前缀，文档不加
    QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："

    def __init__(self):
        print(f"加载 BGE 向量模型: {self.MODEL_NAME}")
        self.model = SentenceTransformer(self.MODEL_NAME)
        print(f"✓ BGE 模型加载成功（维度: {self.model.get_sentence_embedding_dimension()}）")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """文档向量化（分批处理，避免 OOM）"""
        batch_size = 32
        all_vecs = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            vecs = self.model.encode(batch, normalize_embeddings=True,
                                     show_progress_bar=False, batch_size=16)
            all_vecs.extend(vecs.tolist())
        return all_vecs

    def embed_query(self, text: str) -> List[float]:
        """查询向量化（加 BGE 官方前缀，提升检索精度）"""
        query = self.QUERY_PREFIX + text
        vec = self.model.encode(query, normalize_embeddings=True)
        return vec.tolist()

    def __call__(self, text: str) -> List[float]:
        """兼容 LangChain 可调用接口"""
        return self.embed_query(text)


if __name__ == "__main__":
    emb = BGEEmbeddings()
    q_vec = emb.embed_query("家电以旧换新补贴标准是多少")
    d_vec = emb.embed_documents(["济南市2025年家电以旧换新补贴，按购新金额10%，单台最高1000元"])
    import numpy as np
    sim = np.dot(q_vec, d_vec[0])
    print(f"查询-文档余弦相似度: {sim:.4f}（应 > 0.5）")
