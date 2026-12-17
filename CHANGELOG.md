# CHANGELOG

## 1.1.0 (2026-12-17)

### Fixed
- C1：必应国内版对多词查询只返回首词结果（实测复现），将其从 http 降为 pending；
  接入经语义验证的 360 搜索（so360）作为主力网页检索源。
- C3：`detail/http_get` 安全护栏——仅允许 http/https、拒绝内网/本机/环回地址、
  响应上限 5MB、Content-Type 白名单（PDF/图片明确提示改用浏览器）。
- I1：`verify_sources.py` 增加语义冒烟与 `--pending` 验证路径，定义 pending→http 晋升流程。
- I4：`match` 强制"满足/部分满足"必须附证据文本 + http(s) 来源链接，否则报错。
- 相关性闸门：结果为空或相关性 <0.3 时输出 warning 并退出码 5，强制改用浏览器。

### Added
- 中标记录数据模型 `bid_records`（标题/日期/采购单位/中标单位/品牌/型号/金额/单价/链接），
  报告第 2 章渲染为 7 列表格。
- 旧 tender-search API 查询语义兼容：`--match-mode`、`--keyword-group`（AND）、
  `--exclude`、`--region`、`--pages`、`--source all`（多源+去重）、`--resolve`（跳转解析）。
- `detail` 返回附件链接列表（pdf/doc/xls/zip）。
- INSTALL.md、LICENSE、CHANGELOG；打包脚本自动读取版本号并包含安装说明。

### Changed
- README 改为"使用者优先"，并如实标注数据源验证状态（24 源：2 http / 8 browser / 14 pending）。
- JSON 输入兼容 UTF-8 BOM；stdout 固定 UTF-8；报告表格转义 `|`；匹配矩阵标题层级修正。
- 版本号单一来源：`scripts/fetch.py` 的 `VERSION`。

## 1.0.0 (2026-12-16)

- 首个版本：免费公开源替代知了标讯付费 API；bing/suning 适配器、match、report、打包分发。
