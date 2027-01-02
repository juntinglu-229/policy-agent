# 第三方材料与来源

本仓库未声明根项目许可证，不自动授予再发布授权。源文件版权仍归各权利人；本次私人交付不重新授权，不扩大公开历史中的第三方原档传播。

## 依赖（不随ZIP重新分发二进制/安装目录）
从实际锁文件生产依赖109项（107 MIT、2 ISC）；固定版本见 package-lock。React/React DOM [MIT](https://github.com/facebook/react/blob/main/LICENSE)，Chart.js [MIT](https://github.com/chartjs/Chart.js/blob/master/LICENSE.md)，Lucide [ISC](https://github.com/lucide-icons/lucide/blob/main/LICENSE)，Vite [MIT](https://github.com/vitejs/vite/blob/main/LICENSE)。已有react/vite模板SVG分别参考其官方仓库MIT许可证；它们不是产品标志。交付的新截图来自本项目合成咨询，没有个人用户资料，不使用外部图片/字体包。未附node_modules、dist或PyPI二进制；使用者安装时按原许可证。
Python安装元数据核实：FastAPI [MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE)、Uvicorn [BSD-3-Clause](https://github.com/encode/uvicorn/blob/master/LICENSE.md)、Pydantic [MIT](https://github.com/pydantic/pydantic/blob/main/LICENSE)、LangChain/LangGraph [MIT](https://github.com/langchain-ai/langchain/blob/master/LICENSE)、OpenAI SDK [Apache-2.0](https://github.com/openai/openai-python/blob/main/LICENSE)、FAISS [MIT](https://github.com/facebookresearch/faiss/blob/main/LICENSE)、PyMuPDF [AGPL-3.0或商业许可](https://pymupdf.readthedocs.io/en/latest/about.html#license)。完整其他依赖见 requirements.txt；未声明任何本项目商业再分发授权，特别是PyMuPDF须遵循其适用许可。部署前需自行审查完整传递依赖与项目授权。

## 政策历史原档
[国家人大著作权法](https://wb.flk.npc.gov.cn/flfg/PDF/3d00c03d87cf4863878081a3e1b54638.pdf#page=2) 第五条涉及国家机关行政性文件；实际本地两个PDF标题、机关与文号与官方原文一致，但未找到可核对同字节的官方PDF附件。为保守起见，本交付ZIP排除全部原始PDF/DOCX及旧archive材料；历史资料哈希、规则与测试源码不改，2027官方固定摘要可离线演示。需要历史估算时，人工合法取得与以下SHA完全一致的原件，放入保留的路径；不同字节不要自行放宽锁。
- [济商务字〔2025〕5号](https://jnbusiness.jinan.gov.cn/col111570/art/2025/art_111570_17600.html) `市级消费活动政策/关于印发《济南市2025年家电以旧换新补贴实施细则》的通知(1).pdf` SHA256 `a93bbd516ed9c890c34021d62dbbba14be37f888db5414e4f80e4b00e9f18935`
- [济商务字〔2025〕6号](https://jnbusiness.jinan.gov.cn/col111570/art/2025/art_111570_17603.html) `市级消费活动政策/关于印发《济南市2025年手机、平板、智能手表（手环）购新补贴实施细则》的通知(1).pdf` SHA256 `d206a43bc5c8e3b07afb956f6b8782a286508527178ca43556df5548e00ec1bc`
- 2026及国家2027公开来源记录保留 `rules/policy_web_2026.json` / `rules/policy_boundary_supplement.json` 官方链接，非实时同步。
