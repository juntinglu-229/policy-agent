# 验收证据索引

产品基线 [b4af9d34dc895e963c645eab355d22e8838f792b](https://github.com/juntinglu-229/policy-agent/tree/b4af9d34dc895e963c645eab355d22e8838f792b)，回退828f499。原报告记录为历史验收，非包装后替代测试。

- 维护全量 `python -B -m pytest tests -q`：基线355；前端 `node --test intelli-policy/tests/*.test.mjs`：102（Windows用 PowerShell展开文件）；Vite构建、ESLint。
- 真实同版本桌面/手机12项、5个下载，0外部；完整独立manifest SHA256 `6e0e0eb1c19f3c971fcb07fe06d43e2245d51a1374297e96b5ecb507a7c835b9`，发布后实机收据SHA256 `ccd7e28078dd537c41dace917355623afed5f2edd6cf13301cb846a4581b1d45`。私有完整证据不随ZIP，保留于原验收目录。
- ZIP不携带未核实再分发权的原始档案，不可要求缺档环境通过依赖2025原始PDF的全部测试；补原档并匹配SHA后才可复跑全部。
- 已冻结实际在线评测公开匿名收据 `eval/online/public-receipt-20270102.json`，执行 `python -B eval/online/verify_public_receipt.py` 本地核验。共16实际尝试，14结构通过（后12 v2语义和业务12/12），2早期失败，另2未发；同日分组而非三天。累计已知估算¥0.013832，保守含未知¥0.024072，实际账单未知。通用逐请求辅助仅mock。本轮交付不新增实际线上调用。
- 新包装实际清洁解压、命令、HTTP与下载的收据单独保存在本次交付目录，参见随包验收摘要。
