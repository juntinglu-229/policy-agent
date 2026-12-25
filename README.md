# 问政济南 (Policy Agent)

基于 LangGraph 的多分支路由 AI Agent，以"济南市消费品以旧换新政策"为知识库（29 份官方文件）构建。

## 功能

- **多意图路由**：双层意图识别（规则优先 + LLM 兜底）→ LangGraph StateGraph 条件路由，5 类意图分支
- **混合检索**：BGE 语义向量 + BM25 双路召回 → 加权 RRF 融合（w_vec=2, w_bm25=1）+ Query Rewrite 查询改写
- **工具调用**：DeepSeek Function Calling 精确计算补贴（支持能效等级）、0/1 背包动态规划推荐，正则兜底保证数值零幻觉
- **Plan-and-Execute（真实 Send 并行）**：COMPLEX 意图由 Planner 拆 2–4 个子任务，通过 LangGraph `Send` API 扇出到多个并行 `execute_subtask` 分支（ThreadPoolExecutor 并发检索），再由 Synthesizer 汇总；`timings.subtasks_parallel_ms` 与 `subtasks_sum_ms` 可直接对比验证并行度
- **多轮记忆**：对话摘要注入 prompt，超阈值 LLM 压缩
- **降级兜底**：三层链路（置信度低 → 通用问答；工具失败 → 正则计算；生成空 → 检索原文）
- **可观测**：分阶段计时、node_path 链路追踪、token 成本统计、LLM-as-judge 评测
- **流式输出**：SSE 逐 token 透传

## 技术栈

| 层 | 选型 |
|---|---|
| 编排 | LangGraph 1.2.4（StateGraph，11 节点：intent/rewrite/retrieve/tool/plan/execute_subtask/synthesize/generate/format/fallback/memory）|
| LLM | DeepSeek deepseek-chat（OpenAI 兼容）|
| Embedding | BGE-small-zh-v1.5（512 维语义向量）|
| 向量库 | FAISS |
| 关键词检索 | BM25（jieba 分词）|
| 融合排序 | Weighted RRF（BGE 2 : BM25 1）|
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
├── nodes/                # 9 个文件 / 11 个图节点
│   ├── state.py          #   AgentState 类型
│   ├── intent_node.py    #   双层意图识别
│   ├── query_rewrite_node.py # 查询改写
│   ├── retrieve_node.py  #   混合检索
│   ├── tool_node.py      #   Function Calling + 兜底
│   ├── plan_execute_node.py # Plan-and-Execute（Send 并行扇出）
│   ├── generate_node.py  #   LLM 生成
│   ├── format_node.py    #   输出格式化
│   ├── fallback_node.py  #   降级兜底
│   └── memory_node.py    #   对话记忆
├── knowledge_base.py     # FAISS 知识库（增量同步）
├── reranker.py           # 旧版混合检索/CrossEncoder（已不接入主链路，保留供对比）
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
| 检索 recall@5 | 80.0%（45 条标注，BGE+BM25 RRF 融合）|
| 检索 recall@3 | 75.6% |
| 检索 recall@1 | 57.8% |
| MRR@5 | 0.662 |
| 端到端关键词命中率 | 97.8%（45 条评测集，2026-12-25 跑）|
| LLM-as-judge 均分 | 3.51 / 5.0（42 条）|
| 拒绝准确率 | 100% |
| 意图路由准确率（离线正则） | 42/42 = 100%（非拒绝题，`tests/test_routing_eval.py`）|
| P50 / P95 时延 | 7.2s / 9.7s（LLM 生成为主）|
| 检索耗时 | ~1s（从 65s 优化）|
| 每问 LLM 成本 | ¥0.0030 |

## License

MIT
