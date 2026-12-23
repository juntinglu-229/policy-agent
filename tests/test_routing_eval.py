"""
test_routing_eval.py — 离线回归：用 eval/eval_dataset.json 的 37 条非拒绝题
检验正则路由准确率（不调 LLM，纯规则）。

背景：2026-12-22 基线路由只对 29/40 = 72.5%；修改权重/置信度后目标 ≥ 90%。
"""
import json
import os
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
import importlib

intent_node = importlib.import_module("nodes.intent_node")

_DATASET = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "eval", "eval_dataset.json",
)


def _cases():
    with open(_DATASET, "r", encoding="utf-8") as f:
        data = json.load(f)
    # 只测有明确 intent 类型、且不是 REJECTED（拒绝由 L1 安全/相关性链路处理）的题
    return [c for c in data if c.get("intent") in
            ("POLICY_QA", "CALCULATION", "RECOMMENDATION", "COMPLEX", "DATA_QUERY")]


def test_regex_routing_accuracy_at_least_90_percent():
    """离线正则路由在标注集上的准确率必须 ≥ 90%。"""
    cases = _cases()
    assert len(cases) >= 30
    correct = 0
    wrong = []
    # 屏蔽 LLM 兜底，确保结果完全来自正则
    with mock.patch.object(intent_node, "_llm_routing",
                           lambda q: ("POLICY_QA", 0.5)):
        for c in cases:
            intent, _ = intent_node._l2_routing(c["question"])
            if intent == c["intent"]:
                correct += 1
            else:
                wrong.append((c["id"], c["intent"], intent, c["question"]))
    acc = correct / len(cases)
    assert acc >= 0.90, f"路由准确率 {acc:.1%} 低于 90%；错误：{wrong}"


@pytest.mark.parametrize("question,expected", [
    ("济南市家电以旧换新单台最高补贴多少元？", "POLICY_QA"),
    ("智能手表购新补贴最高多少？", "POLICY_QA"),
    ("哪些家电品类可以参与以旧换新补贴？", "POLICY_QA"),
    ("山东省家电以旧换新实施方案的总体目标是什么？", "POLICY_QA"),
    ("以旧换新补贴和消费券可以同时使用吗？", "COMPLEX"),
    ("15000元预算，想买冰箱和手机，哪种方案补贴最多？", "RECOMMENDATION"),
    ("5000元预算只想买手机，最多能补贴多少？", "RECOMMENDATION"),
    ("买3000元的冰箱能补贴多少钱？", "CALCULATION"),
    ("购买12000元的空调补贴是多少？", "CALCULATION"),
])
def test_previously_misrouted_cases(question, expected):
    with mock.patch.object(intent_node, "_llm_routing",
                           lambda q: ("POLICY_QA", 0.5)):
        intent, _ = intent_node._l2_routing(question)
    assert intent == expected, f"{question} -> {intent}, expected {expected}"


def test_single_hit_confidence_above_threshold():
    """单条正则命中置信度须 ≥ CONFIDENCE_THRESHOLD，避免被误丢 fallback。"""
    conf = intent_node._l2_routing("如何申请以旧换新补贴")[1]
    assert conf >= intent_node.CONFIDENCE_THRESHOLD
