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
        # 插件系统（供 app.py /plugins/* 接口使用，懒加载单个插件）
        try:
            from plugin_manager import PluginManager
            self.plugin_manager = PluginManager()
        except Exception as e:
            print(f"提示: 插件系统初始化失败: {e}")
            self.plugin_manager = None

    def initialize(self, force_rebuild: bool = False):
        """初始化知识库、编译图、预热所有模型单例"""
        print("编译 LangGraph StateGraph...")
        # 预热：触发所有单例初始化（BGE + CrossEncoder + BM25），后续请求直接复用
        from nodes.retrieve_node import _get_kb, _get_retriever
        print("预热知识库...")
        self.kb = _get_kb()          # 暴露给 app.py 的 /policies、/kb/* 等接口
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

    def query_stream(self, question: str, user_location: Optional[Dict] = None):
        """
        流式查询：生成阶段逐 token yield，其他阶段复用图的编排逻辑。
        用法：
            for event in agent.query_stream(q):
                if event["type"] == "chunk":
                    print(event["content"], end="")
                elif event["type"] == "complete":
                    result = event["result"]
        """
        from nodes.state import AgentState
        from nodes.intent_node import intent_node
        from nodes.query_rewrite_node import query_rewrite_node
        from nodes.retrieve_node import retrieve_node
        from nodes.tool_node import tool_node
        from llm_client import LLMClient

        if self._graph is None:
            self.initialize()

        self.metrics["total_queries"] += 1
        start = time.time()

        # ── 初始 state ────────────────────────────────────────
        state: AgentState = {
            "question": question,
            "original_question": question,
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

        try:
            # ── 阶段1：意图识别 ──────────────────────────────
            yield {"type": "intent", "message": "正在识别意图..."}
            state.update(intent_node(state))

            if state["should_reject"]:
                state.update({
                    "answer": "抱歉，您的问题涉及不当内容，无法为您解答。",
                    "confidence": 0.0,
                })
                yield {"type": "complete", "result": self._finalize(state, question, start)}
                return

            intent = state["intent_type"]

            # ── 阶段2：工具 或 检索 ─────────────────────────
            if intent in ("CALCULATION", "RECOMMENDATION"):
                yield {"type": "tool", "message": "正在调用工具计算..."}
                state.update(tool_node(state))
                if not state["tool_success"]:
                    # 工具失败降级到检索
                    yield {"type": "retrieval", "message": "工具未命中，转为检索..."}
                    state.update(retrieve_node(state))
            elif intent == "COMPLEX":
                # 复杂对比类：走 Plan-and-Execute 子图（Planner → Send 并行检索 → Synthesizer）
                yield {"type": "planning", "message": "正在拆解复杂问题..."}
                from nodes.plan_execute_node import get_plan_execute_graph
                sub_out = get_plan_execute_graph().invoke({
                    "question": state.get("question", ""),
                    "node_path": list(state.get("node_path", [])),
                    "timings": dict(state.get("timings", {})),
                    "conversation_summary": state.get("conversation_summary", ""),
                    "subtask_results": [],
                })
                state.update({k: v for k, v in sub_out.items() if k != "subtask_results"})
                state["subtask_results"] = []
                # 非流式答案按整块吐出，前端 chunk 累积逻辑可直接兼容
                if state.get("answer"):
                    yield {"type": "chunk", "content": state["answer"]}
                yield {"type": "complete", "result": self._finalize(state, question, start)}
                return
            else:
                yield {"type": "retrieval", "message": "正在检索政策..."}
                # Query Rewrite（检索类先改写）
                rewrite_result = query_rewrite_node(state)
                if rewrite_result.get("question"):
                    state.update(rewrite_result)
                state.update(retrieve_node(state))

            # ── 阶段3：流式生成 ──────────────────────────────
            yield {"type": "generating", "message": "正在生成答案..."}
            llm = LLMClient()
            messages = self._build_generate_messages(state)
            answer_parts = []
            for chunk in llm.chat_stream(messages):
                answer_parts.append(chunk)
                yield {"type": "chunk", "content": chunk}

            state["answer"] = "".join(answer_parts)

            # 流式路径没有走 generate_node/format_node，这里补齐
            # sources：检索结果前 3 条（与 generate_node 保持一致）
            if not state.get("sources") and state.get("retrieved_docs"):
                state["sources"] = [
                    {"source": d.get("source"), "content": d.get("content", "")[:200]}
                    for d in state["retrieved_docs"][:3]
                ]
            # confidence：工具成功=1.0（tool_node 已设），检索类用 retrieve_node 计算的置信度；
            # 不再用 `or 0.85` 这种假数字兜底
            state["confidence"] = float(state.get("confidence") or 0.0)

            # ── 阶段4：完成 ──────────────────────────────────
            yield {"type": "complete", "result": self._finalize(state, question, start)}

        except Exception as e:
            self.metrics["failed_queries"] += 1
            yield {"type": "error", "message": str(e)}

    def _build_generate_messages(self, state: dict) -> list:
        """根据 state 构建 LLM 生成消息（复用于流式和非流式）"""
        from prompt_builder import PromptBuilder
        from langchain_core.documents import Document

        builder = PromptBuilder()
        intent = state.get("intent_type", "POLICY_QA")
        tool_result = state.get("tool_result")
        docs = [
            Document(page_content=d["content"], metadata={"source": d.get("source", "")})
            for d in state.get("retrieved_docs", [])
        ]

        if intent == "CALCULATION" and tool_result:
            messages = builder.build_calculation_prompt(state["question"], tool_result)
        elif intent == "RECOMMENDATION" and tool_result:
            messages = builder.build_recommendation_prompt(state["question"], tool_result)
        elif intent == "COMPLEX":
            messages = builder.build_complex_prompt(state["question"], {"综合政策": docs})
        else:
            messages = builder.build_policy_qa_prompt(state["question"], docs)

        # 注入多轮记忆
        summary = state.get("conversation_summary", "")
        if summary and messages:
            messages[0]["content"] = f"【对话历史】\n{summary}\n\n" + messages[0]["content"]
        return messages

    def _finalize(self, state: dict, question: str, start: float) -> Dict:
        """把流式 state 转成 query() 同款返回结构"""
        latency = (time.time() - start) * 1000
        self.metrics["latency_history_ms"].append(latency)
        self._update_avg_latency(latency)

        rejected = state.get("should_reject", False)
        if rejected:
            self.metrics["rejected_queries"] += 1
        else:
            self.metrics["successful_queries"] += 1

        self._conversation_summary = state.get("conversation_summary", "")
        self.conversation_history.append({
            "question": question,
            "answer": state.get("answer", ""),
            "intent_type": state.get("intent_type"),
            "confidence": state.get("confidence", 0.0),
            "node_path": state.get("node_path", []),
            "timestamp": time.time(),
        })

        return {
            "answer": state.get("answer", ""),
            "confidence": state.get("confidence", 0.0),
            "intent_type": state.get("intent_type"),
            "rejected": rejected,
            "sources": state.get("sources", []),
            "recommendation": state.get("tool_result")
                if state.get("tool_name") == "recommend_plan" else None,
            "algorithm": "dp" if state.get("tool_name") == "recommend_plan" else None,
            "is_optimal": True if state.get("tool_name") == "recommend_plan" else None,
            "node_path": state.get("node_path", []),
            "timings": state.get("timings", {}),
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
