"""
run_baseline.py — 快速跑基线（只跑检索层，不调 LLM，省钱省时间）
结果直接打印到控制台，同时保存到 eval_baseline_retrieval.json
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
from eval_harness import load_dataset, eval_retrieval

dataset_path = os.path.join(os.path.dirname(__file__), "eval_dataset.json")
cases = load_dataset(dataset_path)
# 只保留有 source_files 的案例（排除 REJECTED 类）
cases_with_src = [c for c in cases if c.get("source_files")]
print(f"有源标注的案例: {len(cases_with_src)} / {len(cases)}")

from knowledge_base import KnowledgeBase
kb = KnowledgeBase()
kb.build_knowledge_base(force_rebuild=False)

print("\n── 检索层基线（TF-IDF 当前状态）──")
baseline = {}
for k in [1, 3, 5]:
    ret = eval_retrieval(kb, cases_with_src, top_k=k)
    baseline[f"recall_at_{k}"] = ret["recall_at_k"]
    baseline[f"mrr_at_{k}"]    = ret["mrr"]
    print(f"recall@{k} = {ret['recall_at_k']:.2%}   MRR = {ret['mrr']:.4f}   "
          f"hits = {ret['hits']}/{ret['total_with_sources']}")

out = os.path.join(os.path.dirname(__file__), "eval_baseline_retrieval.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump({"note": "TF-IDF基线，阶段2换语义向量后对比",
               "metrics": baseline, "n_cases": len(cases_with_src)}, f,
              ensure_ascii=False, indent=2)
print(f"\n基线已保存: {out}")
print("下一步: 换 BGE-small-zh 后再跑一次，对比提升幅度")
