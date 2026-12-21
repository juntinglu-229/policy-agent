# Policy Agent

基于 LangGraph 的多分支路由 AI Agent，以"济南市消费品以旧换新政策"为知识库（26 份官方文件）构建。

## 功能

- **多意图路由**：双层意图识别（规则优先 + LLM 兜底）→ LangGraph StateGraph 条件路由，5 类意图分支
- **混合检索**：语义向量 + BM25 双路召回 → CrossEncoder 重排 → 相似度阈值过滤
- **工具调用**：补贴精确计算、0/1 背包动态规划最优换新方案推荐（Function Calling）
- **多轮记忆**：对话摘要注入 prompt，支持上下文追问
- **降级兜底**：路由置信度低 → 通用问答；工具失败 → 规则计算；LLM 超时 → 模板答案
- **可观测**：分阶段计时、LLM-as-judge 评测、token 成本统计

## 技术栈

| 层 | 选型 |
|---|---|
| 编排 | LangGraph 1.2.4 |
| LLM | DeepSeek deepseek-chat（OpenAI 兼容） |
| Embedding | BGE-small-zh-v1.5（语义向量） |
| 向量库 | FAISS |
| 关键词检索 | BM25（jieba 分词） |
| 重排序 | CrossEncoder ms-marco-MiniLM-L-12-v2 |
| 后端 | FastAPI + uvicorn |
| 前端 | React 18 + Vite + TailwindCSS |

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 2. 配置密钥
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 3. 构建知识库
python knowledge_base.py

# 4. 启动后端
python app.py
# API 文档：http://localhost:8000/docs

# 5. 启动前端（可选）
cd intelli-policy && npm install && npm run dev
```

## 项目结构

```
├── agent.py              # 智能体编排（LangGraph StateGraph）
├── intent_recognition.py # 双层意图识别
├── reranker.py           # 混合检索 + 重排序
├── knowledge_base.py     # 知识库管理（FAISS + 增量同步）
├── tools.py              # 工具链（补贴计算 + 背包DP推荐）
├── prompt_builder.py     # Prompt 模板
├── llm_client.py         # LLM 客户端
├── app.py                # FastAPI 后端
├── intelli-policy/       # React 前端
├── eval/                 # 评测集与 harness
└── .env.example          # 环境变量模板
```

## 评测指标

| 指标 | 当前 | 目标 |
|---|---|---|
| 检索 recall@5 | 建立中 | ≥85% |
| 端到端准确率 | 建立中 | ≥80% |
| P95 响应时延 | ~39s | <5s |
| 每问 LLM 成本 | 建立中 | ≤¥0.01 |

## License

MIT
