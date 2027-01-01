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
from nodes.policy_appliance_gate_candidate import historical_appliance

# Local archived fixture for software arithmetic only, after the 2025-01-20 published document.
HISTORICAL_DATE = "2025-02-01"
HISTORICAL_CATEGORY = "电冰箱"


@pytest.fixture
def calc():
    return SubsidyCalculator()


@pytest.fixture
def engine():
    return RecommendationEngine()


# ── 补贴计算器：家电（能效等级）──────────────────────────────

class TestApplianceSubsidy:
    def test_2级能效_15_percent(self, calc):
        r = calc.calculate_appliance_subsidy(3000, category=HISTORICAL_CATEGORY,
              energy_level="2级能效", purchase_date=HISTORICAL_DATE)
        assert r["subsidy"] == 450.0  # 2025 archive article 2, fixture arithmetic
        assert "2025" in r["policy_source"]

    def test_1级能效_20_percent(self, calc):
        r = calc.calculate_appliance_subsidy(3000, category=HISTORICAL_CATEGORY,
              energy_level="1级能效", purchase_date=HISTORICAL_DATE)
        assert r["subsidy"] == 600.0
        assert "2025" in r["policy_source"]

    def test_无能效_15_percent(self, calc):
        # The archived clause only establishes an upper bound for unlabeled products.
        # Exact 15% here is solely the existing local snapshot fixture, not verified universal eligibility.
        r = calc.calculate_appliance_subsidy(3000, category=HISTORICAL_CATEGORY,
              energy_level="无能效", purchase_date=HISTORICAL_DATE)
        assert r["subsidy"] == 450.0
        assert r["subsidy"] <= 3000 * 0.15

    def test_门控缺能效先澄清(self, calc):
        # The previous implicit 2-tier test is obsolete. The currently approved gate has no silent default.
        r = historical_appliance(calc, {"product_category": HISTORICAL_CATEGORY,
              "purchase_date": HISTORICAL_DATE, "purchase_amount": 3000}, "")
        assert r["kind"] == "clarification" and r["subsidy"] is None
        assert r["missing_fields"] == ["energy_level"]

    def test_超过2000封顶(self, calc):
        r = calc.calculate_appliance_subsidy(20000, category=HISTORICAL_CATEGORY,
              energy_level="1级能效", purchase_date=HISTORICAL_DATE)
        assert r["subsidy"] == 2000.0

    def test_低于最低金额(self, calc):
        # 500 minimum is a local snapshot fixture only; not independently established by archived article 2.
        r = calc.calculate_appliance_subsidy(100, category=HISTORICAL_CATEGORY,
              energy_level="2级能效", purchase_date=HISTORICAL_DATE)
        assert r["subsidy"] == 0.0
        assert "2025" in r["policy_source"]

    def test_返回能效等级(self, calc):
        r = calc.calculate_appliance_subsidy(3000, category=HISTORICAL_CATEGORY,
              energy_level="1级能效", purchase_date=HISTORICAL_DATE)
        assert r["energy_level"] == "1级能效"
        assert r["subsidy"] == 600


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
            {"type": "家电", "category": HISTORICAL_CATEGORY, "amount": 3000,
             "energy_level": "2级能效", "purchase_date": HISTORICAL_DATE},
            {"type": "数码", "category": "手机", "amount": 5000, "purchase_date": HISTORICAL_DATE},
        ]
        r = calc.calculate_total_subsidy(shopping_list)
        # Archived 2025 fixture: appliance 450 + phone capped at 500 (synthetic price below archived price cap).
        assert r["total_subsidy"] == 950.0
        assert r["items_count"] == 2 and r["complete"]
        assert [d["subsidy"] for d in r["details"]] == [450, 500]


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


