# CHANGELOG

## 1.3.3 (2026-12-17) — 偏离表增强：不符合点 + 符合分排序 + 省略阈值 + 寻源建议

用户可见功能（4 点）：不满足参数也进表并说明「差在哪」；候选按符合点降序、
不因个别不符打死；偏离过多超阈值不再逐条总结；报告末尾给「怎么找这个产品」建议。

### Added
- **`gap` 字段（可选）**：`params[].gap` 记录「不符合点」（自由文本、不参与校验与计算），
  偏离表新增第 3 列「不符合点」（5 列 → 6 列）。旧 JSON 无此字段不报错、渲染 `-`。
- **符合分排序**：`STATUS_SCORE`（满足=2/部分满足=1/存疑=未检索到=0）+ `_score_candidate`；
  `match` 输出 `candidates[].score` 与 `compliance_ratio`，候选按
  `(score, 满足数, 部分满足数)` 降序稳定排序，参数行按状态权重降序（未检索到沉底）。
- **省略阈值**：报告第 5 章对 `compliance_ratio < omit_ratio` 的候选只输出一行占位，
  不再逐条展开偏离表（第 3 章对比行仍保留）。阈值优先级：`--omit-ratio` >
  `extra.matrix.omit_ratio` > `DEFAULT_OMIT_RATIO=0.35`；`match --json` 仍输出完整矩阵。
- **第 9 章「合理化寻源路径建议」**：报告末尾固定章节，`extra.sourcing_guide`
  （string/string[]）可覆盖；否则按最优候选、高频中标品牌、待核验参数自动生成。

### Changed
- `render_report` 签名新增 `omit_ratio=None`；第 3 章对比表新增「符合分」列（`得分/满分`）。
- SKILL.md / output-template.md 同步 8 章 → 9 章、6 列偏离表、gap/符合分/省略阈值说明。
- `examples/candidates-example.json` 为「部分满足」参数补 `gap` 示例。
- 版本升 1.3.3，`fetch.VERSION` / `SKILL.md metadata.version` / zip 名三处一致。

### 回归
- 旧 candidates.json（无 gap）→ match/report 均不报错；满足/部分满足证据+source 强校验
  与 login-wall public=false 等既有语义保持不变。

## 1.3.2 (2026-12-17) — 阶段 B：参数矛盾/冲突/取严检测（P1）+ `--source all` 语义修复（P0）+ 精简分发

阶段 A 补丁验收后的 P1 修复，不动取数链、不动触发词。

### Removed
- **移除测试套件与维护脚本**：删除 `tests/`（含 fixtures、round2 记录）与
  `scripts/verify_sources.py`（数据源语义冒烟），并清理 SKILL.md/README/sources.md
  中的引用。分发版本只保留运行时所需的 `SKILL.md`、`fetch.py`、`package.ps1`、
  `references/`、`examples/` 与说明文件。

### Fixed
- **`--source all` 只跑 L1**：原实现把 `all` 硬编码为 `["so360"]`，与 SKILL.md 宣称的
  "多源聚合"矛盾。现改为 `all` 展开为完整脚本源优先级链 `so360 → suning`（新增
  `SCRIPT_SOURCE_CHAIN` + `_resolve_sources()`），逐级走完、每级失败记 reason 再降级，
  不得只跑第一级就收工；L3 WebSearch/浏览器降级由 agent 依据 warning 执行。

### Added
- **新增 `references/param-conflict-rules.md`**：参数矛盾/冲突/取严规则权威文件，开头写明前置依赖
  （输入必须带 `source_status`+`relevance`，只对 `matched` 判断，`mismatch` 走「未核验」分支）。
  覆盖 5 类：① 同参数取严；② 数值范围交集空/互斥；③ 单位口径等价不误判；
  ④ 硬软冲突硬性优先降权；⑤ 预置互斥对（重量/电池/屏幕、功耗/性能档位、尺寸/端口密度）。
- **新增 `fetch.py conflict` 子命令**：`conflict --spec spec.json [--json] [--default-relevance]`。
  输出「冲突清单 + suggested_priority + pause_for_confirmation」。
- **新增检测函数**：`_parse_constraints`（数值+单位归一化，统一到 GB/kg/Wh/英寸/W/Gbps/口/U）、
  `_take_strict`（标量字段取严）、`detect_param_conflicts`（按字段分组→取严→预置互斥对）。
- 单位等价：`1Gbps` 与 `1000Mbps` 归一到 Gbps 后相等，不误判冲突；`mAh` 与 `Wh` 分离不强制换算。

