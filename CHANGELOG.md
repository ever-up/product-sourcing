# CHANGELOG

## 1.2.0 (2026-12-17)

基于端到端实测（产品：多链路聚合设备；渠道：so360 + 真实浏览器）发现并修复：

### Fixed
- **验证码页被当正常结果并缓存**：so360 连续查询约 4 次后 302 到 qcaptcha，正文为"访问异常页面"。
  现识别为 `SourceBlocked`（`errors[].blocked=true`，退出码 5），验证码页不入缓存；
  `cache_load` 自愈：读到拦截页残留自动删除。
- **政采云深链 URL 404**（文档中的浏览器模板是错的）：改为"首页导航进采购公告"，并以实测可用的
  浙江政府采购网栏目页作为标准检索入口。
- **必应彻底禁用**：实测真实浏览器下同样返回首词降级结果，"浏览器兜底"不成立，移入禁用清单。
- **登录墙来源不能当证据**：知了标讯等需登录页面自动标记 `public=false`，报告不采用、
  自动列入缺口；`stats` 只统计可公开复现记录。

### Added
- `stats` 命令：Top 品牌/采购单位/中标单位 + 单价区间（解析"55000元/台""5.8万"等格式）。
- 检索结果类型标注（`type=bid|web`）与公告日期抽取（`items[].date`），`--from/--to` 日期过滤。
- `--no-cache`（search/detail）、`cache` 命令（状态检查/清理）。
- SKILL.md 增加"浏览器实测操作配方"（浙江政采的 JS 赋值+点击+按 /site/detail 提取结果）。

### Changed
- 数据源状态按实测更新：23 源 = 2 http（so360 限频 / 苏宁）+ 8 browser + 13 pending；
  so360 增加"≤3-4 条/轮、验证码冷却 ≥10 分钟"使用约束。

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
