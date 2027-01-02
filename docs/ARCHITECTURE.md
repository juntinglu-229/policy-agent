# 架构与调用链

```mermaid
flowchart LR
  U[React 同一咨询入口] --> API[FastAPI /api/answer]
  API --> S[路由与日期/事实门控]
  S --> R[固定历史原文/官方摘要与来源锁]
  S --> C[确定性计算器]
  R --> V[版本/来源/未知与办理动作]
  C --> V
  V --> U
  U --> TXT[仅白名单动作/标签/来源 TXT]
  U --> A[/api/evidence/replay]
  U --> L[/api/policy-library/query 本地只读]
  U -.可选配置与确认.-> M[在线辅助/预算守卫]
  M -.交付入口硬限制.-> MOCK[纯合成 mock]
```

- product_answer_api / policy_answer_selection：固定业务工具路由，与模型的用户目标解释分离；实际资格未核时返回未知。
- policy_evidence / policy_provenance / policy_audit：历史原档、规则哈希、计算和可复放证据。
- policy_year_version / policy_boundary_supplement：年度、暂停、截止、国家/地方边界。
- React：一次咨询、来源折叠、继续咨询、历史方案、TXT白名单本地下载。
- 交付入口只绑定127.0.0.1，强制mock；不初始化旧BGE/FAISS或读取密钥。原agent/graph代码留作历史研究，非本地入口。
