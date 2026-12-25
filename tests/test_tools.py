"""
test_tools.py — 补贴计算器和推荐引擎的单元测试
纯逻辑测试，不依赖 LLM / 模型加载。
"""
import os
import sys

# 保证能 import 项目根目录的模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from tools import SubsidyCalculator, RecommendationEngine


@pytest.fixture
def calc():
    return SubsidyCalculator()


@pytest.fixture
def engine():
    return RecommendationEngine()


# ── 补贴计算器：家电（能效等级）──────────────────────────────

class TestApplianceSubsidy:
    def test_2级能效_15_percent(self, calc):
        r = calc.calculate_appliance_subsidy(3000, energy_level="2级能效")
        assert r["subsidy"] == 450.0          # 3000 × 15%

    def test_1级能效_20_percent(self, calc):
        r = calc.calculate_appliance_subsidy(3000, energy_level="1级能效")
        assert r["subsidy"] == 600.0          # 3000 × 20%

    def test_无能效_15_percent(self, calc):
        r = calc.calculate_appliance_subsidy(3000, energy_level="无能效")
        assert r["subsidy"] == 450.0

    def test_默认能效_2级(self, calc):
        r = calc.calculate_appliance_subsidy(3000)
        assert r["subsidy"] == 450.0          # 默认 2级能效 15%

    def test_超过2000封顶(self, calc):
        r = calc.calculate_appliance_subsidy(20000, energy_level="1级能效")
        assert r["subsidy"] == 2000.0         # 20000×20%=4000，封顶2000

    def test_低于最低金额(self, calc):
        r = calc.calculate_appliance_subsidy(100)
        assert r["subsidy"] == 0.0            # 低于 min_purchase=500

    def test_返回能效等级(self, calc):
        r = calc.calculate_appliance_subsidy(3000, energy_level="1级能效")
        assert r["energy_level"] == "1级能效"


# ── 补贴计算器：数码产品 ─────────────────────────────────────

class TestDigitalSubsidy:
    def test_手机_15_percent(self, calc):
        r = calc.calculate_digital_subsidy("手机", 5000)
        assert r["subsidy"] == 500.0          # 5000×15%=750，上限500

    def test_手机超上限封顶(self, calc):
        r = calc.calculate_digital_subsidy("手机", 10000)
        assert r["subsidy"] == 500.0          # 上限500

    def test_平板_15_percent(self, calc):
        r = calc.calculate_digital_subsidy("平板", 2000)
        assert r["subsidy"] == 300.0          # 2000×15%=300，恰好等于上限

    def test_手表_10_percent(self, calc):
        r = calc.calculate_digital_subsidy("手表", 1000)
        assert r["subsidy"] == 100.0          # 1000×10%=100

    def test_未知产品类型(self, calc):
        r = calc.calculate_digital_subsidy("不存在的产品", 1000)
        assert r.get("subsidy", 0) == 0
        assert r.get("eligible") is False


# ── 推荐引擎：背包 DP ────────────────────────────────────────

class TestRecommendation:
    def test_预算内推荐非空(self, engine):
        r = engine.recommend_max_subsidy_plan(10000, algorithm="dp")
        assert len(r["selected_products"]) > 0

    def test_总价不超过预算(self, engine):
        r = engine.recommend_max_subsidy_plan(10000, algorithm="dp")
        assert r["total_price"] <= 10000

    def test_标记全局最优(self, engine):
        r = engine.recommend_max_subsidy_plan(10000, algorithm="dp")
        assert r["is_optimal"] is True
        assert r["algorithm_used"] == "dp_multi_objective"

    def test_需求过滤(self, engine):
        r = engine.recommend_max_subsidy_plan(10000, ["手机"], algorithm="dp")
        assert all(p["name"] == "手机" for p in r["selected_products"])

    def test_贪心对比存在(self, engine):
        g = engine.recommend_max_subsidy_plan(10000, algorithm="greedy")
        assert g["algorithm_used"] == "greedy"
        assert g["is_optimal"] is False

    def test_小预算可能无方案(self, engine):
        r = engine.recommend_max_subsidy_plan(100, algorithm="dp")
        # 100元预算可能选不出产品，但不应报错
        assert "selected_products" in r


# ── 多商品总补贴 ────────────────────────────────────────────

class TestTotalSubsidy:
    def test_购物清单汇总(self, calc):
        shopping_list = [
            {"type": "家电", "category": "冰箱", "amount": 3000},
            {"type": "数码", "category": "手机", "amount": 5000},
        ]
        r = calc.calculate_total_subsidy(shopping_list)
        # 家电450 + 手机500 = 950
        assert r["total_subsidy"] == 950.0
        assert r["items_count"] == 2


# ── 品类约束（政策：每人每类可补贴1件）──────────────────────

class TestGroupedDP:
    def test_每品类最多1件(self, engine):
        r = engine.recommend_max_subsidy_plan(20000, None, algorithm="dp")
        names = [p["name"] for p in r["selected_products"]]
        assert len(names) == len(set(names)), f"同一品类选了多件: {names}"

    def test_大类需求展开(self, engine):
        r = engine.recommend_max_subsidy_plan(8000, ["家电"], algorithm="dp")
        assert len(r["selected_products"]) > 0
        assert all(p["type"] == "家电" for p in r["selected_products"])

    def test_数码大类需求展开(self, engine):
        r = engine.recommend_max_subsidy_plan(8000, ["数码"], algorithm="dp")
        assert len(r["selected_products"]) > 0
        assert all(p["type"] == "数码" for p in r["selected_products"])
