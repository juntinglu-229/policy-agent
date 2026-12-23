# 问政济南 (Policy Agent)

基于 LangGraph 的多分支路由 AI Agent，以"济南市消费品以旧换新政策"为知识库（29 份官方文件）构建。

## 功能

- **多意图路由**：双层意图识别（规则优先 + LLM 兜底）→ LangGraph StateGraph 条件路由，5 类意图分支
- **混合检索**：BGE 语义向量 + BM25 双路召回 → CrossEncoder 重排 → Query Rewrite 查询改写
- **工具调用**：DeepSeek Function Calling 精确计算补贴（支持能效等级）、0/1 背包动态规划推荐，正则兜底保证数值零幻觉
- **多 Agent**：COMPLEX 意图走 Plan-and-Execute（Planner 拆解任务 → Executor 检索 → Synthesizer 对比汇总）
- **多轮记忆**：对话摘要注入 prompt，超阈值 LLM 压缩
- **降级兜底**：三层链路（置信度低 → 通用问答；工具失败 → 正则计算；生成空 → 检索原文）
- **可观测**：分阶段计时、node_path 链路追踪、token 成本统计、LLM-as-judge 评测
- **流式输出**：SSE 逐 token 透传

## 技术栈

| 层 | 选型 |
|---|---|
| 编排 | LangGraph 1.2.4（9 节点 StateGraph）|
| LLM | DeepSeek deepseek-chat（OpenAI 兼容）|
| Embedding | BGE-small-zh-v1.5（512 维语义向量）|
| 向量库 | FAISS |
| 关键词检索 | BM25（jieba 分词）|
| 重排序 | CrossEncoder ms-marco-MiniLM-L-12-v2 |
| 后端 | FastAPI + uvicorn |
| 前端 | React 19 + Vite + Chart.js |

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 2. 配置密钥
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 3. 构建知识库（BGE 模型需联网下载，走 hf-mirror）
HF_ENDPOINT=https://hf-mirror.com python knowledge_base.py

# 4. 启动后端（自动挂载前端）
python app.py
# 浏览器访问 http://localhost:8000
# API 文档：http://localhost:8000/docs

# 5. 前端开发模式（可选）
cd intelli-policy && npm install && npm run dev
```

## 项目结构

```
├── agent.py              # 对外接口（query / query_stream）
├── agent_graph.py        # LangGraph StateGraph 定义 + 条件路由
├── nodes/                # 9 个单职责节点
│   ├── state.py          #   AgentState 类型
│   ├── intent_node.py    #   双层意图识别
│   ├── query_rewrite_node.py # 查询改写
│   ├── retrieve_node.py  #   混合检索
│   ├── tool_node.py      #   Function Calling + 兜底
│   ├── plan_execute_node.py # 多 Agent Plan-and-Execute
│   ├── generate_node.py  #   LLM 生成
│   ├── format_node.py    #   输出格式化
│   ├── fallback_node.py  #   降级兜底
│   └── memory_node.py    #   对话记忆
├── knowledge_base.py     # FAISS 知识库（增量同步）
├── reranker.py           # 混合检索 + CrossEncoder
├── tools.py              # 补贴计算 + 背包DP推荐
├── bge_embeddings.py     # BGE 向量封装
├── prompt_builder.py     # Prompt 模板
├── llm_client.py         # LLM 客户端（含流式）
├── app.py                # FastAPI 后端（28 端点 + SSE）
├── rules/                # 外置补贴规则（政策更新不改代码）
├── eval/                 # 评测集 + harness
├── intelli-policy/       # React 前端
└── archive/              # 归档的死代码/旧文档
```

## 评测指标（实测）

| 指标 | 数值 |
|---|---|
| 检索 recall@5 | 89.2%（37 条标注，`eval/eval_retrieval_final.json`）|
| 检索 recall@1 | 59.5% |
| MRR@5 | 0.691 |
| 端到端关键词命中率 | 80.0%（40 条评测集，2026-12-21 跑）|
| 拒绝准确率 | 100% |
| 意图路由准确率（离线正则） | 37/37 = 100%（非拒绝题，`tests/test_routing_eval.py`）|
| 检索耗时 | ~1s（从 65s 优化）|
| 每问 LLM 成本 | ¥0.00185 |

## License

MIT
