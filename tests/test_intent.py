"""
test_intent.py — 意图识别（正则路由层）的单元测试
只测 _l2_routing 正则打分，不触发 LLM 兜底。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from nodes.intent_node import _l2_routing


class TestL2Routing:
    """正则特征打分路由"""

    def test_计算类_多少钱(self):
        intent, conf = _l2_routing("买3000元的冰箱能补贴多少钱")
        assert intent == "CALCULATION"

    def test_计算类_测算(self):
        intent, _ = _l2_routing("帮我测算一下补贴金额")
        assert intent == "CALCULATION"

    def test_推荐类(self):
        intent, _ = _l2_routing("我有10000元预算，推荐最划算的方案")
        assert intent == "RECOMMENDATION"

    def test_对比类(self):
        intent, _ = _l2_routing("家电和手机的补贴政策有什么区别")
        assert intent == "COMPLEX"

    def test_政策问答_标准(self):
        intent, _ = _l2_routing("家电补贴标准是多少")
        assert intent == "POLICY_QA"

    def test_政策问答_流程(self):
        intent, _ = _l2_routing("如何申请以旧换新补贴")
        assert intent == "POLICY_QA"

    def test_置信度范围(self):
        _, conf = _l2_routing("买3000元冰箱能补贴多少钱")
        assert 0 < conf <= 0.95

    def test_置信度随命中数递增(self):
        _, conf1 = _l2_routing("推荐最划算的方案")
        # "推荐"+"方案" 两个正则命中 → 0.6
        assert conf1 == pytest.approx(0.6, abs=0.01)


class TestRejectionKeywords:
    """拒绝关键词（L1 层）"""

    def test_敏感词拒绝(self):
        from nodes.intent_node import intent_node
        state = {
            "question": "怎么钻政策漏洞多领补贴",
            "intent_type": None, "intent_confidence": 0.0,
            "should_reject": False, "rejection_reason": None,
            "node_path": [], "timings": {},
        }
        result = intent_node(state)
        assert result["should_reject"] is True
        assert "漏洞" in result.get("rejection_reason", "")
