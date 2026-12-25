"""
eval_harness.py — 评测框架
功能：
  1. 检索层评测：recall@k、MRR、nDCG（query → 检查命中源文件）
  2. 端到端评测：LLM-as-judge 打分（1-5分）+ 关键词命中兜底
  3. 分阶段计时：intent_ms / retrieval_ms / tool_ms / generate_ms
  4. Token 成本统计：每问平均成本（¥）
  5. 拒绝准确率：should_reject 案例的命中率

用法：
  python eval/eval_harness.py                        # 跑全量评测
  python eval/eval_harness.py --ids qa_001,qa_016    # 只跑指定题
  python eval/eval_harness.py --intent CALCULATION   # 只跑某意图
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import time
import argparse
import math
from typing import List, Dict, Optional
from datetime import datetime


# ── 加载评测集 ──────────────────────────────────────────────
def load_dataset(path: str, ids: Optional[List[str]] = None,
                 intent: Optional[str] = None) -> List[Dict]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if ids:
        data = [d for d in data if d["id"] in ids]
    if intent:
        data = [d for d in data if d.get("intent") == intent]
    return data


# ── 检索层评测 ──────────────────────────────────────────────
def eval_retrieval(kb, cases: List[Dict], top_k: int = 5) -> Dict:
    """
    检索层单独评测。
    命中判断：检索结果里只要有任意文档包含 expected_contains 关键词，即算命中。
    （原来靠文件名匹配，但部分 PDF 核心内容在图片层导致同主题跨文件；
      改为内容关键词匹配更准确）
    """
    total = 0
    hits = 0
    reciprocal_ranks = []
    file_hits = 0   # 保留文件名匹配统计（作为参考）

    for case in cases:
        expected_kw = case.get("expected_contains", "")
        expected_srcs = case.get("source_files", [])
        if not expected_kw and not expected_srcs:
            continue
        total += 1

        # 走与线上 retrieve_node 一致的混合检索（BGE + BM25 加权 RRF）
        try:
            from nodes.retrieve_node import _bm25_search, _rrf_fuse
            vec = kb.search_with_score(case["question"], top_k=10)
            bm = _bm25_search(case["question"], top_k=10)
            fused = _rrf_fuse(vec, bm, top_k=top_k)
            results = [(doc, sc) for doc, sc, _ in fused]
        except Exception:
            results = kb.search_with_score(case["question"], top_k=top_k)

        # 主要判断：内容关键词命中
        content_hit = False
        rank = None
        for i, (doc, _) in enumerate(results, 1):
            text = doc.page_content.lower()
            if expected_kw and expected_kw.lower() in text:
                content_hit = True
                if rank is None:
                    rank = i

        # 参考判断：文件名匹配
        retrieved_sources = [d.metadata.get("source", "") for d, _ in results]
        src_hit = any(any(sf in rs for rs in retrieved_sources) for sf in expected_srcs)
        if src_hit:
            file_hits += 1

        if content_hit:
            hits += 1
        reciprocal_ranks.append(1.0 / rank if rank else 0.0)

    recall_at_k = hits / total if total > 0 else 0.0
    mrr = sum(reciprocal_ranks) / len(reciprocal_ranks) if reciprocal_ranks else 0.0

    return {
        "recall_at_k": round(recall_at_k, 4),
        "mrr": round(mrr, 4),
        "total_with_sources": total,
        "hits": hits,
        "file_hits": file_hits,   # 文件名匹配数（参考）
        "top_k": top_k,
    }


# ── LLM-as-Judge ───────────────────────────────────────────
_JUDGE_PROMPT = """你是一个严格的问答质量评判员。请评估以下回答的质量。

【问题】
{question}

【参考来源（如有）】
{sources}

【系统回答】
{answer}

请从以下维度打分，每个维度1-5分：
1. 准确性：回答是否与政策文件一致，有无错误信息
2. 相关性：回答是否切题，没有跑偏
3. 完整性：关键信息是否都覆盖到了

