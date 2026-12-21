"""
agent.py — 向后兼容薄包装层
app.py 和外部调用不需要改任何代码，内部已改为走 LangGraph。

原 PolicyAgent 接口完全保留：
  - __init__ / initialize
  - query(question, return_sources, user_location) → dict
  - batch_query / evaluate / get_metrics / get_conversation_history / clear_history
"""
from typing import List, Dict, Optional
import time
from agent_graph import get_graph
from nodes.state import AgentState


class PolicyAgent:
    """
    政务 AI Agent 对外接口。
    内部由 LangGraph StateGraph 驱动，外部接口与原版完全兼容。
    """

    def __init__(self, enable_advanced_features: bool = True):
        print("初始化 PolicyAgent (LangGraph)...")
        self._graph = None          # 懒加载，initialize() 时编译
        self.conversation_history: List[Dict] = []
        self._conversation_summary: str = ""
        self.metrics = {
            "total_queries": 0,
            "successful_queries": 0,
            "rejected_queries": 0,
            "failed_queries": 0,
            "latency_history_ms": [],
            "avg_latency": 0.0,
        }

    def initialize(self, force_rebuild: bool = False):
        """初始化知识库、编译图、预热所有模型单例"""
        print("编译 LangGraph StateGraph...")
        # 预热：触发所有单例初始化（BGE + CrossEncoder + BM25），后续请求直接复用
        from nodes.retrieve_node import _get_kb, _get_retriever
        print("预热知识库...")
        _get_kb()
        print("预热检索器（BGE + CrossEncoder + BM25）...")
        _get_retriever()
        self._graph = get_graph()
        print("✓ PolicyAgent 初始化完成")

    def query(
        self,
        question: str,
        return_sources: bool = True,
        user_location: Optional[Dict] = None,
    ) -> Dict:
        """
        处理单条问题，返回与原版相同的 dict 结构：
          answer, confidence, intent_type, rejected, sources,
          recommendation, algorithm, is_optimal
        """
        start = time.time()
        self.metrics["total_queries"] += 1

        if self._graph is None:
            self.initialize()

        # ── 构造初始 State ────────────────────────────────────
        init_state: AgentState = {
            "question": question,
            "original_question": question,   # 保留原始问题
            "user_location": user_location,
            "intent_type": None,
            "intent_confidence": 0.0,
            "should_reject": False,
            "rejection_reason": None,
            "retrieved_docs": [],
            "retrieval_latency_ms": 0.0,
            "tool_name": None,
            "tool_result": None,
            "tool_success": False,
            "answer": "",
            "sources": [],
            "confidence": 0.0,
            "conversation_summary": self._conversation_summary,
            "timings": {},
            "token_usage": {},
            "node_path": [],
            "error": None,
        }

        # ── 执行图 ────────────────────────────────────────────
        try:
            final_state: AgentState = self._graph.invoke(init_state)

            # 保存多轮记忆
            self._conversation_summary = final_state.get("conversation_summary", "")

            latency = (time.time() - start) * 1000
            self.metrics["latency_history_ms"].append(latency)
            self._update_avg_latency(latency)

            rejected = final_state.get("should_reject", False)
            if rejected:
                self.metrics["rejected_queries"] += 1
            else:
                self.metrics["successful_queries"] += 1

            # ── 保存对话历史 ──────────────────────────────────
            self.conversation_history.append({
                "question": question,
                "answer": final_state.get("answer", ""),
                "intent_type": final_state.get("intent_type"),
                "confidence": final_state.get("confidence", 0.0),
                "node_path": final_state.get("node_path", []),
                "timings": final_state.get("timings", {}),
                "token_usage": final_state.get("token_usage", {}),
                "timestamp": time.time(),
            })

            # ── 组装返回值（兼容原接口）──────────────────────
            result: Dict = {
                "answer": final_state.get("answer", ""),
                "confidence": final_state.get("confidence", 0.0),
                "intent_type": final_state.get("intent_type"),
                "rejected": rejected,
                "sources": final_state.get("sources", []) if return_sources else [],
                # 推荐相关字段
                "recommendation": final_state.get("tool_result")
                    if final_state.get("tool_name") == "recommend_plan" else None,
                "algorithm": "dp"
                    if final_state.get("tool_name") == "recommend_plan" else None,
                "is_optimal": True
                    if final_state.get("tool_name") == "recommend_plan" else None,
                # 新增：可观测字段
                "node_path": final_state.get("node_path", []),
                "timings": final_state.get("timings", {}),
                "token_usage": final_state.get("token_usage", {}),
            }
            return result

        except Exception as e:
            self.metrics["failed_queries"] += 1
            import traceback
            traceback.print_exc()
            return {
                "answer": "抱歉，系统处理您的问题时出现错误，请稍后重试。",
                "sources": [],
                "confidence": 0.0,
                "intent_type": None,
                "rejected": False,
                "error": str(e),
            }

    def batch_query(self, questions: List[str]) -> List[Dict]:
        """批量处理（串行，保持多轮记忆连贯）"""
        return [self.query(q) for q in questions]

    def evaluate(self, cases: List[Dict]) -> Dict:
        """评测：按关键词命中判断正确率（骨架，阶段1重写为 LLM-as-judge）"""
        total = len(cases)
        correct = 0
        latencies = []
        results = []
        for case in cases:
            q = case.get("question", "")
            expected = case.get("expected_keywords", [])
            t0 = time.time()
            r = self.query(q)
            lat = (time.time() - t0) * 1000
            latencies.append(lat)
            ans = (r.get("answer") or "").lower()
            ok = any(kw and kw.lower() in ans for kw in expected)
            correct += int(ok)
            results.append({"question": q, "ok": ok, "latency_ms": lat,
                             "confidence": r.get("confidence", 0), "answer": r.get("answer")})
        return {
            "accuracy": correct / max(total, 1),
            "avg_latency_ms": sum(latencies) / max(len(latencies), 1),
            "total": total, "correct": correct, "results": results,
        }

    def get_conversation_history(self) -> List[Dict]:
        return self.conversation_history

    def clear_history(self):
        self.conversation_history = []
        self._conversation_summary = ""

    def get_metrics(self) -> Dict:
        hist = self.metrics["latency_history_ms"]
        avg = sum(hist) / len(hist) if hist else 0
        p95 = sorted(hist)[max(int(len(hist) * 0.95) - 1, 0)] if hist else 0
        total = self.metrics["total_queries"]
        return {
            "total_queries": total,
            "successful_queries": self.metrics["successful_queries"],
            "rejected_queries": self.metrics["rejected_queries"],
            "failed_queries": self.metrics["failed_queries"],
            "avg_latency_ms": avg,
            "p95_latency_ms": p95,
            "avg_latency": avg / 1000,
            "success_rate": self.metrics["successful_queries"] / max(total, 1),
            "rejection_rate": self.metrics["rejected_queries"] / max(total, 1),
            "error_rate": self.metrics["failed_queries"] / max(total, 1),
            "sessions": total,
        }

    def _update_avg_latency(self, latency_ms: float):
        total = self.metrics["total_queries"]
        cur = self.metrics["avg_latency"]
        self.metrics["avg_latency"] = (cur * (total - 1) + latency_ms / 1000) / total
