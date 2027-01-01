# 问政济南

面向济南消费品政策咨询的本地应用。React 页面将咨询、来源核查和保存方案放在一个流程中；FastAPI 提供可审计的历史政策答复、2025 年受限算例和原有 Agent 问答接口。**它不判断现行申请资格，也不连接商户、资金或审批系统。**

## 本地运行（Windows）

准备 Python 3.11、Node.js 20+。从仓库根目录执行：

```powershell
python -m pip install -r requirements.txt
Set-Location .\intelli-policy
npm.cmd ci
npm.cmd run build
Set-Location ..
.\start.ps1 -Port 8000
```

浏览器访问 `http://127.0.0.1:8000/`。首次启动会加载本地 BGE 模型并构建或读取 FAISS 索引，可能需要数分钟；启动脚本会报告服务 PID。关闭时运行 `Stop-Process -Id <PID>`。端口被占用时改用 `-Port 8010`。历史政策 `/api/answer` 不需要模型密钥。原有开放式 `/api/query`、`/api/stream_query` 仍依赖单独配置的模型服务；只有明确启用并配置时才使用，不能把它们的结果当政策资格结论。

开发时可直接在仓库根目录运行 `python -m uvicorn app:app --host 127.0.0.1 --port 8000`。前端默认请求同源 API；分开运行 Vite 时使用 `VITE_API_BASE_URL` 指定后端。

## 能做什么

- **历史证据问答**：`/api/answer` 从已核来源选取条款，返回问题意图、引用、结论范围和下一步；来源不够时给未知结论。前端可展开文书/官方链接和审计信息。
- **受限测算**：仅在 2025 家电归档、实际购买日期、品类、能效和优惠后成交价得到明确确认时，按已审阅规则计算历史算例。实际资格和当前金额始终未知。
- **年份与截止日期**：2026 年已核官方材料可用于查历史范围、流程和截止条件；**2026 年金额不自动测算，2027 年新购买资格未知**。来源登记表有固定 SHA，篡改或缺失时拒绝沿用结论。
- **会话与方案**：追问保留同一商品的已确认事实；新商品或年份不明时要求重新确认。方案只存当前浏览器，修改条件后重新核验。来源可在政策库查看。
- **首次咨询**：没有年份和已确认购买日期时，先说明 2027 年新申请仍未核实，再请用户填写真实购买日期。确认后按 2025/2026/2027 分流；切换年份清除旧商品的金额等事实，但保留旧答复供核对。结果卡的办理动作仅取有核验锚点的历史条款，其余条件列为待补或需官方确认。
- **历史政策库**：独立于当前资格咨询，按年份和品类检索已核验的2025年PDF及2026年官方网页摘要；未指定年份的库内搜索明确查询两个历史版本，不冒充2027现行政策。
- **审计回放**：`/api/evidence/replay` 将答复封套和本地审阅快照重新比对；摘要是内部一致性校验，并非政府签名或实时有效性证明。

2026 年本地登记表只保存简要核对摘要及可点击官方链接，不保存抓取的原始网页。相关公开来源：[实施细则](https://jnbusiness.jinan.gov.cn/col/col25064/art/2026/art_9be60bca1df04988b862675b4f191917.html)、[活动公告](https://jnbusiness.jinan.gov.cn/col8672/art/2026/art_8672_4785683.html)、[截止时间公告](https://jnbusiness.jinan.gov.cn/col/col8672/art/2026/art_05db50a31e954cf4b87a05d3ca6a2084.html)。2025 年两份 PDF 已在仓库中公开，运行时按固定哈希校验。官方原文及实际申请条件仍应以主管部门为准。

## 架构入口

| 路径 | 作用 |
|---|---|
| `app.py` | FastAPI、静态页面和 API 路由 |
| `product_answer_api.py`、`policy_answer_selection.py` | 问题分流、证据选择和结构化答复 |
| `policy_evidence.py`、`policy_provenance.py`、`policy_audit.py` | 2025 归档检索、受限测算与回放 |
| `policy_year_version.py`、`rules/policy_web_2026.json` | 2026/2027 年份边界和官方网页摘要登记 |
| `agent.py`、`agent_graph.py`、`nodes/`、`knowledge_base.py` | 原有 Agent 和 BGE/BM25 检索链 |
| `intelli-policy/src/App.jsx`、`EvidenceWorkspace.jsx`、`PlansModule.jsx` | 用户界面、证据工作台与方案 |

## 验证与复现

```powershell
python -m pytest tests -q
Set-Location .\intelli-policy
$testFiles = Get-ChildItem .\tests -Filter '*.test.mjs' -File | ForEach-Object FullName
node --test $testFiles
npm.cmd run lint
npm.cmd run build
```

上一版独立发布候选从批准提交 `1c62ed46` 建立 worktree，执行结果：**236 项 Python 通过，48 项 Node 通过，lint/build 退出码 0**；本机 Microsoft Edge 16 项流程通过，含 2025 历史算例、2026/2027 年份边界、来源链接、刷新与移动页面，页面错误和意外外部请求均为 0。首次 Python 测试因规则 JSON 字节与审阅哈希不同失败，恢复已审阅的同内容版本后通过；一项依赖私人 fixture 的内部 Node 测试未纳入公开仓库。完整原始日志、JUnit、截图留在本机独立验收目录，不放入仓库。

首次咨询闭环从 `db5846a` 继续：本轮独立实际复验 **241 项 Python、56 项 Node、24 项 Microsoft Edge 流程全部通过，lint/build 为 0**。新增年份待确认、实际日期追问、办理动作清单与历史库年份/品类筛选。审核先发现无年份门控使旧政策库加载只剩一条来源；修复为明确历史年份路由后，实际恢复18条来源（2025年12条、2026年6条），本地浏览器回归覆盖资料详情、跨年检索、2027无结果、修改事实及故障恢复；50次本地答复请求，无页面错误或意外外部请求。

这些是功能与回归证据，**没有对商业同类产品做盲测或统一数据集的质量排名**。当前可以对照的能力是：来源追溯、历史规则计算、版本边界、多轮事实隔离和错误回放；在线准确率、最新政策覆盖率、真实办理成功率均未验证。

## 已知限制

- 2026 来源是固定时间核对的官方网页摘要，不是实时监测；2027 年新规、资金余额、商户清单和个人资格没有接入。
- 2026 年单件 6000 元边界在来源措辞上存在需复核点，系统拒绝给个人资格或金额结论。
- 通用 Agent 路线与确定性政策答复属于不同验证范围，公开仓库未附私有评测集、个人材料、本机凭证或运行日志。
- 首次本机索引构建依赖本地模型和已有公开文档，耗时与硬件有关。
