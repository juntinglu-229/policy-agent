"""
性能增强插件测试脚本
"""
from plugin_manager import PluginManager
import time


def test_query_optimizer():
    """测试查询优化插件"""
    print("\n" + "="*60)
    print("测试: 查询优化插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("query_optimizer")
    
    test_cases = [
        "请问济南市家电以旧换新补贴标准是多少？",
        "我想咨询一下手机购新补贴如何申请",
        "家电补贴",
    ]
    
    for query in test_cases:
        print(f"\n原始查询: {query}")
        result = manager.execute_plugin("query_optimizer", {
            "query": query,
            "max_expansions": 3
        })
        print(f"优化查询: {result['optimized_query']}")
        print(f"关键词: {result['keywords']}")
        print(f"扩展查询: {result['expanded_queries']}")
        print(f"优化分数: {result['optimization_score']}")


def test_response_compressor():
    """测试响应压缩插件"""
    print("\n" + "="*60)
    print("测试: 响应压缩插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("response_compressor")
    
    test_answer = """根据相关政策规定，济南市家电以旧换新补贴标准如下：

您可以通过以下方式获得补贴：
第一，购买符合条件的家电产品
第二，提供旧家电回收凭证
第三，按照规定流程提交申请

需要满足以下条件：
1. 购买金额达到500元以上
2. 产品在指定目录内
3. 提供完整回收证明

注意：补贴金额为购买金额的10%，单台最高不超过1000元。详细信息如下，请仔细阅读相关文件。"""
    
    for level in ["low", "medium", "high"]:
        print(f"\n压缩等级: {level}")
        result = manager.execute_plugin("response_compressor", {
            "answer": test_answer,
            "compression_level": level,
            "preserve_format": True
        })
        print(f"原始长度: {result['original_length']} 字符")
        print(f"压缩长度: {result['compressed_length']} 字符")
        print(f"压缩率: {result['compression_ratio']*100:.1f}%")
        print(f"节省Token: {result['tokens_saved']}")
        print(f"压缩结果: {result['compressed_answer'][:100]}...")


def test_batch_processor():
    """测试批量处理插件"""
    print("\n" + "="*60)
    print("测试: 批量处理插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("batch_processor")
    
    # 模拟处理函数
    def mock_processor(query):
        time.sleep(0.1)  # 模拟处理时间
        return {"answer": f"处理结果: {query}", "success": True}
    
    queries = [
        "问题1",
        "问题2",
        "问题3",
        "问题1",  # 重复
        "问题4",
    ]
    
    print(f"\n批量处理 {len(queries)} 个查询")
    result = manager.execute_plugin("batch_processor", {
        "queries": queries,
        "processor_func": mock_processor,
        "deduplicate": True,
        "timeout": 30
    })
    
    print(f"总查询数: {result['total_queries']}")
    print(f"去重后: {result['unique_queries']}")
    print(f"处理时间: {result['processing_time']}秒")
    print(f"成功: {result['success_count']}, 失败: {result['failed_count']}")
    print(f"去重率: {result['deduplication_ratio']*100:.1f}%")


def test_result_ranker():
    """测试结果排序插件"""
    print("\n" + "="*60)
    print("测试: 结果排序插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("result_ranker")
    
    test_results = [
        {
            "content": "济南市2025年家电补贴政策",
            "source": "济南市商务局",
            "date": "2025-01-15",
            "score": 0.75
        },
        {
            "content": "国务院消费品以旧换新指导意见",
            "source": "国务院",
            "date": "2024-03-07",
            "score": 0.85
        },
        {
            "content": "山东省家电补贴实施细则",
            "source": "山东省政府",
            "date": "2024-12-01",
            "score": 0.80
        },
    ]
    
    for strategy in ["balanced", "relevance", "freshness"]:
        print(f"\n排序策略: {strategy}")
        result = manager.execute_plugin("result_ranker", {
            "results": test_results,
            "query": "济南市家电补贴",
            "ranking_strategy": strategy
        })
        
        print(f"排序后:")
        for i, (item, score) in enumerate(zip(result['ranked_results'], result['ranking_scores']), 1):
            print(f"  {i}. {item['source']} - 综合分数: {score}")


def test_all():
    """运行所有测试"""
    print("\n🚀 性能增强插件测试套件")
    print("="*60)
    
    test_query_optimizer()
    test_response_compressor()
    test_batch_processor()
    test_result_ranker()
    
    print("\n" + "="*60)
    print("✅ 所有性能插件测试完成!")
    print("="*60)


if __name__ == "__main__":
    test_all()