class TestRuleSelectionMechanics:
    @pytest.fixture
    def synthetic_calc(self):
        c = SubsidyCalculator()
        common = {"effective_from":"2030-01-01","effective_to":"2030-12-31",
                  "max_per_item":9999,"min_purchase":0}
        c.rules = {
            "家电": {**common, "categories":["电冰箱","家用灶具"],
                      "tiers":{"不限":0.11, "1级能效":0.33}, "source":"SYNTHETIC_GROUP_A"},
            "济南自主家电品类": {**common,
                      "categories":["扫地机器人（含洗地机）","家用燃气灶（含集成灶）"],
                      "tiers":{"1级能效":0.22}, "source":"SYNTHETIC_GROUP_B"},
        }
        return c

    def test_same_date_category_before_first_rule(self, synthetic_calc):
        r = synthetic_calc.calculate_appliance_subsidy(1000,"洗地机","1级能效","2030-02-01")
        assert (r["subsidy"],r["policy_source"]) == (220.0,"SYNTHETIC_GROUP_B")

    def test_exact_canonical_beats_alias(self, synthetic_calc):
        r = synthetic_calc.calculate_appliance_subsidy(1000,"家用灶具","1级能效","2030-02-01")
        assert (r["subsidy"],r["category"],r["policy_source"]) == (330.0,"家用灶具","SYNTHETIC_GROUP_A")

    def test_only_configured_unrestricted_tier_fallback(self, synthetic_calc):
        r = synthetic_calc.calculate_appliance_subsidy(1000,"电冰箱","2级能效","2030-02-01")
        assert (r["subsidy"],r["policy_source"]) == (110.0,"SYNTHETIC_GROUP_A")

    def test_explicit_tier_precedes_unrestricted(self, synthetic_calc):
        r = synthetic_calc.calculate_appliance_subsidy(1000,"电冰箱","1级能效","2030-02-01")
        assert r["subsidy"] == 330.0

    def test_unrecognized_energy_does_not_get_unrestricted_numeric(self, synthetic_calc):
        r = synthetic_calc.calculate_appliance_subsidy(1000,"电冰箱","UNKNOWN","2030-02-01")
        assert r["subsidy"] == 0 and r["eligible"] is False

    def test_overlap_same_category_is_ambiguous(self, synthetic_calc):
        synthetic_calc.rules["济南自主家电品类"]["categories"].append("电冰箱")
        r = synthetic_calc.calculate_appliance_subsidy(1000,"电冰箱","1级能效","2030-02-01")
        assert r["subsidy"] is None and r["missing_fields"] == ["policy_rule"]

    def test_no_matching_date_never_uses_another_year(self, synthetic_calc):
        r = synthetic_calc.calculate_appliance_subsidy(1000,"电冰箱","1级能效","2031-02-01")
        assert r["policy_source"] is None

    def test_shopping_missing_context_is_unknown_total(self, calc):
        items=[{"type":"家电","category":HISTORICAL_CATEGORY,"amount":3000},
               {"type":"数码","category":"手机","amount":5000,"purchase_date":HISTORICAL_DATE}]
        r=calc.calculate_total_subsidy(items)
        assert r["total_subsidy"] is None and not r["complete"]
        assert r["known_subsidy_subtotal"] == 500
        assert r["details"][0]["missing_fields"] == ["purchase_date","energy_level"]

    def test_shopping_invalid_date_is_unknown_total(self, calc):
        items=[{"type":"家电","category":HISTORICAL_CATEGORY,"amount":3000,
                "purchase_date":"malformed","energy_level":"2级能效"}]
        r=calc.calculate_total_subsidy(items)
        assert r["total_subsidy"] is None and r["details"][0]["missing_fields"]==["purchase_date"]

    def test_shopping_no_stored_rule_is_unknown_total(self, synthetic_calc):
        items=[{"type":"家电","category":"电冰箱","amount":1000,
                "purchase_date":"2031-02-01","energy_level":"1级能效"}]
        r=synthetic_calc.calculate_total_subsidy(items)
        assert r["total_subsidy"] is None and r["details"][0]["missing_fields"]==["policy_rule"]
