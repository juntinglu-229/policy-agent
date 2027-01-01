"""
工具链模块 - 精确计算工具
解决大模型数值幻觉问题，所有数值计算由代码完成
"""
from typing import Dict, List, Tuple
import json
import os
from datetime import date, datetime


# 规则文件路径（相对项目根目录）
_RULES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules", "subsidy_rules.json")

# 兜底规则（规则文件缺失/损坏时使用，保证系统可用）
# 兜底规则仅在规则文件不可读时使用，不能替代带来源和有效期的正式规则。
_FALLBACK_RULES = {
    "家电": {
        "tiers": {"1级能效": 0.15, "1级水效": 0.15},
        "max_per_item": 1500, "min_purchase": 0,
        "categories": ["电冰箱", "洗衣机", "电视机", "空调", "电脑", "热水器"]
    },
    "数码": {
        "手机": {"rate": 0.15, "max": 500, "min_purchase": 1000},
        "平板": {"rate": 0.15, "max": 300, "min_purchase": 800},
        "手表": {"rate": 0.10, "max": 200, "min_purchase": 500}
    },
    "汽车": {
        "燃油车": {"fixed": 10000, "condition": "报废旧车"},
        "新能源": {"fixed": 15000, "condition": "报废旧车"}
    }
}


# Internal fixture arithmetic; public requests must use policy_provenance.py.
class SubsidyCalculator:
    """补贴计算器 - 精确计算补贴金额，规则从 JSON 文件加载"""

    def __init__(self):
        self.rules = self._load_subsidy_rules()
        self.rules_meta = self._load_meta()

    def _load_subsidy_rules(self) -> Dict:
        """
        从 rules/subsidy_rules.json 加载补贴规则。
        政策更新时只需改 JSON 文件，无需改代码、无需重新部署模型。
        文件缺失/损坏时降级到内置兜底规则，保证计算不中断。
        """
        try:
            if os.path.exists(_RULES_FILE):
                with open(_RULES_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    rules = data.get("rules", {}) if isinstance(data, dict) else {}
                    if isinstance(rules, dict) and rules:
                        return rules
        except (json.JSONDecodeError, OSError) as e:
            print(f"⚠️ 补贴规则文件加载失败，使用内置兜底规则: {e}")
        return _FALLBACK_RULES

    def _load_meta(self) -> Dict:
        """加载规则元数据（版本、更新时间、来源说明）"""
        try:
            if os.path.exists(_RULES_FILE):
                with open(_RULES_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return {
                        "schema_version": data.get("schema_version"),
                        "updated_at": data.get("updated_at"),
                        "note": data.get("note"),
                    }
        except Exception:
            pass
        return {}
    
    def calculate_appliance_subsidy(self,
                                   purchase_amount: float,
                                   category: str = None,
                                   energy_level: str = "1级能效",
                                   purchase_date: date | str | None = None) -> Dict:
        """
        计算家电补贴（支持能效等级，符合政策原文）

        Args:
            purchase_amount: 购买金额
            category: 产品类别；空值表示用户尚未提供必要品类
            energy_level: 能效或水效等级
            purchase_date: 计划购买日期，用于匹配政策版本

        Returns:
            {
                "subsidy": 补贴金额,
                "calculation": 计算过程说明,
                "max_subsidy": 最高补贴,
                "actual_rate": 实际补贴率
            }
        """
        if isinstance(purchase_date, str):
            try:
                purchase_date = date.fromisoformat(purchase_date)
            except ValueError:
                return {
                    "subsidy": None, "eligible": None,
                    "calculation": "购买日期格式无效，无法匹配政策版本。",
                    "missing_fields": ["purchase_date"],
                }
        if purchase_date is None:
            purchase_date = date.today()

        current = self.rules.get("家电", {})
        historical = self.rules.get("历史家电规则", {})
        candidates = [current, self.rules.get("济南自主家电品类", {}), historical]
        date_rules = [rule for rule in candidates if rule and
                      rule.get("effective_from") and
                      date.fromisoformat(rule["effective_from"]) <= purchase_date <=
                      date.fromisoformat(rule["effective_to"])]
        rules = date_rules[0] if date_rules else None
        if rules is None:
            return {
                "subsidy": 0, "eligible": False,
                "calculation": f"{purchase_date.isoformat()} 暂无已配置的济南家电补贴规则，未套用其他年份标准。",
                "actual_rate": 0, "max_subsidy": 0,
                "energy_level": energy_level, "purchase_date": purchase_date.isoformat(),
                "policy_source": None, "policy_status": "无对应日期规则，需补充核实政策依据。",
            }

        aliases = {
            "冰箱": "电冰箱", "电视": "电视机", "灶具": "家用燃气灶（含集成灶）",
            "扫地机器人": "扫地机器人（含洗地机）", "洗地机": "扫地机器人（含洗地机）",
            "家用灶具": "家用燃气灶（含集成灶）", "集成灶": "家用燃气灶（含集成灶）",
            "运动相机": "运动相机（含云台相机、全景相机）",
        }
        category_key = category.strip() if isinstance(category, str) else None
        if category_key and not any(category_key in rule.get("categories", []) for rule in date_rules):
            category_key = aliases.get(category_key, category_key)
        matched_rules = [rule for rule in date_rules if category_key and category_key in rule.get("categories", [])]
        if len(matched_rules) > 1:
            return {
                "subsidy": None, "eligible": None,
                "calculation": "保存的规则中同日期同品类存在多个匹配，需核实规则来源，未自动选择。",
                "missing_fields": ["policy_rule"],
                "energy_level": energy_level, "purchase_date": purchase_date.isoformat(),
            }
        if matched_rules:
            rules = matched_rules[0]
        if category_key and not matched_rules:
            return {
                "subsidy": 0, "eligible": False,
                "calculation": f"{category} 不在该日期已核实的补贴品类中，未套用补贴比例。",
                "actual_rate": 0, "max_subsidy": 0,
                "energy_level": energy_level, "purchase_date": purchase_date.isoformat(),
                "policy_source": rules.get("source"), "category_group": rules.get("category_group"),
                "policy_status": "该品类不符合当前已配置规则；以官方产品目录和商户核验为准。",
            }
        if not category_key:
            return {
                "subsidy": None, "eligible": None,
                "calculation": "尚缺产品品类，无法判断适用规则。",
                "missing_fields": ["product_category"],
                "energy_level": energy_level, "purchase_date": purchase_date.isoformat(),
            }

        tiers = rules.get("tiers", {})
        tier_key = energy_level if isinstance(energy_level, str) and energy_level in tiers else None
        if tier_key is None and "不限" in tiers and energy_level in (
                "1级能效", "2级能效", "1级水效", "无能效", "不限"):
            # Use only the explicitly configured unrestricted fixture; never invent a fallback rate.
            tier_key = "不限"
        if tier_key is None:
            return {
                "subsidy": 0, "eligible": False,
                "calculation": f"{energy_level} 不符合该日期该品类已配置的能效/水效条件。",
                "actual_rate": 0, "max_subsidy": rules.get("max_per_item", 0),
                "energy_level": energy_level, "purchase_date": purchase_date.isoformat(),
                "policy_source": rules.get("source"), "category_group": rules.get("category_group"),
                "policy_status": "能效或水效条件不符合已配置规则，需核验产品目录。",
            }
        rate = tiers[tier_key]
        max_per_item = rules.get("max_per_item", 2000)
        min_purchase = rules.get("min_purchase", 0)

        if purchase_amount < min_purchase:
            return {
                "subsidy": 0,
                "calculation": f"购买金额¥{purchase_amount}未达到最低补贴标准¥{min_purchase}",
                "max_subsidy": 0,
                "actual_rate": 0,
                "energy_level": energy_level,
                "eligible": False,
                "purchase_date": purchase_date.isoformat(),
                "policy_source": rules.get("source"),
            }

        # 计算补贴金额
        calculated = purchase_amount * rate
        subsidy = min(calculated, max_per_item)

        calculation = f"""
计算过程（{energy_level}）：
1. 购买金额：¥{purchase_amount}
2. 补贴比例：{rate*100:.0f}%（{energy_level}）
3. 理论补贴：¥{purchase_amount} × {rate*100:.0f}% = ¥{calculated:.2f}
4. 单件上限：¥{max_per_item}
5. 实际补贴：¥{subsidy:.2f}（取理论值与上限的较小值）
"""

        return {
            "subsidy": subsidy,
            "calculation": calculation.strip(),
            "max_subsidy": max_per_item,
            "actual_rate": subsidy / purchase_amount if purchase_amount > 0 else 0,
            "energy_level": energy_level,
            "eligible": True,
            "purchase_date": purchase_date.isoformat(),
            "category": category_key,
            "category_group": rules.get("category_group"),
            "policy_source": rules.get("source"),
            "source_file": rules.get("source_file"),
            "source_url": rules.get("source_url"),
            "qualification_deadline": rules.get("qualification_deadline"),
            "invoice_deadline": rules.get("invoice_deadline"),
            "delivery_deadline": rules.get("delivery_deadline"),
            "qualification_url": rules.get("qualification_url"),
        }
    
    def calculate_digital_subsidy(self, 
                                 product_type: str, 
                                 purchase_amount: float) -> Dict:
        """计算数码产品补贴"""
        if product_type not in self.rules["数码"]:
            return {
                "subsidy": 0,
                "calculation": f"产品类型'{product_type}'不在补贴范围内",
                "eligible": False
            }
        
        rules = self.rules["数码"][product_type]
        
        if purchase_amount < rules["min_purchase"]:
            return {
                "subsidy": 0,
                "calculation": f"购买金额¥{purchase_amount}未达到{product_type}最低标准¥{rules['min_purchase']}",
                "eligible": False
            }
        
        calculated = purchase_amount * rules["rate"]
        subsidy = min(calculated, rules["max"])
        
        return {
            "subsidy": subsidy,
            "calculation": f"{product_type}补贴：¥{purchase_amount} × {rules['rate']*100}% = ¥{calculated:.2f}，上限¥{rules['max']}，实际¥{subsidy}",
            "eligible": True,
            "max_subsidy": rules["max"]
        }
    
    def calculate_total_subsidy(self, shopping_list: List[Dict]) -> Dict:
        """Sum resolved fixture calculations only; an unresolved appliance item makes total unknown."""
        known_subtotal = 0
        details = []
        unresolved = False
        for item in shopping_list:
            if item["type"] == "家电":
                fields = (("product_category", "category"), ("purchase_date", "purchase_date"),
                          ("energy_level", "energy_level"), ("purchase_amount", "amount"))
                missing = [name for name, key in fields
                           if item.get(key) is None or (isinstance(item.get(key), str) and not item.get(key).strip())]
                if missing:
                    result = {"subsidy": None, "calculation": "家电项需补充品类、采购日期、能效及金额。",
                              "missing_fields": missing}
                else:
                    result = self.calculate_appliance_subsidy(
                        item["amount"], category=item["category"],
                        energy_level=item["energy_level"], purchase_date=item["purchase_date"]
                    )
                    if "policy_source" in result and result["policy_source"] is None:
                        # No archived rule for this date: numeric zero is not a verified aggregate.
                        result = {**result, "subsidy": None, "missing_fields": ["policy_rule"]}
            elif item["type"] == "数码":
                result = self.calculate_digital_subsidy(item["category"], item["amount"])
            else:
                continue
            subsidy = result.get("subsidy")
            if subsidy is None:
                unresolved = True
            else:
                known_subtotal += subsidy
            details.append({
                "item": item, "subsidy": subsidy, "calculation": result.get("calculation"),
                "missing_fields": result.get("missing_fields", []),
            })
        return {
            "total_subsidy": None if unresolved else known_subtotal,
            "known_subsidy_subtotal": known_subtotal,
            "complete": not unresolved,
            "items_count": len(shopping_list),
            "details": details,
            "summary": "存在未明确的商品项目，暂不能给出总额。"
                       if unresolved else f"共{len(shopping_list)}件产品，按保存规则计算小计￥{known_subtotal:.2f}",
        }


class RecommendationEngine:
    """智能推荐引擎 - 推荐最优换新方案"""
    
    def __init__(self):
        self.calculator = SubsidyCalculator()
    
    def recommend_max_subsidy_plan(self, 
                                  budget: float,
                                  needs: List[str] = None,
                                  algorithm: str = "dp") -> Dict:
        """
        推荐补贴最大化方案
        
        Args:
            budget: 总预算
            needs: 需求列表，如 ["冰箱", "洗衣机", "手机"]
            algorithm: 算法类型 - "greedy"（贪心）或 "dp"（动态规划，默认）
        
        Returns:
            {
                "selected_products": [{"name": "冰箱", "price": 3000, "subsidy": 300}, ...],
                "total_price": 9500,
                "total_subsidy": 1050,
                "final_cost": 8450,
                "utilization_rate": 0.633,
                "algorithm_used": "dp",
                "is_optimal": True
            }
        """
        if algorithm == "dp":
            return self._recommend_dp(budget, needs)
        else:
            return self._recommend_greedy(budget, needs)
    
    def _recommend_dp(self, budget: float, needs: List[str] = None) -> Dict:
        """
        动态规划算法（全局最优）- 多目标优化版
        优化目标：
          1. 主目标：补贴总额最大
          2. 次要目标：品类多样性、实用性评分
        性能优化: 滚动数组 + 稀疏状态 + 剪枝
        """
        # 定义产品库(优化:减少产品数量)
        products = [
            {"name": "冰箱", "price": 2000, "type": "家电", "priority": 0.9, "brand": "海尔"},
            {"name": "冰箱", "price": 3500, "type": "家电", "priority": 0.95, "brand": "美的"},
            {"name": "冰箱", "price": 6000, "type": "家电", "priority": 1.0, "brand": "西门子"},
            {"name": "洗衣机", "price": 1500, "type": "家电", "priority": 0.85, "brand": "小天鹅"},
            {"name": "洗衣机", "price": 2500, "type": "家电", "priority": 0.9, "brand": "海尔"},
            {"name": "电视", "price": 3000, "type": "家电", "priority": 0.9, "brand": "小米"},
            {"name": "电视", "price": 5000, "type": "家电", "priority": 0.95, "brand": "索尼"},
            {"name": "空调", "price": 2500, "type": "家电", "priority": 0.88, "brand": "格力"},
            {"name": "空调", "price": 4000, "type": "家电", "priority": 0.92, "brand": "大金"},
            {"name": "手机", "price": 2000, "type": "数码", "category": "手机", "priority": 0.8, "brand": "小米"},
            {"name": "手机", "price": 4000, "type": "数码", "category": "手机", "priority": 0.95, "brand": "华为"},
            {"name": "平板", "price": 1500, "type": "数码", "category": "平板", "priority": 0.7, "brand": "华为"},
            {"name": "平板", "price": 2500, "type": "数码", "category": "平板", "priority": 0.85, "brand": "iPad"},
        ]
        
        # 根据需求过滤（支持大类名："家电"→全部家电，"数码"→全部数码）
        if needs:
            expanded = set(needs)
            if "家电" in needs:
                expanded |= {"冰箱", "洗衣机", "电视", "空调", "热水器"}
            if "数码" in needs:
                expanded |= {"手机", "平板"}
            products = [p for p in products if p["name"] in expanded]
        
        if not products:
            return {"selected_products": [], "total_price": 0, "total_subsidy": 0, 
                    "final_cost": 0, "utilization_rate": 0, "algorithm_used": "dp", 
                    "is_optimal": True, "message": "无可用产品"}
        
        # 计算每个产品的补贴和综合得分
        for product in products:
            if product["type"] == "家电":
                result = self.calculator.calculate_appliance_subsidy(product["price"])
            else:
                result = self.calculator.calculate_digital_subsidy(
                    product.get("category", "手机"), product["price"]
                )
            product["subsidy"] = result.get("subsidy", 0)
            
            # 多目标评分：补贴 + 实用性权重
            # score = 补贴金额 * 1.0 + 实用性优先级 * 100
            product["score"] = product["subsidy"] * 1.0 + product.get("priority", 0.5) * 100
        
        # 剪枝优化：排除性价比过低的产品（补贴率<5%且优先级<0.7）
        products = [
            p for p in products 
            if (p["subsidy"] / p["price"] >= 0.05) or p.get("priority", 0.5) >= 0.7
        ]
        
        if not products:
            return {"selected_products": [], "total_price": 0, "total_subsidy": 0, 
                    "final_cost": 0, "utilization_rate": 0, "algorithm_used": "dp", 
                    "is_optimal": True, "message": "无合适产品"}
        
        # 动态规划(分组背包)：政策规定"每人每类可补贴1件"，所以同一品类最多选1个SKU
        # 把产品按 name 分组，组内最多选1件 → 分组背包，避免"3台冰箱"这种重复
        groups: Dict[str, List[dict]] = {}
        for p in products:
            groups.setdefault(p["name"], []).append(p)

        W = int(budget)
        dp = [0] * (W + 1)
        parent = [[] for _ in range(W + 1)]  # 记录选中的产品索引

        for name, group in groups.items():
            # 分组背包：先复制上一轮状态，再对组内每个选项更新
            prev_dp = dp[:]
            prev_parent = [list(x) for x in parent]
            for g in group:
                idx = products.index(g)
                price = int(g["price"])
                score = int(g["score"])
                for w in range(W, price - 1, -1):
                    cand = prev_dp[w - price] + score
                    if cand > dp[w]:
                        dp[w] = cand
                        parent[w] = prev_parent[w - price] + [idx]

        # 提取选中的产品
        selected_indices = parent[W]
        selected = [products[i] for i in selected_indices]
        
        # 计算品类多样性得分（选中的不同品类数量）
        unique_categories = len(set(p["name"] for p in selected))
        diversity_score = unique_categories / max(len(set(p["name"] for p in products)), 1)
        
        total_price = sum(p["price"] for p in selected)
        total_subsidy = sum(p["subsidy"] for p in selected)
        final_cost = total_price - total_subsidy
        utilization_rate = total_price / budget if budget > 0 else 0
        
        return {
            "selected_products": selected,
            "total_price": total_price,
            "total_subsidy": total_subsidy,
            "final_cost": final_cost,
            "utilization_rate": utilization_rate,
            "budget": budget,
            "algorithm_used": "dp_multi_objective",
            "is_optimal": True,
            "max_possible_subsidy": sum(p["subsidy"] for p in selected),
            "diversity_score": diversity_score,  # 新增：多样性得分
            "avg_priority": sum(p.get("priority", 0.5) for p in selected) / max(len(selected), 1)  # 新增：平均优先级
        }
    
    def _recommend_greedy(self, budget: float, needs: List[str] = None) -> Dict:
        """
        贪心算法（原有逻辑，保留作为对比）
        """
        # 预定义常见产品及价格区间
        products = {
            "电视": [3000, 5000, 8000],
            "冰箱": [2000, 3500, 6000],
            "洗衣机": [1500, 2500, 4000],
            "空调": [2500, 4000, 6000],
            "手机": [2000, 4000, 6000],
            "平板": [1500, 2500, 4000]
        }
        
        # 如果用户指定需求，只考虑这些产品
        if needs:
            products = {k: v for k, v in products.items() if k in needs}
        
        best_plan = None
        max_subsidy = 0
        
        # 枚举组合（简化版，实际可用动态规划优化）
        for product, prices in products.items():
            for price in prices:
                if price <= budget:
                    # 判断产品类型
                    if product in ["电视", "冰箱", "洗衣机", "空调"]:
                        result = self.calculator.calculate_appliance_subsidy(price, product)
                    elif product == "手机":
                        result = self.calculator.calculate_digital_subsidy("手机", price)
                    elif product == "平板":
                        result = self.calculator.calculate_digital_subsidy("平板", price)
                    else:
                        continue
                    
                    if result["subsidy"] > max_subsidy:
                        max_subsidy = result["subsidy"]
                        best_plan = {
                            "product": product,
                            "price": price,
                            "subsidy": result["subsidy"],
                            "net_cost": price - result["subsidy"]
                        }
        
        return {
            "best_plan": best_plan,
            "max_subsidy": max_subsidy,
            "budget": budget,
            "recommendation": f"推荐购买{best_plan['product']}（¥{best_plan['price']}），可获补贴¥{best_plan['subsidy']}，实付¥{best_plan['net_cost']}",
            "algorithm_used": "greedy",
            "is_optimal": False
        }
    
    def recommend_multi_item_plan(self,
                                 budget: float,
                                 max_items: int = 3) -> Dict:
        """推荐多商品组合方案"""
        # 简化实现：贪心算法选择性价比最高的组合
        products = [
            {"name": "冰箱", "type": "家电", "price": 3000, "priority": 1},
            {"name": "洗衣机", "type": "家电", "price": 2500, "priority": 2},
            {"name": "电视", "type": "家电", "price": 4000, "priority": 3},
            {"name": "手机", "type": "数码", "category": "手机", "price": 4000, "priority": 1},
        ]
        
        # 按性价比排序
        selected = []
        remaining_budget = budget
        
        for product in sorted(products, key=lambda x: x["priority"]):
            if len(selected) >= max_items:
                break
            
            if product["price"] <= remaining_budget:
                if product["type"] == "家电":
                    result = self.calculator.calculate_appliance_subsidy(
                        product["price"], 
                        product["name"]
                    )
                else:
                    result = self.calculator.calculate_digital_subsidy(
                        product["category"],
                        product["price"]
                    )
                
                selected.append({
                    "product": product["name"],
                    "price": product["price"],
                    "subsidy": result["subsidy"]
                })
                remaining_budget -= product["price"]
        
        total_price = sum(item["price"] for item in selected)
        total_subsidy = sum(item["subsidy"] for item in selected)
        
        return {
            "plan": selected,
            "total_items": len(selected),
            "total_price": total_price,
            "total_subsidy": total_subsidy,
            "net_cost": total_price - total_subsidy,
            "remaining_budget": remaining_budget
        }


class PolicyValidator:
    """政策验证器 - 验证是否符合政策条件"""
    
    @staticmethod
    def validate_time_range(policy_start: str, 
                          policy_end: str) -> Tuple[bool, str]:
        """验证当前时间是否在政策有效期内"""
        try:
            start = datetime.strptime(policy_start, "%Y-%m-%d")
            end = datetime.strptime(policy_end, "%Y-%m-%d")
            now = datetime.now()
            
            if now < start:
                return False, f"政策尚未开始（开始时间：{policy_start}）"
            elif now > end:
                return False, f"政策已结束（结束时间：{policy_end}）"
            else:
                days_left = (end - now).days
                return True, f"政策有效中（剩余{days_left}天）"
        except:
            return True, "无法验证时间范围"
    
    @staticmethod
    def validate_eligibility(conditions: Dict, 
                           user_info: Dict) -> Tuple[bool, List[str]]:
        """验证用户是否符合申请条件"""
        unmet_conditions = []
        
        for key, required_value in conditions.items():
            user_value = user_info.get(key)
            if user_value != required_value:
                unmet_conditions.append(f"{key}: 需要{required_value}，当前{user_value}")
        
        is_eligible = len(unmet_conditions) == 0
        return is_eligible, unmet_conditions


if __name__ == "__main__":
    # 测试补贴计算
    print("="*60)
    print("工具链测试 - 补贴计算")
    print("="*60)
    
    calculator = SubsidyCalculator()
    
    # 测试1: 家电补贴
    print("\n【测试1】家电补贴计算")
    result = calculator.calculate_appliance_subsidy(3000, "冰箱")
    print(f"补贴金额: ¥{result['subsidy']}")
    print(result['calculation'])
    
    # 测试2: 数码补贴
    print("\n【测试2】手机补贴计算")
    result = calculator.calculate_digital_subsidy("手机", 5000)
    print(f"补贴金额: ¥{result['subsidy']}")
    print(result['calculation'])
    
    # 测试3: 总补贴计算
    print("\n【测试3】购物清单总补贴")
    shopping_list = [
        {"type": "家电", "category": "冰箱", "amount": 3000},
        {"type": "家电", "category": "洗衣机", "amount": 2500},
        {"type": "数码", "category": "手机", "amount": 5000}
    ]
    result = calculator.calculate_total_subsidy(shopping_list)
    print(f"总补贴: ¥{result['total_subsidy']}")
    print(result['summary'])
    
    # 测试4: 智能推荐（动态规划）
    print("\n【测试4】智能推荐（动态规划）")
    engine = RecommendationEngine()
    result = engine.recommend_max_subsidy_plan(5000, ["冰箱", "手机"], algorithm="dp")
    print(f"选中产品：{len(result['selected_products'])}件")
    for p in result['selected_products']:
        print(f"  - {p['name']}（¥{p['price']}）→ 补贴¥{p['subsidy']}")
    print(f"总补贴：¥{result['total_subsidy']}，实付：¥{result['final_cost']}")
    print(f"资金利用率：{result['utilization_rate']:.1%}")
    
    # 测试5：对比贪心 vs 动态规划
    print("\n【测试5】算法对比：贪心 vs 动态规划")
    budget = 15000
    print(f"预算：¥{budget}，无限制")
    
    # 贪心算法
    result_greedy = engine.recommend_max_subsidy_plan(budget, algorithm="greedy")
    print(f"贪心算法：")
    if 'best_plan' in result_greedy and result_greedy['best_plan']:
        bp = result_greedy['best_plan']
        print(f"  - 推荐：{bp['product']}（¥{bp['price']}）")
        print(f"  - 补贴：¥{bp['subsidy']}，实付：¥{bp['net_cost']}")
    
    # 动态规划
    result_dp = engine.recommend_max_subsidy_plan(budget, algorithm="dp")
    print(f"动态规划（全局最优）：")
    print(f"  - 选中：{len(result_dp['selected_products'])}件")
    for p in result_dp['selected_products']:
        print(f"    • {p['name']}（¥{p['price']}）→ 补贴¥{p['subsidy']}")
    print(f"  - 总价：¥{result_dp['total_price']}，总补贴：¥{result_dp['total_subsidy']}，实付：¥{result_dp['final_cost']}")
    print(f"  - 资金利用率：{result_dp['utilization_rate']:.1%}")
    
    greedy_subsidy = result_greedy.get('max_subsidy', 0) if result_greedy.get('best_plan') else 0
    dp_subsidy = result_dp['total_subsidy']
    print(f"对比结果：")
    print(f"  - 补贴差异：¥{dp_subsidy - greedy_subsidy} (动态规划提升 {((dp_subsidy - greedy_subsidy)/max(greedy_subsidy, 1)*100):.1f}%)")
    
    print("\n" + "="*60)
