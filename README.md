# 问政济南

济南市消费品以旧换新政策咨询项目，包含 React 前端、FastAPI 服务、LangGraph 问答流程和 FAISS/BM25 混合检索。

## 快速体验（Windows）

### 首次准备

1. 安装 Python 3.11、Node.js 20 或更高版本。
2. 在项目目录运行 `python -m pip install -r requirements.txt`。
3. 复制 `.env.example` 为 `.env`，填写 `DEEPSEEK_API_KEY`。不要把 `.env` 分享或提交。
4. 在 `intelli-policy` 目录运行 `npm ci`。
5. 返回项目根目录运行 `powershell -ExecutionPolicy Bypass -File .\start.ps1`。

脚本会构建前端（缺少构建文件时）、启动本地服务并打开浏览器。访问地址为 `http://127.0.0.1:8000`。首次启动需要加载向量模型，可能需要等待。

若 8000 端口已被占用，可运行 `powershell -ExecutionPolicy Bypass -File .\start.ps1 -Port 8010`。

### 停止服务

启动脚本会输出进程 PID。运行 `Stop-Process -Id <PID>` 停止服务。

## 开发模式

后端：

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

前端热更新：

```powershell
Set-Location intelli-policy
npm run dev
```

开发前端默认请求 `http://localhost:8000`。如需更换后端地址，可在前端环境中设置 `VITE_API_BASE_URL`。

## 检查

```powershell
python -m pytest tests/ -q
Set-Location intelli-policy
npm.cmd run lint
npm.cmd run build
```

## 目录

- `app.py`：FastAPI 接口与前端静态文件服务
- `agent.py`、`agent_graph.py`、`nodes/`：智能体和 LangGraph 调用流程
- `knowledge_base.py`、`kb_lock.py`：知识库和进程内读写同步
- `plugins/`、`tools.py`：插件和政策计算工具
- `intelli-policy/`：React 前端
- `tests/`：自动化测试
- `eval/`：离线评测数据和脚本
- `start.ps1`：Windows 本地启动入口

知识库和模型缓存可重新生成，不随项目源码包提供。没有可用索引时，首次启动会尝试按项目配置加载或构建知识库。
