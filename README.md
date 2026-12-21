# 政务 AI Agent — 领域客服智能体（工程改造版）

> 基于 LangGraph 的多分支路由 + 混合检索 + 工具调用，面向政务知识库的高精度问答系统

[![Python](https://img.shields.io/badge/Python-3.11-blue)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-1.2.4-green)](https://langchain-ai.github.io/langgraph/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.136-red)](https://fastapi.tiangolo.com)

## 项目简介

本项目是**面向政务领域的 AI Agent 系统**，以"济南市消费品以旧换新政策"为知识库（26 份官方文件），实现：

- **多意图路由**：双层意图识别（规则优先 + LLM 兜底）→ LangGraph StateGraph 条件路由
- **混合检索**：语义向量 + BM25 双路召回 → CrossEncoder 重排 → 相似度阈值过滤
- **工具调用（Function Calling）**：补贴精确计算、0/1 背包动态规划最优推荐（DeepSeek function calling）
- **Memory**：多轮对话摘要记忆注入
- **降级兜底**：路由置信度低 → 通用问答；工具失败 → 规则计算；LLM 超时 → 模板答案

## 快速开始

### 1. 安装依赖

```bash
# 注意：依赖较多，建议使用虚拟环境，不要装到 C 盘
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
```

### 2. 配置密钥

```bash
cp .env.example .env
# 编辑 .env，填入 DeepSeek API key
# DEEPSEEK_API_KEY=sk-xxxxxxxx
```

获取 DeepSeek key：https://platform.deepseek.com

### 3. 构建知识库

```bash
python knowledge_base.py
```

### 4. 启动服务

```bash
python app.py
# 访问 http://localhost:8000/docs 查看 API 文档
```

### 5. 前端界面

```bash
cd intelli-policy
npm install
npm run dev
# 访问 http://localhost:5173
```

## 项目结构

```
├── agent.py              # 智能体核心编排（→ 阶段3改为 LangGraph）
├── intent_recognition.py # 双层意图识别
├── reranker.py           # 混合检索 + CrossEncoder 重排
├── knowledge_base.py     # FAISS 知识库管理（增量同步）
├── tools.py              # 补贴计算器 + 背包DP推荐引擎
├── prompt_builder.py     # Prompt 模板库
├── llm_client.py         # LLM 客户端（DeepSeek / 千帆）
├── app.py                # FastAPI 后端（28个端点）
├── intelli-policy/       # React 前端
├── eval/                 # 评测集与评测 harness（→ 阶段1建立）
├── rules/                # 外置补贴规则（→ 阶段4建立）
├── .env.example          # 环境变量模板
└── requirements.txt      # 依赖（已按实际版本重写）
```

## 核心指标（持续更新）

| 指标 | 基线 | 目标 | 当前 |
|---|---|---|---|
| 检索 recall@5 | 建立中 | ≥85% | - |
| 端到端准确率 | 建立中 | ≥80% | - |
| P95 响应时延 | ~39s | <5s | - |
| 每问 LLM 成本 | 建立中 | ≤¥0.01 | - |

## 改造路线（进行中）

- [x] **阶段0** 工程基线：密钥治理、依赖修复、git 仓库
- [ ] **阶段1** 评测体系：标注集 + LLM-as-judge + 分阶段计时
- [ ] **阶段2** 检索升级：TF-IDF → BGE 语义向量
- [ ] **阶段3** LangGraph 重写：StateGraph + Function Calling + Memory
- [ ] **阶段4** 置信度治理：规则外置 + 真实置信度计算
- [ ] **阶段5** 时延优化：P95 < 5s + 真流式
- [ ] **阶段6** Demo：录屏 + 评测面板

## 技术栈

- **编排**：LangGraph 1.2.4（阶段3实装）
- **LLM**：DeepSeek deepseek-chat（OpenAI 兼容接口）
- **检索**：FAISS + BM25（jieba）+ CrossEncoder（ms-marco-MiniLM-L-12-v2）
- **后端**：FastAPI 0.136 + uvicorn
- **前端**：React 18 + Vite + TailwindCSS

## License

MIT