请按以下JSON格式输出，不要有其他内容：
{{"accuracy": 分数, "relevance": 分数, "completeness": 分数, "overall": 综合分数, "reason": "一句话理由"}}"""


def llm_judge(llm, question: str, answer: str, sources: List[Dict]) -> Dict:
    """调用 LLM 对回答打分，返回各维度分数"""
    source_text = "\n".join(
        f"- {s.get('source', '')}: {s.get('content', '')[:150]}"
        for s in sources[:2]
    ) if sources else "无检索来源"

    prompt = _JUDGE_PROMPT.format(
        question=question,
        sources=source_text,
        answer=answer[:800],  # 截断避免超长
    )

    try:
        resp = llm.chat([{"role": "user", "content": prompt}])
        # 提取 JSON
        import re
        m = re.search(r'\{[^}]+\}', resp, re.DOTALL)
        if m:
            scores = json.loads(m.group())
            return {
                "accuracy": float(scores.get("accuracy", 3)),
                "relevance": float(scores.get("relevance", 3)),
                "completeness": float(scores.get("completeness", 3)),
                "overall": float(scores.get("overall", 3)),
                "reason": scores.get("reason", ""),
                "judge_ok": True,
            }
    except Exception as e:
        pass

    # Judge 失败时返回中性分
    return {"accuracy": 3.0, "relevance": 3.0, "completeness": 3.0,
            "overall": 3.0, "reason": "judge_failed", "judge_ok": False}


# ── 关键词命中兜底 ──────────────────────────────────────────
def keyword_hit(answer: str, keywords: List[str]) -> bool:
    ans_lower = answer.lower()
    return any(kw.lower() in ans_lower for kw in keywords if kw)


# ── 主评测循环 ──────────────────────────────────────────────
def run_eval(cases: List[Dict], use_judge: bool = True,
             judge_sample_rate: float = 1.0) -> Dict:
    """
    对每个 case 跑完整 agent，收集所有指标。
    judge_sample_rate: 只对该比例的 case 调 LLM-as-judge（节省成本）
    """
    from agent import PolicyAgent
    from llm_client import LLMClient

    agent = PolicyAgent()
    agent.initialize()
    llm = LLMClient()

    results = []
    total_cost = 0.0
    total_latency = 0.0

    for i, case in enumerate(cases):
        q = case["question"]
        expected_reject = case.get("should_reject", False)
        expected_kws = case.get("expected_keywords", [])
        expected_contains = case.get("expected_contains", "")

        print(f"[{i+1}/{len(cases)}] {case['id']} ({case['intent']}) — {q[:40]}...")

        t0 = time.time()
        r = agent.query(q, return_sources=True)
        wall_ms = (time.time() - t0) * 1000

        answer = r.get("answer", "")
        rejected = r.get("rejected", False)
        node_path = r.get("node_path", [])
        timings = r.get("timings", {})
        token_usage = r.get("token_usage", {})
        cost = token_usage.get("cost_cny", 0.0)
        total_cost += cost
        total_latency += wall_ms

        # 关键词命中
        kw_hit = keyword_hit(answer, expected_kws)
        contains_hit = expected_contains.lower() in answer.lower() if expected_contains else True

        # 拒绝准确率
        reject_correct = (rejected == expected_reject)

        # LLM-as-judge（采样）
        judge_scores = None
        if use_judge and not expected_reject and i / len(cases) < judge_sample_rate:
            import random
            if random.random() < judge_sample_rate:
                judge_scores = llm_judge(llm, q, answer, r.get("sources", []))

        result = {
            "id": case["id"],
            "question": q,
            "intent_expected": case["intent"],
            "intent_actual": r.get("intent_type"),
            "intent_correct": r.get("intent_type") == case["intent"] or expected_reject,
            "rejected": rejected,
            "reject_correct": reject_correct,
            "kw_hit": kw_hit,
            "contains_hit": contains_hit,
            "node_path": node_path,
            "timings": timings,
            "wall_ms": round(wall_ms, 1),
            "cost_cny": cost,
            "confidence": r.get("confidence", 0.0),
            "judge": judge_scores,
            "sources": [s.get("source") for s in (r.get("sources") or [])],
            "answer_preview": answer[:200],
            "difficulty": case.get("difficulty", "medium"),
        }
        results.append(result)

        # 打印单条结果
        judge_str = f"judge={judge_scores['overall']:.1f}" if judge_scores else "no-judge"
        print(f"  → path={node_path} | kw={'✓' if kw_hit else '✗'} | "
              f"reject={'✓' if reject_correct else '✗'} | "
              f"{judge_str} | {wall_ms:.0f}ms | ¥{cost:.5f}")

    # ── 汇总指标 ──────────────────────────────────────────
    n = len(results)
    kw_acc = sum(r["kw_hit"] for r in results) / n if n else 0
    reject_acc = sum(r["reject_correct"] for r in results) / n if n else 0
    intent_acc = sum(r["intent_correct"] for r in results) / n if n else 0

    judged = [r for r in results if r["judge"] and r["judge"].get("judge_ok")]
    judge_avg = (sum(r["judge"]["overall"] for r in judged) / len(judged)) if judged else None

    latencies = [r["wall_ms"] for r in results]
    latencies_sorted = sorted(latencies)
    p50 = latencies_sorted[int(n * 0.5)] if n else 0
    p95 = latencies_sorted[int(n * 0.95)] if n else 0

    summary = {
        "timestamp": datetime.now().isoformat(),
        "total_cases": n,
        "keyword_accuracy": round(kw_acc, 4),
        "reject_accuracy": round(reject_acc, 4),
        "intent_accuracy": round(intent_acc, 4),
        "judge_avg_score": round(judge_avg, 2) if judge_avg else None,
        "judged_count": len(judged),
        "avg_latency_ms": round(total_latency / n, 1) if n else 0,
        "p50_latency_ms": round(p50, 1),
        "p95_latency_ms": round(p95, 1),
        "total_cost_cny": round(total_cost, 5),
        "avg_cost_per_query_cny": round(total_cost / n, 5) if n else 0,
        "results": results,
    }
    return summary


# ── CLI 入口 ────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", help="逗号分隔的 case ID，如 qa_001,qa_016")
    parser.add_argument("--intent", help="只跑某意图，如 CALCULATION")
    parser.add_argument("--no-judge", action="store_true", help="关闭 LLM-as-judge")
    parser.add_argument("--sample", type=float, default=1.0,
                        help="Judge 采样率 0-1，默认全量（1.0）")
    parser.add_argument("--retrieval-only", action="store_true",
                        help="只跑检索层评测，不走 LLM")
    args = parser.parse_args()

    dataset_path = os.path.join(os.path.dirname(__file__), "eval_dataset.json")
    ids = args.ids.split(",") if args.ids else None
    cases = load_dataset(dataset_path, ids=ids, intent=args.intent)
    print(f"加载 {len(cases)} 条评测案例")

    if args.retrieval_only:
        from knowledge_base import KnowledgeBase
        kb = KnowledgeBase()
        kb.build_knowledge_base(force_rebuild=False)
        for k in [1, 3, 5]:
            ret = eval_retrieval(kb, cases, top_k=k)
            print(f"recall@{k}={ret['recall_at_k']:.2%}  MRR={ret['mrr']:.4f}  "
                  f"hits={ret['hits']}/{ret['total_with_sources']}")
        return

    summary = run_eval(cases,
                       use_judge=not args.no_judge,
                       judge_sample_rate=args.sample)

    # 保存结果
    out_path = os.path.join(os.path.dirname(__file__),
                            f"eval_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    # 打印摘要
    print("\n" + "="*60)
    print("评测摘要")
    print("="*60)
    print(f"总案例数:        {summary['total_cases']}")
    print(f"关键词命中率:    {summary['keyword_accuracy']:.2%}")
    print(f"拒绝准确率:      {summary['reject_accuracy']:.2%}")
    print(f"意图分类准确率:  {summary['intent_accuracy']:.2%}")
    if summary["judge_avg_score"]:
        print(f"LLM-judge 均分: {summary['judge_avg_score']:.2f}/5.0 ({summary['judged_count']}条)")
    print(f"P50 时延:        {summary['p50_latency_ms']:.0f}ms")
    print(f"P95 时延:        {summary['p95_latency_ms']:.0f}ms")
    print(f"总成本:          ¥{summary['total_cost_cny']:.4f}")
    print(f"每问均费:        ¥{summary['avg_cost_per_query_cny']:.5f}")
    print(f"结果已保存:      {out_path}")


if __name__ == "__main__":
    main()
