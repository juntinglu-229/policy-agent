"""
generate_node — LLM 生成节点
注入检索文档 / 工具结果 / 多轮记忆，调用 LLM 生成最终答案。
记录 token 用量和成本（DeepSeek 价格：输入 ¥0.001/千token，输出 ¥0.002/千token）。
"""

import time
from nodes.state import AgentState
from prompt_builder import PromptBuilder

# DeepSeek 价格（2025年官网，单位：元/千token）
_PRICE_INPUT = 0.001
_PRICE_OUTPUT = 0.002


def generate_node(state: AgentState) -> dict:
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("generate")

    # 生成答案用用户原话（question 可能已被改写节点覆盖为检索用改写句）
    question = state.get("original_question") or state["question"]
    intent = state.get("intent_type", "POLICY_QA")
    retrieved_docs = state.get("retrieved_docs", [])
    tool_result = state.get("tool_result")
    summary = state.get("conversation_summary", "")

    try:
        from llm_client import get_llm_client
        from langchain_core.documents import Document

        llm = get_llm_client()
        builder = PromptBuilder()

        # 把 retrieved_docs 转回 Document 格式（prompt_builder 要求）
        docs = [
            Document(
                page_content=d["content"],
                metadata={"source": d.get("source", "Unknown")},
            )
            for d in retrieved_docs
        ]

        # 注入多轮记忆
        memory_prefix = ""
        if summary:
            memory_prefix = f"【对话历史摘要】\n{summary}\n\n"

        # 按意图选 Prompt 模板
        if intent == "CALCULATION" and tool_result:
            messages = builder.build_calculation_prompt(question, tool_result)
        elif intent == "RECOMMENDATION" and tool_result:
            messages = builder.build_recommendation_prompt(question, tool_result)
        elif intent == "COMPLEX":
            messages = builder.build_complex_prompt(question, {"综合政策": docs})
        else:
            messages = builder.build_policy_qa_prompt(question, docs)

        # 注入记忆到 system message
        if memory_prefix and messages:
            messages[0]["content"] = memory_prefix + messages[0]["content"]

        # 调用 LLM（带 token 统计）
        answer, usage = _chat_with_usage(llm, messages)

        # 计算本次成本
        cost_cny = (
            usage.get("prompt_tokens", 0) * _PRICE_INPUT / 1000
            + usage.get("completion_tokens", 0) * _PRICE_OUTPUT / 1000
        )
        usage["cost_cny"] = round(cost_cny, 5)

        latency = (time.time() - t0) * 1000
        return {
            "answer": answer,
            "sources": state.get("retrieved_docs", [])[:3],
            "token_usage": usage,
            "node_path": path,
            "timings": {**state.get("timings", {}), "generate_ms": latency},
            "error": None,
        }

    except Exception as e:
        latency = (time.time() - t0) * 1000
        return {
            "answer": "",
            "sources": [],
            "token_usage": {},
            "node_path": path,
            "timings": {**state.get("timings", {}), "generate_ms": latency},
            "error": f"generate_node error: {e}",
        }


def _chat_with_usage(llm, messages: list) -> tuple[str, dict]:
    """调用 LLM 并返回 (answer, usage_dict)"""
    import config
    from openai import OpenAI

    client: OpenAI = llm.client
    resp = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=messages,
        temperature=0.7,
        max_tokens=2000,
    )
    answer = resp.choices[0].message.content or ""
    usage = {
        "prompt_tokens": resp.usage.prompt_tokens if resp.usage else 0,
        "completion_tokens": resp.usage.completion_tokens if resp.usage else 0,
    }
    return answer, usage
