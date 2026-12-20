"""
问答对生成插件 - 智能生成训练数据
基于政策文档自动生成高质量问答对，用于模型微调或测试
"""
from typing import Dict, Any, List
import re
import random


class Plugin:
    """问答对生成插件"""
    
    @property
    def name(self) -> str:
        return "qa_generator"
    
    @property
    def version(self) -> str:
        return "1.0.0"
    
    @property
    def description(self) -> str:
        return "自动生成问答对：基于政策文档生成训练/测试数据"
    
    def __init__(self):
        # 问题模板
        self.question_templates = {
            "amount": [
                "{product}的补贴标准是多少？",
                "{product}能补贴多少钱？",
                "购买{product}有什么补贴？"
            ],
            "condition": [
                "{product}补贴需要什么条件？",
                "申请{product}补贴有什么要求？",
                "{product}补贴的申请条件是什么？"
            ],
            "process": [
                "{product}补贴如何申请？",
                "{product}补贴申请流程是什么？",
                "怎么领取{product}补贴？"
            ],
            "time": [
                "{product}补贴活动什么时候结束？",
                "{product}补贴的有效期是多久？",
                "{product}补贴政策到什么时候？"
            ]
        }
        
        # 产品列表
        self.products = [
            "家电", "冰箱", "洗衣机", "空调", "电视",
            "手机", "平板", "汽车", "新能源汽车"
        ]
    
    def on_load(self):
        print(f"[{self.name}] 问答对生成引擎已启动")
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行问答对生成
        
        输入 context:
        {
            "policy_content": "政策文档内容",
            "policy_name": "政策名称",
            "qa_count": 10,  # 生成数量
            "qa_types": ["amount", "condition", "process"]  # 问题类型
        }
        
        输出:
        {
            "qa_pairs": [
                {"question": "...", "answer": "...", "type": "amount"},
                ...
            ],
            "generation_stats": {...}
        }
        """
        policy_content = context.get("policy_content", "")
        policy_name = context.get("policy_name", "未知政策")
        qa_count = context.get("qa_count", 10)
        qa_types = context.get("qa_types", ["amount", "condition", "process", "time"])
        
        if not policy_content:
            return {
                "qa_pairs": [],
                "generation_stats": {
                    "total": 0,
                    "by_type": {}
                }
            }
        
        # 提取关键信息
        extracted_info = self._extract_policy_info(policy_content)
        
        # 生成问答对
        qa_pairs = self._generate_qa_pairs(
            extracted_info,
            policy_name,
            qa_count,
            qa_types
        )
        
        # 统计信息
        stats = self._calculate_stats(qa_pairs)
        
        return {
            "qa_pairs": qa_pairs,
            "generation_stats": stats,
            "policy_name": policy_name
        }
    
    def _extract_policy_info(self, content: str) -> Dict:
        """从政策内容中提取关键信息"""
        info = {
            "amounts": [],
            "conditions": [],
            "processes": [],
            "time_ranges": [],
            "products": []
        }
        
        # 提取金额
        amounts = re.findall(r'(\d+(?:\.\d+)?%?|\d+元)', content)
        info["amounts"] = list(set(amounts))[:5]
        
        # 提取条件
        sentences = re.split(r'[。！？\n]', content)
        for sentence in sentences:
            if any(kw in sentence for kw in ['条件', '要求', '需', '必须']):
                info["conditions"].append(sentence.strip())
        
        # 提取流程
        for sentence in sentences:
            if any(kw in sentence for kw in ['流程', '步骤', '申请', '办理']):
                info["processes"].append(sentence.strip())
        
        # 提取时间
        dates = re.findall(r'\d{4}年\d{1,2}月\d{1,2}日|\d{4}-\d{1,2}-\d{1,2}', content)
        info["time_ranges"] = list(set(dates))[:3]
        
        # 识别产品
        for product in self.products:
            if product in content:
                info["products"].append(product)
        
        return info
    
    def _generate_qa_pairs(self, info: Dict, policy_name: str, 
                          count: int, types: List[str]) -> List[Dict]:
        """生成问答对"""
        qa_pairs = []
        
        # 确保每种类型至少生成一个
        for qa_type in types:
            if qa_type not in self.question_templates:
                continue
            
            # 选择产品
            products = info.get("products", ["家电"])
            product = random.choice(products) if products else "家电"
            
            # 选择问题模板
            template = random.choice(self.question_templates[qa_type])
            question = template.format(product=product)
            
            # 生成答案
            answer = self._generate_answer(qa_type, info, product, policy_name)
            
            qa_pairs.append({
                "question": question,
                "answer": answer,
                "type": qa_type,
                "product": product
            })
        
        # 填充到指定数量
        while len(qa_pairs) < count:
            qa_type = random.choice(types)
            if qa_type not in self.question_templates:
                continue
            
            products = info.get("products", ["家电"])
            product = random.choice(products) if products else "家电"
            
            template = random.choice(self.question_templates[qa_type])
            question = template.format(product=product)
            answer = self._generate_answer(qa_type, info, product, policy_name)
            
            qa_pairs.append({
                "question": question,
                "answer": answer,
                "type": qa_type,
                "product": product
            })
        
        return qa_pairs[:count]
    
    def _generate_answer(self, qa_type: str, info: Dict, 
                        product: str, policy_name: str) -> str:
        """生成答案"""
        if qa_type == "amount":
            amounts = info.get("amounts", [])
            if amounts:
                return f"根据{policy_name}，{product}的补贴标准为{amounts[0]}。"
            else:
                return f"根据{policy_name}，{product}享有相应补贴，具体金额请咨询当地部门。"
        
        elif qa_type == "condition":
            conditions = info.get("conditions", [])
            if conditions:
                return f"申请{product}补贴需满足以下条件：{conditions[0]}"
            else:
                return f"{product}补贴申请需满足政策规定的相关条件。"
        
        elif qa_type == "process":
            processes = info.get("processes", [])
            if processes:
                return f"{product}补贴申请流程：{processes[0]}"
            else:
                return f"{product}补贴可通过官方渠道申请，详细流程请参考政策文件。"
        
        elif qa_type == "time":
            time_ranges = info.get("time_ranges", [])
            if time_ranges:
                return f"{product}补贴政策有效期至{time_ranges[0]}。"
            else:
                return f"{product}补贴政策的具体有效期请查阅最新政策文件。"
        
        return f"关于{product}的相关信息，请参考{policy_name}。"
    
    def _calculate_stats(self, qa_pairs: List[Dict]) -> Dict:
        """计算统计信息"""
        stats = {
            "total": len(qa_pairs),
            "by_type": {},
            "by_product": {}
        }
        
        for qa in qa_pairs:
            qa_type = qa.get("type", "unknown")
            product = qa.get("product", "unknown")
            
            stats["by_type"][qa_type] = stats["by_type"].get(qa_type, 0) + 1
            stats["by_product"][product] = stats["by_product"].get(product, 0) + 1
        
        return stats
