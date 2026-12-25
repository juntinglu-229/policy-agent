"""
舆情分析插件 - 分析用户对产品的情感倾向
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from plugin_manager import PluginBase
from typing import Dict, Any


class Plugin(PluginBase):
    """舆情分析插件"""
    
    @property
    def name(self) -> str:
        return "sentiment_analyzer"
    
    @property
    def version(self) -> str:
        return "1.0.0"
    
    @property
    def description(self) -> str:
        return "分析用户对产品的情感倾向，提供正面、负面、中性评价比例"
    
    def on_load(self):
        print("舆情分析插件初始化...")
        # 这里可以加载情感分析模型或初始化API客户端
        self.api_endpoint = "https://api.example.com/sentiment"
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行情感分析
        
        Args:
            context: {
                "reviews": ["评论1", "评论2", ...],
                "product": "产品名称"
            }
        
        Returns:
            {
                "positive": 0.8,
                "negative": 0.1,
                "neutral": 0.1,
                "total_reviews": 100,
                "sample_reviews": ["正面评论示例", "负面评论示例"]
            }
        """
        reviews = context.get("reviews", [])
        product = context.get("product", "未知产品")
        
        # 没有评论数据时明确返回"无数据"，不编造统计结果
        if not reviews:
            return {
                "status": "no_data",
                "message": "未提供评论数据，无法分析情感倾向。请传入 reviews 列表。",
                "positive": None,
                "negative": None,
                "neutral": None,
                "total_reviews": 0,
                "product": product,
            }
        
        # 如果提供了评论，则进行简单的情感分析
        positive_count = 0
        negative_count = 0
        neutral_count = 0
        
        # 简单的关键词分析（实际应用中应使用NLP模型）
        positive_keywords = ["好", "棒", "优秀", "满意", "推荐", "赞", "喜欢", "不错"]
        negative_keywords = ["差", "坏", "垃圾", "失望", "问题", "糟糕", "不满", "缺陷"]
        
        for review in reviews:
            is_positive = any(keyword in review for keyword in positive_keywords)
            is_negative = any(keyword in review for keyword in negative_keywords)
            
            if is_positive and not is_negative:
                positive_count += 1
            elif is_negative and not is_positive:
                negative_count += 1
            else:
                neutral_count += 1
        
        total = len(reviews)
        positive_ratio = positive_count / total if total > 0 else 0.0
        negative_ratio = negative_count / total if total > 0 else 0.0
        neutral_ratio = neutral_count / total if total > 0 else 0.0
        
        # 选取示例评论
        sample_positive = next((r for r in reviews if any(kw in r for kw in positive_keywords)), "")
        sample_negative = next((r for r in reviews if any(kw in r for kw in negative_keywords)), "")
        sample_neutral = next((r for r in reviews if r not in [sample_positive, sample_negative]), "")
        
        return {
            "status": "success",
            "positive": round(positive_ratio, 2),
            "negative": round(negative_ratio, 2),
            "neutral": round(neutral_ratio, 2),
            "total_reviews": total,
            "sample_reviews": {
                "positive": sample_positive,
                "negative": sample_negative,
                "neutral": sample_neutral
            },
            "product": product
        }