### Changed
- SKILL.md 第 4 步新增硬约束：结构化参数后、生成偏离表前必须先 `conflict`；
  检测到矛盾输出「冲突清单+建议优先级+暂停确认」并停机确认，不得自行选定值继续。
- 单测 63 → **71**（新增 `TestParamConflicts` 8 条）。

### 回归（T08/T10/T11）
- T08（重量 1.5kg/电池 100Wh/屏幕 17 英寸）→ `mutual_exclusion`，暂停确认，无自行折中。
- T10（48×10GE/6×40GE/100G 上联/整机 ≤150W）→ 仅 `power/performance` 互斥，端口组向量不误取严。
- T11（内存 128GB/256GB + 私协议延时≤50ms mismatch）→ 内存取严 256GB，mismatch 参数排除在 unverified，未纳入判断。

## 1.3.1 (2026-12-17) — 轻量补丁：source_status 相关性维度 + 证书二分类

阶段 A 达标后的轻量补丁，不动参数判断规则、不动触发词。

### Added
- **`source_status` 相关性维度**：有结果但相关性过低（`relevance < 0.3` 且未 `--no-gate`）时，
  状态由 `ok` 降为 `degraded`，并在 `reason` 追加 `relevance_mismatch`。只改状态标注，不改 items / 参数判断。
- **证书失败二分类**：`cert` 拆为 `cert_env`（本地 CA 链/信任库缺失，环境问题）与
  `cert_source`（来源证书自签名/过期/主机名不匹配，可信度受损）。新增 `_cert_kind()` 启发式分类器。
- **SKILL.md 显式降级指令**：脚本返回 `unavailable` 且 reason 含 `blocked/cert_env/cert_source` 时，
  agent 必须执行 L3 降级（WebSearch/浏览器），最终报告重算 `degraded` 并保留原始失败原因，
  严禁把"未获取到数据"写成"无此产品"。

### Changed
- `fetch.py` 抽出 `build_source_status()` 纯函数（可单测），`cmd_search` 复用。
- 单测从 52 增至 63：新增 `TestCertKind`（6 条）与 `TestSourceStatus`（5 条）。

## 1.3.0 (2026-12-17)

规范审计后的修复（不含业务逻辑变更）：

### Fixed
- **frontmatter 越权字段**：`version` 不在五字段白名单内（name/description/license/allowed-tools/metadata），
  严格校验器可能整段丢弃 frontmatter 导致技能不加载、不触发。已移入 `metadata.version`；
  同时补 `license` 与 `allowed-tools: Bash, Read, Write, WebFetch, WebSearch`。
- **相对路径无执行目录**：正文全部命令为 `python scripts/fetch.py ...`，全文未说明 cwd，
  换工作目录执行必然 file not found。新增「执行前置」小节，命令块统一 `cd "${CODEBUDDY_SKILL_DIR}"`。
- **`references/output-template.md` 零引用**：第 5 步只写 `match → report`，未指向模板，
  手工撰写时结构会漂移。第 5 步与降级路径均补强制引用。
- **CHANGELOG 1.1.0 的源数量与 1.2.0 自相矛盾**（24/14 pending vs 23/13 pending），已注明口径变更。

### Changed
- **description 重写**：补"交付物形态"（8 章报告/候选对比表/偏离表/缺口清单）与
  "不适用场景"（纯查公告走 tender-search、批量 BOM 匹配走 mro-inquiry-match、纯排版），
  降低与同类技能的误命中。
- **浏览器配方外置**至 `references/browser-recipes.md`（易随站点改版失效的细节不再占正文）。
- **命令清单单一来源**：`references/sources.md` 不再重复罗列命令，只保留数据源相关两条。
- README/正文去除硬编码版本号，版本以 frontmatter `metadata.version` 为准。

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
- README 改为"使用者优先"，并如实标注数据源验证状态（当时口径 24 源：2 http / 8 browser / 14 pending；v1.2.0 实测复核后修正为 23 源：2 http / 8 browser / 13 pending，见 sources.md）。
- JSON 输入兼容 UTF-8 BOM；stdout 固定 UTF-8；报告表格转义 `|`；匹配矩阵标题层级修正。
- 版本号单一来源：`scripts/fetch.py` 的 `VERSION`。

## 1.0.0 (2026-12-16)

- 首个版本：免费公开源替代知了标讯付费 API；bing/suning 适配器、match、report、打包分发。
