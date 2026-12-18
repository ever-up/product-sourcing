# product-sourcing v1.3.2 技术评审 + 验证方案

> 评审对象：`D:/project/product-sourcing/`（SKILL.md、scripts/fetch.py 1347 行、scripts/package.ps1、references/*、examples/*、dist/product-sourcing-1.3.2.zip）
> 评审方式：逐文件静态比对（未执行 fetch.py，执行由工程师负责）
> 评审人：Architect（高见远/Gao）

---

## 结论先行（总体判断）

1. **可上线，但需先修 2 个 P0 / 若干 P1**。技能功能完整、文档与代码主体一致、打包文件齐全、版本单一来源成立、SSL 校验未被绕过，整体质量**中上**。
2. **最需要关注的三件事**：
   - **安全护栏 TOCTOU**：`detail` 的 SSRF 防内网访问存在「跳转后访问已发生、校验才补验」的绕过窗口，必须改用自定义 RedirectHandler 逐跳校验（P0）。
   - **退出码 3「源未验证」是幽灵码**：代码定义了 `EXIT_UNVERIFIED=3` 却从未返回，请求 pending/禁用源时实际返回 5，与文档不一致（P1）。
   - **参数冲突检测的「取严」存在区间误判**：同一字段出现 `≥128GB` 与 `≤256GB`（合法取值范围）会被误判为 `duplicate_take_strict` 并建议「取更严 256GB」，逻辑错误（P1）。
3. **打包分发跨平台有坑**：`package.ps1` 用 Windows `Compress-Archive` 产出 zip，zip 内路径用反斜杠 `product-sourcing\SKILL.md`，在 macOS/Linux 解压会变成「带反斜杠的文件名」而非目录层级（P1）。
4. 功能验证清单、playwright 浏览器实测用例、上线 checklist 均已备好，工程师可直接按表执行。

---

# 第一部分：技术评审

## 1. 文档-代码一致性审计

### 1.1 命令/参数一致性（SKILL.md 声明 vs fetch.py 实现）

| 声明项 | 实际情况 | 影响 | 严重度 |
|---|---|---|---|
| 子命令 7 个：search/detail/stats/match/report/cache/conflict | 全部实现（`cmd_search/cmd_detail/cmd_stats/cmd_match/cmd_report/cmd_cache/cmd_conflict`） | 无 | 一致 |
| search `--source so360/suning/all`、`--query/--count/--pages/--from/--to/--resolve` | 全部实现，`_resolve_sources("all")`→`("so360","suning")` | 无 | 一致 |
| `--source so360,suning`（逗号多选） | `_resolve_sources` 逗号拆分 | 无 | 一致 |
| `--keyword-group`、`--match-mode`、`--exclude`、`--region`（旧 API 兼容） | 全部实现，`--match-mode` 校验白名单 `MATCH_MODES` | 无 | 一致 |
| `--no-cache`（search/detail） | search/detail 均实现 | 无 | 一致 |
| `detail --url`（仅 http/https 公网） | `check_url_allowed` 校验 scheme + 内网拦截 | 无 | 一致 |
| `conflict --spec [--json] [--default-relevance]` | 实现，`--default-relevance` 默认 `unverified` | 无 | 一致 |
| `--version` 输出与 metadata.version 一致 | `argparse action="version"` 输出裸 `1.3.2`，与 `VERSION` 一致 | 无 | 一致 |
| JSON 输入兼容 BOM | `_load_json` 用 `utf-8-sig` | 无 | 一致 |

### 1.2 退出码一致性（文档声明 vs 实际返回）

| 声明项（SKILL.md 第 71 行） | 实际情况 | 影响 | 严重度 |
|---|---|---|---|
| `0` 成功 | `EXIT_OK=0`，search 命中/其余命令成功返回 0 | 无 | 一致 |
| `2` 网络失败 | `EXIT_NETWORK=2`，`RuntimeError`/`SourceCertError` 返回 2 | 无 | 一致 |
| `3` 源未验证 | **`EXIT_UNVERIFIED=3` 全代码 0 处返回**。请求 pending/禁用源时被包装为 `reason=unsupported`，最终走「无结果」分支返回 **5** | agent 若按文档「退出码 3 判断未验证源」将永远不触发 | **P1** |
| `4` 输入错误/安全拦截 | `ValueError`→4（含 `check_url_allowed` 拒绝内网、match 非法状态等） | 无 | 一致 |
| `5` 验证码或不匹配 | search 触发 blocked 或相关性<0.3/空 → 5 | 无 | 一致 |
| 验证码→退出码 5（第 69 行） | search 内部捕获 `SourceBlocked`→5；**但 `detail` 命中验证码时 `SourceBlocked`(ValueError 子类) 冒泡到 main 被 `except ValueError` 捕获，返回 4 而非 5** | detail 被风控时退出码文档不准确 | **P2** |

### 1.3 source_status 状态机 / reason 取值一致性

| 声明项 | 实际情况 | 影响 | 严重度 |
|---|---|---|---|
| 三态 `ok/degraded/unavailable` | `build_source_status` 三态返回 | 无 | 一致 |
| `used` 只记「成功返回数据的源」 | `success_sources = [s for s in sources if s not in failed_sources]`——某源**未报错但解析出 0 条**（如 suning 空页面）仍会进 `used` | 轻微语义偏差 | P2 |
| reason 枚举 blocked/cert_env/cert_source/network/unsupported/login_wall/relevance_mismatch | blocked/cert_env/cert_source/network/unsupported/relevance_mismatch 均已产出；`login_wall` 仅在 `match` 里以 `public=false` 体现、**未写进 source_status.reason** | `login_wall` 作为 reason 枚举在脚本层无产出 | P2 |
| reason 格式 `源:类别` | `so360:blocked`、`src:cert_env`、`src:network`、`src:unsupported`；`detail` 证书异常由 main 硬编码 `detail:cert_env|cert_source` | 无 | 一致 |
| 单源 so360 风控→`status=unavailable、reason=["so360:blocked"]`（第 69 行） | 单源且无 items 时成立 | 无 | 一致 |
| 多源 `--source all` 下 so360 风控但 suning 有结果 | `blocked=True` 且 items 非空 → `status=degraded`，但 warning 文案**硬编码成「source_status=unavailable，reason=blocked」**，与实际 `degraded` 不符；且此时仍返回退出码 5（有结果却退出 5） | 文案误 + 多源有结果仍判失败 | **P2** |
| `relevance_mismatch` 只改状态不改 items | `build_source_status` 追加 reason，items 不动 | 无 | 一致 |
| 证书二分类 cert_env/cert_source | `_cert_kind()` 按异常文本启发式分类，命中「self-signed/expired/hostname mismatch」→cert_source，本地 CA 链→cert_env，默认 cert_env | 无 | 一致 |
| **严禁 verify=False / 绕过证书** | `http_get` 无 verify 参数注入，未绕过 | 无 | 一致 |

### 1.4 输出字段一致性

| 声明项 | 实际情况 | 影响 | 严重度 |
|---|---|---|---|
| search 输出 `{"items","errors","relevance","warning"?,"source_status"}` | 另有常驻 `note` 字段（无害） | 无 | P2（文档未提 note） |
| `items[].type=bid|web`（第 68 行） | so360/biying → `web`（命中公告词→`bid`）；**suning 解析器产出 `type="product"`**，第三值未在文档声明 | 文档不完整 | **P2** |
| `items[].date` 从标题/摘要抽取公告日期 | so360 经 `classify_item` 抽取（无则 `""`）；**suning 结果无 `date` 字段**（未走 classify） | 文档对 suning 不适用 | **P2** |

---

## 2. frontmatter 合规性

| 字段 | 内容 | 判定 |
|---|---|---|
| name | `product-sourcing` | ✅ 与目录名、zip 顶层目录一致 |
| description | 含作用/适用/不适用/产出/触发词 | ✅ 规范，信息完整 |
| license | `MIT` | ✅ 仓库含 LICENSE（483B） |
| allowed-tools | `Bash, Read, Write, WebFetch, WebSearch` | ✅ 五字段白名单内；覆盖脚本执行/读取/写报告/抓取 |
| metadata | `{version:1.3.2, author, homepage}` | ✅ 无越权顶层 `version`（1.3.0 已修正） |

**版本单一来源核对**：

| 位置 | 值 | 是否一致 |
|---|---|---|
| SKILL.md `metadata.version` | 1.3.2 | ✅ |
| scripts/fetch.py `VERSION` | "1.3.2" | ✅ |
| package.ps1 读取 `^VERSION = "..."` | 动态读 fetch.py | ✅ |
| dist zip 文件名 | product-sourcing-1.3.2.zip | ✅ |
| README/INSTALL/CHANGELOG | 引用 version 而非硬编码 | ✅ |

**遗留风险（P2）**：`metadata.version` 与 `fetch.py VERSION` 是**两处手动同步**，`package.ps1` 只读 fetch.py 不校验 SKILL.md，存在「改了 fetch.py 忘改 SKILL.md」的漂移风险，建议在 package.ps1 增加一致性断言。

**跨 AI 助手兼容（P2，需实测）**：`allowed-tools` 的 `WebFetch/WebSearch` 工具名大小写与不同助手的真实工具名可能不完全一致（WorkBuddy 用 `WebFetch/WebSearch`，但部分助手用 `web_fetch/web_search`），上线前需在目标助手环境实测是否能触发脚本工具调用。

---

## 3. 打包/分发完整性

### 3.1 package.ps1 逻辑审阅

| 检查点 | 结论 |
|---|---|
| 版本读取正则 `^VERSION = "([0-9][0-9.]*)"` | ✅ 与 fetch.py 第 23 行格式匹配 |
| 顶层目录 `product-sourcing/` | ✅ 用 stage 内 `product-sourcing` 子目录保证 |
| 文件清单（5 文档 + scripts/references/examples 3 目录） | ✅ 齐全 |
| `__pycache__` 清理 | ✅ 自带清理 |
| 幂等（删除旧 stage/zip） | ✅ `Remove-Item` 后再打包 |

### 3.2 zip 内容核对（已 `unzip -l` 实测）

14 个条目，**齐全**：SKILL.md、README.md、INSTALL.md、LICENSE、CHANGELOG.md、examples×(spec/candidates)、references×(browser-recipes/output-template/param-conflict-rules/source-priority/sources)、scripts×(fetch.py/package.ps1)。无 `tests/`、无 `verify_sources.py`（与 CHANGELOG 1.3.2「Removed」一致）。

### 3.3 关键风险

| 风险 | 细节 | 严重度 |
|---|---|---|
| **zip 内路径用反斜杠** | `Compress-Archive` 在 Windows 下产出 `product-sourcing\CHANGELOG.md`（实测确认）。macOS/Linux `unzip` 会把 `\` 当普通字符，解出「文件名为 `product-sourcing\SKILL.md` 的平铺文件」而不是目录树，安装后目录结构与 `name` 不符 | **P1（分发跨平台）** |
| INSTALL.md 未提 WorkBuddy 安装路径 | SKILL.md 第 29 行列了 `~/.workbuddy/skills/`，但 INSTALL.md 只覆盖 Qoder/Claude Code，缺当前实际宿主 WorkBuddy | P2 |

---

## 4. 代码质量与健壮性风险

### 4.1 安全护栏（重点审查）

| 项 | 实现 | 判定 |
|---|---|---|
| 仅 http/https | `ALLOWED_SCHEMES` | ✅ |
| 拒绝内网/本机/环回/链路本地/保留地址 | `_is_private_host`（`ipaddress` 判断）+ `check_url_allowed`（含 localhost） | ✅ |
| 响应上限 5MB | `MAX_BYTES`，超限拒绝 | ✅ |
| Content-Type 白名单 | `ALLOWED_CTYPES`，PDF/图片提示浏览器 | ✅ |
| 证书校验不绕过 | 全程无 `verify=False` | ✅ |
| **SSRF 跳转 TOCTOU（缺陷）** | `http_get` 首次 `check_url_allowed(url)` 通过后，`urllib.request.urlopen` 用**默认 opener 自动跟随重定向（最多 10 跳）**，随后才 `check_url_allowed(resp.geturl())` 校验最终地址。**重定向到内网地址的请求在校验发生之前就已发出**，校验只拦住了「返回/缓存」，拦不住「已访问」 | **P0（安全，建议上线前改自定义 RedirectHandler 逐跳校验）** |

### 4.2 缓存自愈 / 风控处理

| 项 | 实现 | 判定 |
|---|---|---|
| 验证码/拦截页不入缓存 | `detect_blocked` 命中 `qcaptcha`/「访问异常」→ `SourceBlocked`，不 `cache_store` | ✅ |
| 缓存读到拦截页残留自愈删除 | `cache_load` 命中即 `unlink` | ✅ |
| `cache` 命令报告拦截页残留 | `cmd_cache` 统计 `blocked_like` | ✅ |
| 同域限速 ≥1s | `throttle`（`MIN_INTERVAL=1.0`） | ✅ |
| so360 冷却/限频提示 | 文档层标注 ≤3-4 条/轮 | ✅ |

### 4.3 明显 Bug / 边界问题

| # | 位置 | 问题 | 严重度 |
|---|---|---|---|
| B1 | `_take_strict` / `detect_param_conflicts`（第 1095-1148 行） | 同字段 `≥128GB` 与 `≤256GB`（合法取值区间）被当作「重复不同值」取更严为 256GB，产生 `duplicate_take_strict` 假阳性，建议「取更严 256GB」逻辑错误——取严只应对**同方向 op** 的多值，跨方向（ge+le）应识别为区间而非冲突 | **P1（核心 feature 误判）** |
| B2 | `cmd_detail`（第 675 行） | 不捕获 `SourceBlocked`，被风控时冒泡到 main 的 `ValueError` 分支返回退出码 4（应为 5），且错误文案非标准 JSON | P2 |
| B3 | `cmd_match/cmd_stats/cmd_report/cmd_conflict` 的 `_load_json`（第 833 行） | 输入文件不存在时抛 `FileNotFoundError`（非 ValueError/RuntimeError），**未被 main 捕获 → 裸 traceback、退出码 1**，无友好提示 | P2 |
| B4 | `http_get` 的 `except ValueError: raise`（第 283 行） | 把「超 5MB / 非网页 Content-Type」等网络侧 `ValueError` 立即重抛；在 `cmd_search` 里被 `except ValueError` **误标为 `src:unsupported`**（实为源返回异常，应标 network） | P2（错误归类） |
| B5 | `build_source_status` | `used` 纳入「未报错但 0 结果」的源，与「used 只记成功返回数据」的注释/文档不符 | P2 |
| B6 | `render_conflicts_md`（第 1219 行）标题用到 `conf.get('product','')`，但 `detect_param_conflicts` 返回值**不含 `product` 字段** | MD 标题恒显 `— ` 空产品名 | P2 |
| B7 | 示例 `examples/spec-example.json` 的 params **无 `relevance` 字段** | 直接跑 `conflict --spec examples/spec-example.json` 会把所有参数按 `unverified` 处理、不产生任何冲突输出，示例未起到演示作用；与 SKILL.md「参数需带 relevance 标注」脱节 | P2 |
| B8 | 示例 `examples/candidates-example.json` 的 bid_record url 是 `zhiliaobiaoxun.com`（登录墙） | 经 match 会被标 `public=false`，报告第 2 章「未检索到可公开复现记录」、stats 样本 0——示例演示了登录墙过滤，但**演示结果为空**，易让使用者误解技能「查不到」 | P2 |
| B9 | `main()` 无 `SourceBlocked` 专属 except | 依赖 `ValueError` 兜底，与 B2 同源 | P2 |

**总体判断**：安全护栏方向正确（SSRF/容量/类型/证书齐全），但存在 1 个真实绕过窗口（P0）和若干分类/边界问题，需在发版分支修复。

---

# 第二部分：完整验证方案（供工程师/QA 执行）

> 执行约定：所有命令在技能根目录（含 SKILL.md 的目录）运行；`python` 指 Python 3。预期退出码以本节定义为准（即**当前实现的真实值**，用于发现回归，不对照已标注 P1 的文档值作验收）。每条例都以「命令 + 预期 JSON 关键字段 + 预期退出码」断言。

## 5. 功能验证清单

### 5.1 --version 与基础

| # | 命令 | 输入 | 预期输出 | 预期退出码 | 验证点 |
|---|---|---|---|---|---|
| V01 | `python scripts/fetch.py --version` | 无 | 标准输出 = `1.3.2` | 0 | 与 SKILL.md metadata.version、zip 名一致 |
| V02 | `python scripts/fetch.py`（无子命令） | 无 | argparse 报「缺少 cmd」 | 2 | 参数解析正常 |
| V03 | `python scripts/fetch.py search --source bad --query x` | 未知源 | errors 含 `bad:unsupported`，无结果 | 5 | 未知源不崩溃 |

### 5.2 search

| # | 命令 | 输入 | 预期输出 | 预期退出码 | 验证点 |
|---|---|---|---|---|---|
| V04 | `search --source so360 --query "聚合路由器" --count 3` | 正常关键词 | `items` 非空、`type∈{web,bid}`、每条含 `title/url/snippet/date`；`source_status.status=ok`、`used=["so360"]` | 0 | 主源命中；type/date 字段 |
| V05 | `search --source all --query "聚合路由器"` | 多源 | 先 so360 后 suning；`source_status.used` 包含成功源；suning 条目 `type=product` | 0（若 so360 命中） | `all` 展开为链（1.3.2 修复） |
| V06 | `search --source suning --query "路由器"` | 商品检索 | `items[].type=product`、含 `product_id/shop_id`，`price=""`、`price_note="价格需浏览器获取"` | 0（若解析到条目） | suning 解析器 |
| V07 | `search --source so360 --query "绝无此物12345xyz"` | 无结果词 | `items=[]`、`source_status.status=unavailable`、`warning` 出现 | 5 | 空结果语义 + 不判「无此产品」 |
| V08 | `search --source so360 --query "聚合路由器" --from 2026-01-01 --to 2026-12-31` | 日期过滤 | items 仅保留日期在区间内；无日期条目保留 | 0/5 | 日期过滤语义 |
| V09 | `search --source so360 --query x --resolve` | 跳转解析 | so360 链接解析为最终 URL（逐条请求，慢） | 0/5 | `resolve_redirect` |
| V10 | `search --source so360 --query "路由器" --match-mode winner --exclude 二手 --region 浙江` | 旧 API 兼容 | 无异常、按过滤生效 | 0/5 | 兼容参数不崩 |
| V11 | `search --source so360 --query x --no-cache` 连打两次 | 缓存跳过 | 第二次仍发起网络（非命中缓存） | 0/5 | `--no-cache` |

### 5.3 detail

| # | 命令 | 输入 | 预期输出 | 预期退出码 | 验证点 |
|---|---|---|---|---|---|
| V12 | `detail --url "http://www.cnqyt.cn/product-20070913592429827.aspx"` | 官网产品页 | `title/text_len/attachments/text` 非空；`source_status.status=ok、used=["detail"]` | 0 | 详情抽取 |
| V13 | `detail --url "http://127.0.0.1/"` | 内网 | 拒绝，错误信息含「内网/本机」，`ValueError` 分支 | 4 | SSRF 拦截 |
| V14 | `detail --url "file:///etc/passwd"` | 非 http(s) | 拒绝 | 4 | scheme 白名单 |
| V15 | `detail --url "<一个重定向到内网的公网 URL>"` | 跳转 SSRF | **（风险验证）** 观察是否实际访问到内网目标（应禁止）；验证 P0 缺陷是否修复 | 4 | 跳转 SSRF |

### 5.4 conflict（参数矛盾/冲突/取严）

| # | 命令 | 输入 spec | 预期输出 | 预期退出码 | 验证点 |
|---|---|---|---|---|---|
| V16 | 单位等价 | `{"params":[{"id":"P1","text":"吞吐≥1Gbps","relevance":"matched"},{"id":"P2","text":"吞吐≥1000Mbps","relevance":"matched"}]}` | 归一到 Gbps 后**等价，不判冲突**，`conflicts` 不含吞吐 | 0 | 单位归一化不误判 |
| V17 | 取严 | 内存 `≥128GB` + `≥256GB`（均 matched） | `duplicate_take_strict`，`suggested_priority` 含「取更严 256」，`pause_for_confirmation=true` | 0 | 取严正确 |
| V18 | 区间（B1 缺陷验证） | 内存 `≥128GB` + `≤256GB`（均 matched） | **预期不应判冲突**（当前实现会误判 `take_strict`，需先修 B1） | 0 | 区间不误判为冲突 |
| V19 | 互斥 | 重量≤1.5kg + 电池≥100Wh + 屏幕≥17英寸（matched） | `mutual_exclusion(weight/battery/screen)` + `pause` | 0 | 不可能三角 |
| V20 | 硬软冲突 | 功耗≤150W(matched) + 吞吐≥200G(matched) | `power/performance` 互斥 | 0 | 预置互斥对 |
| V21 | mismatch 参数 | 加一条 `relevance:"mismatch"` 参数 | 进 `unverified` 单列，**不进 conflicts** | 0 | 未核验分支 |
| V22 | 无 relevance 标注 | 参数无 relevance | 全进 unverified，不判断 | 0 | 前置依赖 |
| V23 | `--json` | 同上 | 标准 JSON（conflicts/unverified/suggested_priority/pause_for_confirmation） | 0 | JSON 输出 |

### 5.5 stats / match / report

| # | 命令 | 输入 | 预期输出 | 预期退出码 | 验证点 |
|---|---|---|---|---|---|
| V24 | `stats --input examples/candidates-example.json` | 示例候选 | 因 bid_record 为登录墙 → 只统计 `public=true`，样本 0；`price` 无有效值（此为预期，见 B8） | 0 | 登录墙过滤 |
| V25 | `stats --input <含公开 no. 的 candidates>` | 公开中标记录 | `brands/purchasers/winners` Top 统计 + `price{min/median/max}`，`55000元/台`→55000 | 0 | 价格解析/统计 |
| V26 | `match --spec examples/spec-example.json --candidates examples/candidates-example.json --json` | 示例 | 输出 matrix（params/candidates/rows）；「满足/部分满足」带 evidence+http(s) source；zhiliaobiaoxun 记录 `public=false` | 0 | 强证据校验 + 登录墙 |
| V27 | `match` 非法状态/缺证据 | 候选 status 设「符合」或「满足」缺证据 | 报错（非法状态/必须附证据/必须 http(s)） | 4 | I4 强制证据 |
| V28 | `report --input matrix.json --extra extra.json` | matrix+extra | 8 章 Markdown；第 2 章不含 public=false；表格 `|` 被转义 | 0 | 报告渲染/8 章结构 |
| V29 | `report` 输入文件不存在 | 缺文件 | **（缺陷验证）当前裸 traceback/退出码 1**；修 B3 后应有友好错误 | 1→应改 | B3 修复 |

### 5.6 cache

| # | 命令 | 输入 | 预期输出 | 预期退出码 | 验证点 |
|---|---|---|---|---|---|
| V30 | `python scripts/fetch.py cache` | 已有缓存 | JSON `{files, blocked_like, dir}` | 0 | 状态 + 拦截页残留检查 |
| V31 | `python scripts/fetch.py cache --clear` | `--clear` | `已清除 N 个缓存文件` | 0 | 清理 |
| V32 | 缓存自愈 | 预置一个含「访问异常」的缓存 txt | 下次 `cache_load` 自动删除、返回 None | — | 拦截页自愈 |

### 5.7 无 Python 降级路径（说明性，非命令执行）

| # | 验证目标 | 验证方式 |
|---|---|---|
| V33 | 无 Python 时 agent 走 WebFetch/WebSearch L3 降级 | 说明性：确认 SKILL.md「无 Python 环境的降级」与 source-priority.md 优先级链描述自洽；agent 需产出 8 章报告并记录 `source_status.used/reason`，最终值 `degraded` |

---

## 6. 浏览器实测用例（playwright-cli）

> 目标：验证 `references/browser-recipes.md` 中仍存活的浏览器配方，并区分「站点不可达/改版」是环境问题还是技能问题。执行用 `playwright-cli` skill。
> **判废准则**：配方中出现的「明确断言点」失败才算技能配方失效；单纯「暂无数据 / 风控 / 超时」不作为配方失效证据。

### 6.1 用例表

| # | 站点 | 验证目标 | 操作步骤（playwright-cli） | 预期结果 |
|---|---|---|---|---|
| B01 | 浙江政府采购网 `zfcg.czt.zj.gov.cn` | 栏目页可打开 + JS 赋值检索配方仍有效 | 1) goto 栏目页 URL；2) 执行 browser-recipes.md 第 11-19 行的 JS 赋值+点击 `button.search-btn`；3) 等列表渲染；4) 提取 `a[href*="/site/detail"]` | 出现结果列表或「暂无数据」；选择器未抛严格模式冲突；JS 赋值能触发检索 |
| B02 | 政采云 `zcygov.cn` | 旧深链 404 是否仍属实、首页导航路径可用 | 1) 直访旧深链（应 404）；2) goto 首页 → 点「采购公告」导航 → 检索 | 旧深链 404（配方说明成立）；首页入口可导航 |
| B03 | 全国公共资源交易平台 `ggzy.gov.cn` | SPA 站内检索可用 | goto 首页 → 等 JS 渲染 → 站内搜索框输入关键词 → 提交 | 结果列表出现；未出现登录强制 |
| B04 | 广东政府采购网 `gdgpo.czt.gd.gov.cn` | SPA 等待渲染后检索可用 | goto → 等待列表渲染 → 检索 | 结果渲染后可见 |
| B05 | 一个 browser 类 SPA（如 sgcc/ct_ygcg/cmcc 任选） | 站点是否需登录/风控（验证「登录墙规则」） | 访问入口 → 观察是否 302 登录页/验证码 | 需登录则标 `public=false`，不作证据；不尝试绕过 |
| B06 | 1688 搜索 `s.1688.com` | 反爬/登录墙识别 | 访问搜索结果页 | 需登录/反爬则停，按登录墙规则处理 |

### 6.2 站点不可达时的判定规则（环境 vs 技能）

| 现象 | 判定 | 处理 |
|---|---|---|
| 「暂无数据」/ 明确 0 结果文案 | 环境正常、技能正常、就是无命中 | 记缺口，换源 |
| 超时 / 连接失败 / DNS 失败 | 优先判定**环境/网络**问题 | 换网络重试 1 次；仍失败记 `reason=network`，走降级 |
| 验证码 / 403「频繁访问」 | 源有风控，**非技能 bug** | 记 `reason=blocked`，冷却 ≥10 分钟或换浏览器源 |
| 登录墙（302 /login） | 源需登录，**非技能 bug** | `public=false`，进缺口 |
| 配方选择器报错「strict mode」或多元素命中 | **技能配方失效**（站点改版） | 修 browser-recipes.md，更新「最后验证日期」 |
| 配方 JS 赋值后「点搜索无反应」 | 站点改版，**技能配方失效** | 用浏览器手动定位新选择器，回写配方 |
| detail 证书 `cert_env` | **本地/环境 CA 链问题** | 更新 certifi/系统 CA，不改技能 |
| detail 证书 `cert_source` | 来源可信度受损，**非技能 bug** | 标「来源可信度降低」+ 降级 |

---

## 7. 上线交付 checklist（「发给别人直接用」前必过）

### 7.1 安装与冷启动

- [ ] 在 **WorkBuddy** 实测：解压/安装 `product-sourcing-1.3.2.zip` 后技能列表出现 `product-sourcing`
- [ ] 在 **macOS/Linux** 实测解压：zip 顶层为 `product-sourcing/` 目录（**修复 P1 反斜杠问题后再测一次**）
- [ ] 冷启动：发一句触发词（如「帮我找聚合路由器厂家和报价」）能被正确路由到该技能并执行前置 `cd` + `--version`
- [ ] 无 Python 环境冷启动：走 WebFetch/WebSearch 降级仍产出 8 章报告（不因无 Python 而报错）

### 7.2 依赖与环境

- [ ] Python 3（仅标准库）下全命令可跑；无第三方依赖（`import` 全为标准库已确认）
- [ ] Windows PowerShell 下 `package.ps1` 可重复打包，版本号自动读取

### 7.3 功能回归（映射第 5 节）

- [ ] V01–V33 全绿；**P0/P1 修复点（V15、V18、退出码 3）已回归**

### 7.4 文档与一致性

- [ ] SKILL.md / references 命令、退出码、source_status、reason 与 fetch.py **重新对齐**（修复退出码 3 幽灵码、detail 退出码、warning 文案）
- [ ] INSTALL.md 补 WorkBuddy 安装路径
- [ ] examples 示例与 relevance 标注对齐（spec-example.json 补 `relevance`）
- [ ] `metadata.version` 与 `fetch.py VERSION` 有自动校验（package.ps1 增加断言）

### 7.5 zip 结构与分发

- [ ] zip 含 SKILL.md/README/INSTALL/LICENSE/CHANGELOG + scripts/references/examples，无 tests/、无 __pycache__
- [ ] zip 内为**正斜杠路径**（跨平台），顶层目录名 == `name` == `product-sourcing`
- [ ] 不同助手（WorkBuddy/Qoder/Claude Code）安装路径均已在 INSTALL.md 覆盖

### 7.6 安全红线

- [ ] SSRF 跳转逐跳校验已修复（自定义 RedirectHandler），内网/元数据地址在**发起请求前**即被拦截
- [ ] 全链路无 `verify=False` / `--insecure`
- [ ] 登录墙/验证码/付费墙不绕过的语义仍在（`public=false` 过滤、`SourceBlocked` 退出码正确为 5）

### 7.7 跨 AI 助手兼容性

- [ ] `allowed-tools` 工具名在目标助手环境可被识别并授权（实测触发脚本调用）
- [ ] 触发词/描述在目标助手不与其他技能误触发（与 tender-search / mro-inquiry-match 边界清晰）

---

## 附：严重度汇总（修复优先级）

| 严重度 | 条目 | 建议 |
|---|---|---|
| **P0** | SSRF 跳转 TOCTOU（detail，第 4.1 节） | 换自定义 RedirectHandler，逐跳 `check_url_allowed` 后再发请求 |
| **P1** | 退出码 3「源未验证」幽灵码（1.2 节） | 未验证/禁用源分支返回 `EXIT_UNVERIFIED=3` 或从文档删除该退出码 |
| **P1** | `_take_strict` 对区间（ge+le）误判取严（B1） | 仅在 op 同向时取严；跨方向识别为区间 |
| **P1** | zip 反斜杠路径跨平台（3.3 节） | 打包后重写 zip 条目名，或用跨平台压缩方式 |
| P2 | detail 验证码退出码 4 应 5（B2）；缺文件裸 traceback（B3）；ValueError 误标 unsupported（B4）；`type=product` 未文档化；suning 无 date；warning 文案 degraded 误写 unavailable；示例无 relevance/登录墙演示为空；INSTALL 缺 WorkBuddy 路径；版本双处同步无校验 | 逐项见对应章节 |