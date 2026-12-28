"""
fallback_node — 降级兜底节点
触发条件：
  1. 意图置信度 < 0.4（路由不确定）
  2. 安全拒绝
  3. retrieve_node / generate_node 抛出异常
  4. generate_node 生成结果为空

降级逻辑：
  - 安全拒绝 → 固定话术
  - 置信度低 / 异常 → 模板答案 + 提示用户换问法
  - 有检索结果但生成失败 → 直接展示检索片段
"""

from nodes.state import AgentState


_REJECTION_TEMPLATE = """抱歉，您的问题涉及不当内容，无法为您解答。

如需正规政策咨询，请：
1. 拨打政务服务热线 12345
2. 访问政府官方网站
3. 前往当地政务服务中心"""

_LOW_CONFIDENCE_TEMPLATE = """抱歉，我对您问题的理解不够确定，可能无法给出准确答案。

建议您：
1. 换一种方式描述您的问题
2. 加入具体产品名称（如"冰箱"、"手机"）或金额
3. 明确您想了解的是补贴标准、申请流程还是推荐方案

我可以回答的问题类型：
✓ 家电/数码/汽车的补贴标准是多少
✓ 补贴金额精确计算（告诉我购买金额）
✓ 在预算内推荐最优换新方案
✓ 申请流程和条件"""

_ERROR_TEMPLATE = """抱歉，系统处理您的问题时遇到了临时问题，请稍后重试。

如需立即获取信息，请拨打政务服务热线 12345。"""

_OUT_OF_SCOPE_TEMPLATE = """抱歉，您的问题超出了本系统的服务范围。

本系统专注于济南市消费品以旧换新政策的相关咨询，包括：
1. 家电、数码、汽车、电动自行车的补贴标准与申领流程
2. 个人最优换新方案计算
3. 相关政策文件查询

如需其他政务咨询，请：
1. 拨打政务服务热线 12345
2. 访问济南市政府官网 www.jinan.gov.cn"""


def fallback_node(state: AgentState) -> dict:
    path = list(state.get("node_path", []))
    path.append("fallback")

    rejection_reason = state.get("rejection_reason", "")
    should_reject = state.get("should_reject", False)
    error = state.get("error")
    retrieved = state.get("retrieved_docs", [])

    # 安全拒绝
    if should_reject and rejection_reason and "敏感词" in rejection_reason:
        answer = _REJECTION_TEMPLATE

    # 领域不相关
    elif (
        should_reject
        and rejection_reason
        and ("与政策无关" in rejection_reason or "政策无关" in rejection_reason)
    ):
        answer = _OUT_OF_SCOPE_TEMPLATE

    # 有检索结果但生成失败 → 直接展示片段
    elif error and "generate_node" in (error or "") and retrieved:
        snippets = "\n\n".join(
            f"**{d['source']}**\n{d['content'][:300]}..." for d in retrieved[:2]
        )
        answer = f"以下是相关政策原文片段，供您参考：\n\n{snippets}\n\n如需详细解读，请稍后重试或拨打 12345。"

    # 置信度低或其他异常
    elif error:
        answer = _ERROR_TEMPLATE
    else:
        answer = _LOW_CONFIDENCE_TEMPLATE

    return {
        "answer": answer,
        "sources": [],
        "confidence": 0.0,
        "node_path": path,
        "error": None,  # fallback 处理后清掉 error，让 format_node 正常工作
    }
