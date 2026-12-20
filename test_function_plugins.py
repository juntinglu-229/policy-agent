"""
功能插件测试脚本
"""
from plugin_manager import PluginManager


def test_policy_comparator():
    """测试政策对比插件"""
    print("\n" + "="*60)
    print("测试: 政策对比插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("policy_comparator")
    
    # 模拟两个政策
    policy_a = {
        "name": "2024年家电补贴政策",
        "content": "补贴标准为购买金额的10%，单台最高1000元。活动时间为2024年1月1日至2024年12月31日。需满足以下条件：购买金额500元以上。",
        "date": "2024-01-01"
    }
    
    policy_b = {
        "name": "2025年家电补贴政策",
        "content": "补贴标准为购买金额的15%，单台最高1500元。活动时间为2025年1月1日至2025年12月31日。需满足以下条件：购买金额500元以上，必须提供旧机回收证明。",
        "date": "2025-01-01"
    }
    
    result = manager.execute_plugin("policy_comparator", {
        "policies": [policy_a, policy_b],
        "comparison_type": "summary"
    })
    
    print(f"\n相似度: {result['similarity_score']}")
    print(f"对比结论: {result['comparison_result']['conclusion']}")
    print(f"\n关键差异 ({len(result['key_differences'])}个):")
    for diff in result['key_differences']:
        print(f"  - {diff['type']}: {diff.get('before', diff.get('items', 'N/A'))}")
    print(f"\n建议:")
    for rec in result['recommendations']:
        print(f"  - {rec}")


def test_data_validator():
    """测试数据验证插件"""
    print("\n" + "="*60)
    print("测试: 数据验证插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("data_validator")
    
    # 测试用户输入验证
    test_data = {
        "amount": 5000,
        "phone": "13800138000",
        "date": "2025-12-31",
        "id_card": "110101199001011234"
    }
    
    result = manager.execute_plugin("data_validator", {
        "data": test_data,
        "validation_type": "user_input",
        "strict_mode": False
    })
    
    print(f"\n验证结果: {'通过' if result['is_valid'] else '失败'}")
    if result['errors']:
        print(f"错误 ({len(result['errors'])}个):")
        for error in result['errors']:
            print(f"  - {error}")
    if result['warnings']:
        print(f"警告 ({len(result['warnings'])}个):")
        for warning in result['warnings']:
            print(f"  - {warning}")
    print(f"验证后数据: {result['validated_data']}")
    
    # 测试计算结果验证
    print("\n--- 计算结果验证 ---")
    calc_data = {
        "subsidy": 500,
        "total_price": 5000,
        "utilization_rate": 0.85
    }
    
    result2 = manager.execute_plugin("data_validator", {
        "data": calc_data,
        "validation_type": "calculation_result"
    })
    
    print(f"验证结果: {'通过' if result2['is_valid'] else '失败'}")
    print(f"补贴比例: {result2['validated_data'].get('subsidy_ratio', 'N/A')}")


def test_qa_generator():
    """测试问答对生成插件"""
    print("\n" + "="*60)
    print("测试: 问答对生成插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("qa_generator")
    
    policy_content = """
    济南市2025年家电以旧换新补贴政策
    
    一、补贴标准
    家电类产品补贴标准为购买金额的10%，单台最高不超过1000元。
    
    二、申请条件
    1. 购买金额需达到500元以上
    2. 产品必须在补贴目录内
    3. 需提供旧家电回收证明
    
    三、申请流程
    第一步：在指定电商平台或门店购买符合条件的产品
    第二步：提交旧家电回收证明
    第三步：在线填写补贴申请表
    第四步：等待审核通过后发放补贴
    
    四、活动时间
    本政策有效期为2025年1月1日至2025年12月31日。
    """
    
    result = manager.execute_plugin("qa_generator", {
        "policy_content": policy_content,
        "policy_name": "济南市2025年家电以旧换新补贴政策",
        "qa_count": 8,
        "qa_types": ["amount", "condition", "process", "time"]
    })
    
    print(f"\n生成 {result['generation_stats']['total']} 个问答对:")
    print(f"类型分布: {result['generation_stats']['by_type']}")
    
    print("\n问答对示例:")
    for i, qa in enumerate(result['qa_pairs'][:3], 1):
        print(f"\n{i}. [{qa['type']}]")
        print(f"   问: {qa['question']}")
        print(f"   答: {qa['answer']}")


def test_keyword_extractor():
    """测试关键词提取插件"""
    print("\n" + "="*60)
    print("测试: 关键词提取插件")
    print("="*60)
    
    manager = PluginManager()
    manager.load_plugin("keyword_extractor")
    
    test_text = """
    根据济南市商务局发布的最新政策，2025年家电以旧换新补贴标准
    为购买金额的10%，单台最高不超过1000元。活动时间为2025年1月1日
    至2025年12月31日。申请条件包括：购买金额500元以上，产品在
    指定目录内，需提供旧家电回收证明。涉及产品包括冰箱、洗衣机、
    空调、电视等家用电器。
    """
    
    result = manager.execute_plugin("keyword_extractor", {
        "text": test_text,
        "extract_types": ["keywords", "amounts", "dates", "entities"],
        "top_k": 10
    })
    
    print(f"\n摘要: {result['summary']}")
    
    print(f"\n关键词 (Top {len(result['keywords'])}):")
    for kw in result['keywords'][:5]:
        print(f"  - {kw['word']} (频次: {kw['frequency']}, 重要性: {kw['importance']})")
    
    print(f"\n金额信息 ({len(result['amounts'])}个):")
    for amount in result['amounts'][:3]:
        print(f"  - {amount['value']} ({amount['type']})")
    
    print(f"\n日期信息 ({len(result['dates'])}个):")
    for date in result['dates'][:3]:
        print(f"  - {date['date']} ({date['type']})")
    
    print(f"\n实体识别:")
    print(f"  产品: {', '.join(result['entities']['products'])}")
    print(f"  地点: {', '.join(result['entities']['locations'])}")
    print(f"  组织: {', '.join(result['entities']['organizations'])}")


def test_all():
    """运行所有测试"""
    print("\n🚀 功能插件测试套件")
    print("="*60)
    
    test_policy_comparator()
    test_data_validator()
    test_qa_generator()
    test_keyword_extractor()
    
    print("\n" + "="*60)
    print("✅ 所有功能插件测试完成!")
    print("="*60)


if __name__ == "__main__":
    test_all()
