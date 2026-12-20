"""
批量处理插件 - 高效批量查询优化
支持批量请求的智能调度和结果聚合
"""
from typing import Dict, Any, List
import time
from concurrent.futures import ThreadPoolExecutor, as_completed


class Plugin:
    """批量处理插件"""
    
    @property
    def name(self) -> str:
        return "batch_processor"
    
    @property
    def version(self) -> str:
        return "1.0.0"
    
    @property
    def description(self) -> str:
        return "智能批量请求调度，支持并发控制、去重、结果聚合"
    
    def __init__(self):
        self.max_workers = 4
        self.batch_cache = {}  # 批次缓存
    
    def on_load(self):
        print(f"[{self.name}] 批量处理引擎已启动 (并发数: {self.max_workers})")
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行批量处理优化
        
        输入 context:
        {
            "queries": ["问题1", "问题2", "问题3"],
            "processor_func": callable,  # 处理函数
            "deduplicate": True,  # 是否去重
            "timeout": 30  # 超时时间(秒)
        }
        
        输出:
        {
            "results": [result1, result2, ...],
            "total_queries": 10,
            "unique_queries": 8,
            "processing_time": 5.2,
            "success_count": 8,
            "failed_count": 0
        }
        """
        queries = context.get("queries", [])
        processor_func = context.get("processor_func")
        deduplicate = context.get("deduplicate", True)
        timeout = context.get("timeout", 30)
        
        if not queries or not processor_func:
            return {
                "results": [],
                "total_queries": 0,
                "unique_queries": 0,
                "processing_time": 0.0,
                "success_count": 0,
                "failed_count": 0
            }
        
        start_time = time.time()
        total_queries = len(queries)
        
        # 去重
        if deduplicate:
            unique_queries = list(dict.fromkeys(queries))  # 保持顺序
        else:
            unique_queries = queries
        
        # 批量处理
        results = []
        success_count = 0
        failed_count = 0
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交所有任务
            future_to_query = {
                executor.submit(self._safe_process, processor_func, query, timeout): query
                for query in unique_queries
            }
            
            # 按提交顺序收集结果
            query_results = {}
            for future in as_completed(future_to_query):
                query = future_to_query[future]
                try:
                    result = future.result(timeout=timeout)
                    query_results[query] = result
                    if result.get("success", True):
                        success_count += 1
                    else:
                        failed_count += 1
                except Exception as e:
                    query_results[query] = {"error": str(e), "success": False}
                    failed_count += 1
            
            # 按原始顺序恢复结果
            for query in queries:
                results.append(query_results.get(query, {"error": "未处理", "success": False}))
        
        processing_time = time.time() - start_time
        
        return {
            "results": results,
            "total_queries": total_queries,
            "unique_queries": len(unique_queries),
            "processing_time": round(processing_time, 2),
            "success_count": success_count,
            "failed_count": failed_count,
            "deduplication_ratio": round((total_queries - len(unique_queries)) / total_queries, 2) if total_queries > 0 else 0.0
        }
    
    def _safe_process(self, func, query: str, timeout: int):
        """安全执行处理函数"""
        try:
            result = func(query)
            return {"success": True, "data": result}
        except Exception as e:
            return {"success": False, "error": str(e)}
