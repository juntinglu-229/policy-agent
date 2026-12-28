"""
企业级政策咨询智能体 - 核心配置文件
支持双层意图识别、混合检索、工具链计算、多Agent协作
"""

import os

from dotenv import load_dotenv

# 从 .env 加载本地密钥（.env 不入库，见 .env.example）
load_dotenv()

# ========== AI模型配置 ==========
# 选项1: 使用百度千帆 (推荐，支持免费ERNIE-Speed-128K)
USE_QIANFAN = False
QIANFAN_AK = "your_api_key"  # 替换为你的千帆API Key
QIANFAN_SK = "your_secret_key"  # 替换为你的千帆Secret Key
QIANFAN_MODEL = "ERNIE-Speed-128K"  # 免费模型

# 选项2: 使用OpenAI兼容接口 (默认 DeepSeek，可用环境变量覆盖)
USE_OPENAI_COMPATIBLE = True
OPENAI_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")  # 密钥只从环境变量读取
OPENAI_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
OPENAI_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")

# ========== 向量模型配置 ==========
# 实际用法见 bge_embeddings.py：BAAI/bge-small-zh-v1.5（512 维，中文语义检索）
# 模型缓存目录由环境变量 HF_HOME / HF_ENDPOINT 控制，见 README
EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"

# ========== 知识库配置 ==========
DOCS_DIR = "./市级消费活动政策"  # 文档目录
TEXT_KB_DIR = "./knowledge_base/text_kb"  # 文本知识库
TABLE_KB_DIR = "./knowledge_base/table_kb"  # 表格知识库
METADATA_KB_DIR = "./knowledge_base/metadata_kb"  # 元数据知识库
CHROMA_DB_DIR = "./chroma_db"  # 向量数据库存储路径
CHUNK_SIZE = 500  # 文档切片大小
CHUNK_OVERLAP = 100  # 切片重叠

# ========== 检索配置(性能优化) ==========
TOP_K = 10  # 初次检索数量(从15降低到10)
RERANK_TOP_K = 5  # 融合后保留给 LLM 的文档数
SIMILARITY_THRESHOLD = 0.6  # 相似度阈值(从0.5提高到0.6)

# ========== 双层意图识别配置 ==========
# 意图识别-1: 基础相关性判定
# 意图置信度路由阈值（低于此值路由到 fallback）
CONFIDENCE_THRESHOLD = 0.4
# INTENT_L1_THRESHOLD 已废弃，统一用 CONFIDENCE_THRESHOLD

# 意图识别-2: 任务路由
INTENT_TYPES = {
    "POLICY_QA": "政策文本问答",  # 流程、条件、范围等
    "DATA_QUERY": "数据/型号查询",  # 补贴金额、型号条件等
    "COMPLEX": "复杂综合类",  # 跨政策对比、多条件计算
    "RECOMMENDATION": "智能推荐",  # 最优换新方案
    "CALCULATION": "补贴计算",  # 精确数值计算
}

# ========== 工具链配置 ==========
ENABLE_CALCULATOR = True  # 启用精确计算工具
ENABLE_RECOMMENDER = True  # 启用智能推荐

# ========== 输出格式化配置 ==========
OUTPUT_FORMAT = {
    "add_source": True,  # 添加政策出处
    "add_date": True,  # 添加日期信息
    "add_confidence": True,  # 添加置信度
    "structured_output": True,  # 结构化输出
}

# ========== 检索融合配置 ==========
# 当前主链路：BGE 向量 + BM25 关键词 → Weighted RRF（见 nodes/retrieve_node.py）
# 英文 CrossEncoder 重排对中文有负作用，已不接入主链路
RRF_W_VEC = 2.0
RRF_W_BM25 = 1.0

# ========== 拒绝机制配置 ==========
REJECTION_KEYWORDS = [
    "违法",
    "欺诈",
    "作弊",
    "漏洞",
    "黑产",
    "政治",
    "敏感",
    "色情",
    "暴力",
]

# ========== 系统提示词(优化版:精简同时保持效果) ==========
SYSTEM_PROMPT = """你是「问政济南」政务政策咨询智能体，专注“消费品以旧换新”政策。

能力：
1. 精准政策问答 - 基于官方文件
2. 补贴精确测算 - 工具链计算，绝不编造
3. 智能方案推荐 - 最优换新组合
4. 多轮对话 - 理解上下文

原则：
1. 准确性优先 - 所有答案必须有政策依据
2. 数值零幻觉 - 所有金额由工具计算
3. 结构化输出 - 使用分点、序号
4. 可解释性 - 说明推理过程

输出格式：
- 开头：简洁概括
- 主体：分点详细说明
- 结尾：补充提醒
- 附注：政策来源、生效时间
"""

# ========== 多Agent配置 ==========
AGENTS = {
    "task_decomposer": "任务分解Agent",
    "policy_retriever": "政策检索Agent",
    "data_retriever": "数据检索Agent",
    "calculator": "计算Agent",
    "conflict_detector": "冲突检测Agent",
    "aggregator": "结果汇总Agent",
}

# ========== 监控配置 ==========
ENABLE_MONITORING = True
LOG_DIR = "./logs"
ALERT_THRESHOLD = {
    "error_rate": 0.05,  # 错误率阈值
    "latency_ms": 5000,  # 响应延迟阈值
}
