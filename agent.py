"""
agent.py — 向后兼容薄包装层
app.py 和外部调用不需要改任何代码，内部已改为走 LangGraph。

原 PolicyAgent 接口完全保留：
  - __init__ / initialize
  - query(question, return_sources, user_location) → dict
  - batch_query / evaluate / get_metrics / get_conversation_history / clear_history
"""

from typing import List, Dict, Optional
import threading
import time
from agent_graph import (
    get_graph,
    route_after_intent,
    route_after_retrieve,
    route_after_tool,
    route_after_generate,
    route_after_plan_execute,
)
from nodes.state import AgentState
from nodes.memory_node import memory_node, compress_history, needs_compression
from nodes.fallback_node import fallback_node


class PolicyAgent:
    """
    政务 AI Agent 对外接口。
    内部由 LangGraph StateGraph 驱动，外部接口与原版完全兼容。
    """

    def __init__(self, enable_advanced_features: bool = True):
        print("初始化 PolicyAgent (LangGraph)...")
        self._graph = None  # 懒加载，initialize() 时编译
        self.conversation_history: List[Dict] = []
        self._conversation_summary: str = ""
        self._summary_lock = (
            threading.Lock()
        )  # 保护 _conversation_summary（主线程读写 + 后台压缩线程写）
        self._compressing = False  # 是否有后台压缩线程在途（持 _summary_lock 读写）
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
        # 预热：触发所有单例初始化（BGE + BM25），后续请求直接复用
        from nodes.retrieve_node import _get_kb, _get_retriever

        print("预热知识库...")
        self.kb = _get_kb(force_rebuild=force_rebuild)  # 暴露给 app.py 的 /policies、/kb/* 等接口
        print("预热检索器（BGE + BM25）...")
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
            "original_question": question,  # 保留原始问题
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
            "conversation_summary": self._get_summary(),
            "timings": {},
            "token_usage": {},
            "node_path": [],
            "error": None,
        }

        # ── 执行图 ────────────────────────────────────────────
        try:
            final_state: AgentState = self._graph.invoke(init_state)

            # 保存多轮记忆（持锁写回；超阈值触发后台压缩，不阻塞返回）
            self._set_summary(final_state.get("conversation_summary", ""))

            latency = (time.time() - start) * 1000
            self.metrics["latency_history_ms"].append(latency)
            self._update_avg_latency(latency)

            rejected = final_state.get("should_reject", False)
            if rejected:
                self.metrics["rejected_queries"] += 1
            else:
                self.metrics["successful_queries"] += 1

            # ── 保存对话历史 ──────────────────────────────────
            self.conversation_history.append(
                {
                    "question": question,
                    "answer": final_state.get("answer", ""),
                    "intent_type": final_state.get("intent_type"),
                    "confidence": final_state.get("confidence", 0.0),
                    "node_path": final_state.get("node_path", []),
                    "timings": final_state.get("timings", {}),
                    "token_usage": final_state.get("token_usage", {}),
                    "timestamp": time.time(),
                }
            )

            # ── 组装返回值（兼容原接口）──────────────────────
            result: Dict = {
                "answer": final_state.get("answer", ""),
                "confidence": final_state.get("confidence", 0.0),
                "intent_type": final_state.get("intent_type"),
                "rejected": rejected,
                "sources": final_state.get("sources", []) if return_sources else [],
                # 推荐相关字段
                "recommendation": final_state.get("tool_result")
                if final_state.get("tool_name") == "recommend_plan"
                else None,
                "algorithm": "dp"
                if final_state.get("tool_name") == "recommend_plan"
                else None,
                "is_optimal": True
                if final_state.get("tool_name") == "recommend_plan"
                else None,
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
        from llm_client import get_llm_client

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
            "conversation_summary": self._get_summary(),
            "timings": {},
            "token_usage": {},
            "node_path": [],
            "error": None,
        }

        try:
            # ── 阶段1：意图识别 ──────────────────────────────
            yield {"type": "intent", "message": "正在识别意图..."}
            state.update(intent_node(state))

            # 与图路径共用 route_after_intent：拒绝/低置信统一走 fallback
            route = route_after_intent(state)
            if route == "fallback":
                state.update(fallback_node(state))
                yield {
                    "type": "complete",
                    "result": self._finalize(state, question, start),
                }
                return

            # ── 阶段2：工具 或 检索 ─────────────────────────
            if route == "tool":
                yield {"type": "tool", "message": "正在调用工具计算..."}
                state.update(tool_node(state))
                tool_route = route_after_tool(state)
                if tool_route == "format":
                    # Controlled clarification/historical-unavailable result is already an answer.
                    # Keep streaming consistent with the synchronous graph; never generate numbers from missing data.
                    from nodes.format_node import format_node
                    state.update(format_node(state))
                    if state.get("answer"):
                        yield {"type": "chunk", "content": state["answer"]}
                    yield {"type": "complete", "result": self._finalize(state, question, start)}
                    return
                if tool_route == "retrieve":
                    # 工具失败降级到检索（与图路径 tool→retrieve 边一致，不做改写）
                    yield {"type": "retrieval", "message": "工具未命中，转为检索..."}
                    state.update(retrieve_node(state))
            elif route == "plan_execute":
                # 复杂对比类：走 Plan-and-Execute 子图（Planner → Send 并行检索 → Synthesizer）
                yield {"type": "planning", "message": "正在拆解复杂问题..."}
                from nodes.plan_execute_node import get_plan_execute_graph

                sub_out = get_plan_execute_graph().invoke(
                    {
                        "question": state.get("question", ""),
                        "node_path": list(state.get("node_path", [])),
                        "timings": dict(state.get("timings", {})),
                        "conversation_summary": state.get("conversation_summary", ""),
                        "subtask_results": [],
                    }
                )
                state.update(
                    {k: v for k, v in sub_out.items() if k != "subtask_results"}
                )
                state["subtask_results"] = []
                # 与图路径共用 route_after_plan_execute：子图失败/空答案走 fallback 兜底
                if route_after_plan_execute(state) == "fallback":
                    state.update(fallback_node(state))
                # 非流式答案按整块吐出，前端 chunk 累积逻辑可直接兼容
                if state.get("answer"):
                    yield {"type": "chunk", "content": state["answer"]}
                yield {
                    "type": "complete",
                    "result": self._finalize(state, question, start),
                }
                return
            else:  # "retrieve"
                yield {"type": "retrieval", "message": "正在检索政策..."}
                # Query Rewrite（检索类先改写）
                rewrite_result = query_rewrite_node(state)
                if rewrite_result.get("question"):
                    state.update(rewrite_result)
                state.update(retrieve_node(state))
                # 与图路径共用 route_after_retrieve：检索空/出错不进生成阶段
                if route_after_retrieve(state) == "fallback":
                    state.update(fallback_node(state))
                    yield {
                        "type": "complete",
                        "result": self._finalize(state, question, start),
                    }
                    return

            # ── 阶段3：流式生成 ──────────────────────────────
            yield {"type": "generating", "message": "正在生成答案..."}
            llm = get_llm_client()
            messages = self._build_generate_messages(state)
            answer_parts = []
            for chunk in llm.chat_stream(messages):
                answer_parts.append(chunk)
                yield {"type": "chunk", "content": chunk}

            state["answer"] = "".join(answer_parts)

            # 与图路径共用 route_after_generate：空答案走 fallback
            # （前端 complete 事件用 result.answer 整体覆盖 chunk 累积，模板可替换残余 chunk）
            if route_after_generate(state) == "fallback":
                state.update(fallback_node(state))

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
        # 生成答案用用户原话（question 可能已被改写节点覆盖为检索用改写句）
        question = state.get("original_question") or state.get("question", "")
        docs = [
            Document(
                page_content=d["content"], metadata={"source": d.get("source", "")}
            )
            for d in state.get("retrieved_docs", [])
        ]

        if intent == "CALCULATION" and tool_result:
            messages = builder.build_calculation_prompt(question, tool_result)
        elif intent == "RECOMMENDATION" and tool_result:
            messages = builder.build_recommendation_prompt(question, tool_result)
        elif intent == "COMPLEX":
            messages = builder.build_complex_prompt(question, {"综合政策": docs})
        else:
            messages = builder.build_policy_qa_prompt(question, docs)

        # 注入多轮记忆
        summary = state.get("conversation_summary", "")
        if summary and messages:
            messages[0]["content"] = (
                f"【对话历史】\n{summary}\n\n" + messages[0]["content"]
            )
        return messages

    def _get_summary(self) -> str:
        """持锁读取当前对话摘要"""
        with self._summary_lock:
            return self._conversation_summary

    def _set_summary(self, value: str) -> None:
        """持锁写回摘要；超阈值且无压缩在途时触发后台压缩（daemon 线程，不阻塞主链路）
        已知限制：并发请求同时写摘要时后写覆盖先写（丢一轮追加），单机低并发场景可接受
        """
        with self._summary_lock:
            self._conversation_summary = value or ""
            snapshot = self._conversation_summary
            should_start = needs_compression(snapshot) and not self._compressing
            if should_start:
                self._compressing = True
        if should_start:
            threading.Thread(
                target=self._background_compress, args=(snapshot,), daemon=True
            ).start()

    def _background_compress(self, snapshot: str) -> None:
        """后台压缩线程体：全程吞异常；仅当摘要未被新一轮对话修改时才写回，避免覆盖新内容"""
        try:
            compressed = compress_history(snapshot)
            with self._summary_lock:
                if self._conversation_summary == snapshot:
                    self._conversation_summary = compressed
        except Exception as e:
            print(f"[memory] 后台压缩线程异常（已忽略）: {e}")
        finally:
            with self._summary_lock:
                self._compressing = False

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

        # 流式路径不走图内 memory 节点，这里补做本轮追加（纯字符串轻量操作，不调 LLM）
        state.update(memory_node(state))
        self._set_summary(state.get("conversation_summary", ""))
        self.conversation_history.append(
            {
                "question": question,
                "answer": state.get("answer", ""),
                "intent_type": state.get("intent_type"),
                "confidence": state.get("confidence", 0.0),
                "node_path": state.get("node_path", []),
                "timestamp": time.time(),
            }
        )

        return {
            "answer": state.get("answer", ""),
            "confidence": state.get("confidence", 0.0),
            "intent_type": state.get("intent_type"),
            "rejected": rejected,
            "sources": state.get("sources", []),
            "recommendation": state.get("tool_result")
            if state.get("tool_name") == "recommend_plan"
            else None,
            "algorithm": "dp" if state.get("tool_name") == "recommend_plan" else None,
            "is_optimal": True if state.get("tool_name") == "recommend_plan" else None,
            "node_path": state.get("node_path", []),
            "timings": state.get("timings", {}),
            "token_usage": state.get("token_usage", {}),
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
            results.append(
                {
                    "question": q,
                    "ok": ok,
                    "latency_ms": lat,
                    "confidence": r.get("confidence", 0),
                    "answer": r.get("answer"),
                }
            )
        return {
            "accuracy": correct / max(total, 1),
            "avg_latency_ms": sum(latencies) / max(len(latencies), 1),
            "total": total,
            "correct": correct,
            "results": results,
        }

    def get_conversation_history(self) -> List[Dict]:
        return self.conversation_history

    def clear_history(self):
        self.conversation_history = []
        with self._summary_lock:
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
