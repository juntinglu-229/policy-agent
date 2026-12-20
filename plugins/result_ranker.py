"""
结果排序插件 - 智能多维度排序
基于相关性、新鲜度、权威性等多维度优化搜索结果排序
"""
from typing import Dict, Any, List
from datetime import datetime
import re


class Plugin:
    """结果排序插件"""
    
    @property
    def name(self) -> str:
        return "result_ranker"
    
    @property
    def version(self) -> str:
        return "1.0.0"
    
    @property
    def description(self) -> str:
        return "多维度智能排序：相关性+新鲜度+权威性，提升结果质量"
    
    def __init__(self):
        # 权威源权重
        self.authority_weights = {
            "国务院": 1.0,
            "财政部": 0.9,
            "商务部": 0.9,
            "省政府": 0.8,
            "市政府": 0.7,
            "区政府": 0.6,
        }
    
    def on_load(self):
        print(f"[{self.name}] 智能排序引擎已启动")
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行智能排序
        
        输入 context:
        {
            "results": [
                {
                    "content": "文档内容",
                    "source": "来源",
                    "date": "2025-01-15",
                    "score": 0.85
                }
            ],
            "query": "用户查询",
            "ranking_strategy": "balanced|relevance|freshness"
        }
        
        输出:
        {
            "ranked_results": [...],
            "ranking_scores": [0.95, 0.89, ...],
            "ranking_method": "balanced"
        }
        """
        results = context.get("results", [])
        query = context.get("query", "")
        strategy = context.get("ranking_strategy", "balanced")
        
        if not results:
            return {
                "ranked_results": [],
                "ranking_scores": [],
                "ranking_method": strategy
            }
        
        # 计算多维度分数
        scored_results = []
        for result in results:
            relevance_score = self._calculate_relevance(result, query)
            freshness_score = self._calculate_freshness(result)
            authority_score = self._calculate_authority(result)
            
            # 根据策略加权
            if strategy == "relevance":
                final_score = relevance_score * 0.8 + freshness_score * 0.1 + authority_score * 0.1
            elif strategy == "freshness":
                final_score = relevance_score * 0.4 + freshness_score * 0.5 + authority_score * 0.1
            else:  # balanced
                final_score = relevance_score * 0.5 + freshness_score * 0.25 + authority_score * 0.25
            
            scored_results.append({
                "result": result,
                "final_score": final_score,
                "relevance": relevance_score,
                "freshness": freshness_score,
                "authority": authority_score
            })
        
        # 排序
        scored_results.sort(key=lambda x: x["final_score"], reverse=True)
        
        ranked_results = [item["result"] for item in scored_results]
        ranking_scores = [round(item["final_score"], 3) for item in scored_results]
        
        return {
            "ranked_results": ranked_results,
            "ranking_scores": ranking_scores,
            "ranking_method": strategy,
            "score_details": [
                {
                    "relevance": item["relevance"],
                    "freshness": item["freshness"],
                    "authority": item["authority"]
                }
                for item in scored_results
            ]
        }
    
    def _calculate_relevance(self, result: Dict, query: str) -> float:
        """计算相关性分数"""
        # 使用原始分数作为基础
        base_score = result.get("score", 0.5)
        
        # 关键词匹配加成
        content = result.get("content", "").lower()
        query_terms = set(query.lower())
        
        match_count = sum(1 for term in query_terms if term in content)
        match_bonus = min(match_count / max(len(query_terms), 1), 0.2)
        
        return min(base_score + match_bonus, 1.0)
    
    def _calculate_freshness(self, result: Dict) -> float:
        """计算新鲜度分数"""
        date_str = result.get("date", "")
        if not date_str:
            return 0.5  # 无日期给中等分
        
        try:
            # 解析日期
            doc_date = datetime.strptime(date_str, "%Y-%m-%d")
            now = datetime.now()
            
            # 计算天数差
            days_diff = (now - doc_date).days
            
            # 新鲜度衰减：30天内满分，之后逐渐衰减
            if days_diff <= 30:
                return 1.0
            elif days_diff <= 180:  # 半年内
                return 0.8
            elif days_diff <= 365:  # 一年内
                return 0.6
            else:
                return 0.3
        except:
            return 0.5
    
    def _calculate_authority(self, result: Dict) -> float:
        """计算权威性分数"""
        source = result.get("source", "")
        
        # 检查是否包含权威关键词
        for keyword, weight in self.authority_weights.items():
            if keyword in source:
                return weight
        
        # 默认权威性
        return 0.5
