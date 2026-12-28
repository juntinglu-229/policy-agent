"""
query_rewrite_node — 查询改写节点（在 retrieve_node 前插入）
把用户口语化问题改写为更适合语义检索的专业表达，提升召回率。

示例：
  输入: "买3000元冰箱能补贴多少"
  改写: "家电以旧换新冰箱3000元购新补贴金额计算标准"

设计：
- 只对 POLICY_QA / DATA_QUERY / COMPLEX 意图触发（CALCULATION/RECOMMENDATION 走工具，不需要）
- 改写失败时原样透传，不影响主流程
- 耗时约 500-800ms（DeepSeek turbo），用 deepseek-chat 的 fast 路径
"""

import time
from nodes.state import AgentState

_REWRITE_PROMPT = """你是一个信息检索专家。把用户问题改写为更适合在政策文件中检索的表达。
要求：
1. 保留核心意图，补充专业术语
2. 展开缩写（"换新"→"以旧换新"，"补贴"→"购新补贴"等）
3. 只输出改写后的查询，不要解释

用户问题：{question}
改写后："""


def query_rewrite_node(state: AgentState) -> dict:
    """查询改写节点：在检索前优化查询表达"""
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("rewrite")

    question = state["question"]
    intent = state.get("intent_type", "POLICY_QA")

    # 只对检索类意图改写，工具类不需要
    if intent in ("CALCULATION", "RECOMMENDATION", "COMPLEX"):
        return {"node_path": path}  # 工具类/复杂类不需要改写

    try:
        from llm_client import get_llm_client

        llm = get_llm_client()
        rewritten = llm.chat(
            [{"role": "user", "content": _REWRITE_PROMPT.format(question=question)}]
        ).strip()

        # 简单校验：改写结果不能太短或太长
        if 5 < len(rewritten) < 200:
            rewrite_ms = (time.time() - t0) * 1000
            return {
                "question": rewritten,  # 检索用改写后的
                "original_question": state.get("original_question")
                or state["question"],  # 保留用户原话
                "node_path": path,
                "timings": {**state.get("timings", {}), "rewrite_ms": rewrite_ms},
            }
    except Exception:
        pass  # 失败透传原始问题

    return {
        "node_path": path,
        "timings": {
            **state.get("timings", {}),
            "rewrite_ms": (time.time() - t0) * 1000,
        },
    }
