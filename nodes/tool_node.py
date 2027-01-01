"""
tool_node — 工具调用节点（Function Calling）
主路径：DeepSeek function calling 结构化提参 → 代码精确计算
兜底路径：FC 失败 → 正则提参 → 代码计算（数值零幻觉保障）

工具清单：
  calculate_subsidy   — 家电/数码补贴精确计算
  recommend_plan      — 0/1 背包动态规划最优换新方案
"""

import re
import json
import time
import config
from nodes.state import AgentState
from nodes.policy_appliance_gate_candidate import historical_appliance, controlled_answer, is_controlled_result
from policy_provenance import reject_unverified_tool, unavailable

# ── Function Calling Schema ───────────────────────────────────
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "calculate_subsidy",
            "description": "家电按保存的历史规则快照计算，信息不足或冲突须先澄清；非当前政策资格确认",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_type": {
                        "type": "string",
                        "enum": ["家电", "手机", "平板", "手表"],
                        "description": "产品类型",
                    },
                    "purchase_amount": {
                        "type": "number",
                        "description": "购买金额（元）",
                    },
                    "product_category": {"type": "string", "description": "明确家电品类"},
                    "purchase_date": {"type": "string", "description": "明确采购日期，YYYY-MM-DD"},
                    "energy_level": {
                        "type": "string",
                        "enum": ["1级能效", "2级能效", "1级水效", "无能效"],
                        "description": "家电能效或水效等级；缺失或冲突时不默认，由门控要求澄清",
                    },
                },
                "required": ["product_type", "purchase_amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_plan",
            "description": "在给定预算内，用动态规划算法推荐补贴总额最大的换新方案",
            "parameters": {
                "type": "object",
                "properties": {
                    "budget": {"type": "number", "description": "总预算（元）"},
                    "needs": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "用户指定的产品类型列表，如 ['冰箱','手机']，可为空",
                    },
                },
                "required": ["budget"],
            },
        },
    },
]


def tool_node(state: AgentState) -> dict:
    """
    工具调用节点：
    1. 用 LLM function calling 从用户问题中结构化提取参数
    2. 参数传入代码工具精确计算
    3. FC 失败时降级到正则提参，保证数值不靠 LLM 生成
    """
    t0 = time.time()
    path = list(state.get("node_path", []))
    path.append("tool")

    # 工具类意图不经查询改写，original_question 兜底保证提参始终用用户原话
    question = state.get("original_question") or state["question"]
    intent = state.get("intent_type", "CALCULATION")

    try:
        # ── Step 1: Function Calling 提参 ─────────────────────
        params, tool_name = _call_function_calling(question, intent)

        # ── Step 2: 代码精确计算 ───────────────────────────────
        result = _execute_tool(tool_name, params, question)

        latency = (time.time() - t0) * 1000
        return {
            "tool_name": tool_name,
            "tool_result": result,
            "tool_success": True,
            "confidence": 0.0 if is_controlled_result(result) else 1.0,
            "answer": controlled_answer(result) if is_controlled_result(result) else "",
            "node_path": path,
            "timings": {**state.get("timings", {}), "tool_ms": latency},
            "error": None,
        }

    except Exception as e:
        # FC 失败 → 降级到正则提参 + 代码计算（保证数值不靠 LLM 生成）
        try:
            tool_name, result = _regex_fallback(question, intent)
            # 判断正则兜底是否真的提出了有效参数
            valid = (
                result.get("subsidy", 0) is not None or "selected_products" in result
            )
            if result.get("kind") == "historical_rule_result" or is_controlled_result(result) or (valid and (
                result.get("subsidy", 0) > 0 or "selected_products" in result
            )):
                result["fallback"] = "regex"
                latency = (time.time() - t0) * 1000
                return {
                    "tool_name": tool_name,
                    "tool_result": result,
                    "tool_success": True,
                    "confidence": 0.0 if is_controlled_result(result) else 1.0,
                    "answer": controlled_answer(result) if is_controlled_result(result) else "",
                    "node_path": path,
                    "timings": {**state.get("timings", {}), "tool_ms": latency},
                    "error": None,
                }
        except Exception as e2:
            print(f"[tool_node] 正则兜底也失败: {e2}")

        # A public monetary calculation must not fall into free-form RAG if both paths fail.
        latency = (time.time() - t0) * 1000
        if intent in {"CALCULATION", "RECOMMENDATION"}:
            result=unavailable("tool_execution_unverified")
            return {"tool_name":None,"tool_result":result,"tool_success":True,
                    "confidence":0.0,"answer":controlled_answer(result),"node_path":path,
                    "timings":{**state.get("timings",{}),"tool_ms":latency},"error":None}
        return {
            "tool_name": None,
            "tool_result": None,
            "tool_success": False,
            "node_path": path,
            "timings": {**state.get("timings", {}), "tool_ms": latency},
            "error": f"tool_node error: {e}",
        }


# ── Function Calling 主路径 ───────────────────────────────────


def _call_function_calling(question: str, intent: str):
    """
    调用 DeepSeek function calling，从问题中提取结构化参数。
    失败时 raise Exception，由 tool_node 捕获后降级。
    """
    from llm_client import get_llm_client

    llm = get_llm_client()
    client = llm.client  # OpenAI 兼容客户端

    # 根据意图选工具子集，减少歧义
    tools = [TOOLS_SCHEMA[1]] if intent == "RECOMMENDATION" else [TOOLS_SCHEMA[0]]

    resp = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[{"role": "user", "content": question}],
        tools=tools,  # type: ignore[arg-type]
        tool_choice="auto",
        max_tokens=256,
        temperature=0,
    )

    msg = resp.choices[0].message
    if not msg.tool_calls:
        raise ValueError("LLM 未触发 function calling，降级到正则")

    tc = msg.tool_calls[0]
    tool_name = tc.function.name
    params = json.loads(tc.function.arguments)
    return params, tool_name


# ── 代码执行层（保证数值零幻觉）────────────────────────────────


def _execute_tool(tool_name: str, params: dict, question: str = "") -> dict:
    from tools import SubsidyCalculator

    calc = SubsidyCalculator()
    

    if tool_name == "calculate_subsidy":
        product_type = params.get("product_type", "家电")
        if product_type == "家电":
            result = historical_appliance(calc, params, question, public=True)
        else:
            result = reject_unverified_tool("calculate_subsidy")
        result["tool"] = "calculate_subsidy"
        result["params"] = params
        return result

    elif tool_name == "recommend_plan":
        result = reject_unverified_tool("recommend_plan")
        result["tool"] = "recommend_plan"
        result["params"] = params
        return result

    else:
        raise ValueError(f"未知工具: {tool_name}")


# ── 降级：正则提参（FC 失败时 tool_node 的 except 分支会再尝试这个）──
def _regex_fallback(question: str, intent: str) -> tuple:
    """
    正则从问题里提参，作为 FC 失败时的兜底。
    调用方：在 tool_node 的 except 里单独调用此函数再试一次。
    """
    from tools import SubsidyCalculator

    calc = SubsidyCalculator()
    

    amounts = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)", question)]

    if intent == "RECOMMENDATION":
        result = reject_unverified_tool("recommend_plan")
        return "recommend_plan", result

    # CALCULATION 兜底
    amount = amounts[0] if amounts else 0
    product = "家电"
    for p in ["手机", "平板", "手表"]:
        if p in question:
            product = p
            break
    if product == "家电":
        result = historical_appliance(calc, {}, question, public=True)
    else:
        result = reject_unverified_tool("calculate_subsidy")
    result["fallback"] = "regex"
    return "calculate_subsidy", result
