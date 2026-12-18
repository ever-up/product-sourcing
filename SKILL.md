---
name: product-sourcing
description: 给定产品名称与参数要求，检索公开信息、比对参数并交付一份带证据的选型报告。当用户要"找这个产品是谁家造的/多少钱/有没有同款替代/参数能不能对上"，需要产品链接、生产厂家、历史中标价、厂家联系方式时使用。适用：新品寻源、投标选型、参数逐条应答、找替代型号、摸同行报价。产出：候选产品对比表 + 参数逐条偏离表（满足/部分满足/存疑/未检索到）+ 中标记录佐证 + 价格区间 + 厂家联系方式 + 数据缺口清单。触发词：找产品、找厂家、产品寻源、查中标价格、中标品牌、参数对比、参数应答、厂家联系方式、询价、选型、同款产品、替代型号、供应商推荐。不适用于：只查招标公告原文或开标时间（用 tender-search）、已有 BOM 清单批量匹配商品（用 mro-inquiry-match）、只做文档排版或参数摘录。
license: proprietary
allowed-tools: Bash, Read, Write, WebFetch, WebSearch
metadata:
  version: 1.3.3
  author: huistone
  homepage: https://gitee.com/huistone/skill-warehouse
---

# 产品寻源（product-sourcing）

输入：产品名称 + 参数清单（可选型号/预算/地区/用途）。
输出：候选产品（链接、厂家、公开价格、联系方式）+ 参数逐条匹配证据 + 中标记录佐证 + 统计 + 数据缺口。

> 核心原则：**先查历史中标记录找真实中标品牌/厂家，再核对产品参数与公开链接**；只用公开、可复现的数据；未检索到的写"未检索到"，绝不编造。登录墙/付费墙后的页面不能作为证据（技能会自动剔除并列入缺口）。

## 执行前置（重要）

**所有命令都必须在本技能根目录（SKILL.md 所在目录）执行**，因为脚本用相对路径 `scripts/fetch.py` 调用。直接在其他目录执行会报 file not found。

```bash
# 第一步永远是进入技能根目录（把路径换成你机器上的实际安装位置）
cd ~/.workbuddy/skills/product-sourcing        # Windows: cd ~/.workbuddy/skills/product-sourcing
pwd && ls SKILL.md scripts/fetch.py             # 确认进入成功再往下走
```

- 常见安装位置：WorkBuddy 用户级 `~/.workbuddy/skills/product-sourcing/`；项目级 `<项目>/.workbuddy/skills/product-sourcing/`；Qoder `~/.qoder/skills/product-sourcing/`；Claude Code `~/.claude/skills/product-sourcing/`。**找不到就先确认技能实际装在哪，不要猜路径硬跑。**
- 需要 Python 3（纯标准库，无第三方依赖）；没有 Python 时走文末"无 Python 环境的降级"。
- 报告模板与数据源清单外置：`references/output-template.md`、`references/sources.md`、`references/browser-recipes.md`。

## 取数流程（检索源优先级链）

**必须按下面的优先级链取数，每一级失败都要记录原因并降级，严禁静默返回空。** 完整规则见 `references/source-priority.md`。

1. L1 主源 `so360`（脚本直连，命中 `type=bid` 优先）→ L2 脚本次源 `suning`（可 `--source so360,suning`）→ L3 降级检索（WebSearch / 浏览器，见 `references/browser-recipes.md`）→ L4 官网 `detail` 页复核。
   > **so360 高频风控提醒（实测）**：so360 常一查即被验证码拦截（`reason=so360:blocked`、退出码 5，甚至第一轮第一条查询就触发）。**它应被当作"试探性首源"而非"必达主源"**——触发 `so360:blocked` 后不要等待冷却重试，直接按下一条的降级顺序走 `suning` → WebSearch / 浏览器，把时间花在能产出结果的降级源上。
2. 每次取数输出必须带 `source_status` 字段，三态：`ok`（主源命中可核验）/ `degraded`（走了降级，结果可能不完整）/ `unavailable`（所有源不可达）。
3. 失败原因统一归类写入 `reason`：`blocked`（风控/验证码）、`cert_env`（本地 CA 链缺失，环境问题）、`cert_source`（来源证书无效，可信度受损）、`network`（超时/不可达）、`unsupported`（未验证/禁用源）、`login_wall`（登录墙）。另：结果与目标产品型号/品类不符时，追加 `relevance_mismatch`（相关性不匹配）。

**显式降级指令（必须执行）**：当脚本返回 `source_status.status="unavailable"` 且 `reason` 含 `blocked`、`cert_env` 或 `cert_source` 时，**必须先执行 L3 降级**（WebSearch / 浏览器，见 `references/browser-recipes.md`），不得就此终止、不得返回空结果。降级拿到产出后，最终交付报告的 `source_status` **重算为 `degraded`**，并在 reason 中**保留原始失败原因**（如 `so360:blocked` 或 `detail:cert_source`），同时标注"来源可信度降低"（`cert_source` 时）。`cert_env` 属环境问题，应一并提示"本地 CA 链/信任库需更新"，但不改技能逻辑去忽略校验。**任何情况下都严禁把"未获取到数据"写成"无此产品"或"参数不匹配"。**

**硬约束：`unavailable` 只能判定为"未能获取数据"，严禁判定为"无此产品"或"参数不匹配"。** 拿不到数据 ≠ 不符合要求，二者必须分开表述。

数据源清单与模板见 `references/sources.md`、`references/source-priority.md`。

## 检索命令

```bash
# 前提：已按上面「执行前置」cd 到技能根目录（pwd 能看到 SKILL.md）

python scripts/fetch.py search --source so360 --query "多链路聚合设备厂家" --count 10
python scripts/fetch.py search --source so360 --query "聚合路由器" --pages 2 --from 2026-01-01 --to 2026-12-31
python scripts/fetch.py search --source all --query "聚合路由器" --resolve
python scripts/fetch.py detail --url "http://www.cnqyt.cn/product-20070913592429827.aspx"
python scripts/fetch.py stats  --input candidates.json          # Top品牌/采购单位/中标单位/单价区间
python scripts/fetch.py match  --spec spec.json --candidates candidates.json --json > matrix.json
python scripts/fetch.py report --input matrix.json --extra extra.json   # 按 references/output-template.md 渲染
python scripts/fetch.py cache              # 缓存状态（含拦截页残留检查）
python scripts/fetch.py cache --clear      # 清理缓存
python scripts/fetch.py conflict --spec spec.json              # 参数矛盾/冲突/取严检测
python scripts/fetch.py conflict --spec spec.json --json       # 输出冲突清单 JSON
```

> 本节是命令的唯一权威清单；`references/sources.md` 不再重复罗列，只放数据源与模板。

要点：
- 输出 `{"items","errors","relevance","warning"?,"source_status"}`；`items[].type=bid|web|product`（`bid`=招标/中标公告、`web`=普通网页、`product`=苏宁商品条目）、`items[].date` 为从标题/摘要抽取的公告日期（suning 商品条目无 `date` 字段）。
- **验证码风控**：触发时 `errors[].blocked=true`、`source_status.status="unavailable"`、`reason=["so360:blocked"]`，脚本退出码 `5`。此时**必须**降级到浏览器 / WebSearch（L3），而不是就此返回空结果。**so360 高频风控，遇 `so360:blocked` 不要等待冷却重试，直接降级 `suning` → WebSearch / 浏览器**（同上"so360 高频风控提醒"）。
- **SSL 证书错误**：`detail` 遇到 `CERTIFICATE_VERIFY_FAILED` 时，脚本自动二分类——`cert_env`（自本地信任库/CA 链缺失，环境问题）或 `cert_source`（来源证书自签名/过期/主机名不匹配，来源可信度受损），标记该源 `reason=detail:cert_env|cert_source`，降级到 WebSearch 公开检索**（必须执行，见上文"显式降级指令"）**。`cert_source` 在输出标注"来源可信度降低"。**严禁关闭证书校验（verify=False / --insecure）绕过**；`cert_env` 修环境（更新 certifi / 系统 CA），不改技能逻辑。
- 退出码：`0` 成功；`2` 网络失败；`4` 输入错误/安全拦截；`5` 验证码或不匹配。
- `--no-cache` 跳过缓存（时效性敏感时使用）；JSON 输入兼容 BOM。

## 浏览器检索

浏览器是第二检索通道，用于脚本被风控、或目标源只在浏览器可用时。**具体站点操作配方外置在 `references/browser-recipes.md`**（浙江政采的 JS 赋值配方、政采云入口、ggzy/广东/国网/电信/移动/1688 等），用到时先读该文件，不要在正文凭记忆操作。

- 何时切浏览器：脚本退出码 `5`（验证码/不匹配）、或目标源为 `browser` 模式。
- 结果一律用 `detail` 复核正文，再把公开可访问的详情页链接作为证据。
- 登录墙页面不作证据（自动标 `public=false`，进第 8 章缺口）。

## 工作流

### 第 1 步：参数结构化
产品名、别名、型号、参数关键词（含数值）、排除词（维修/耗材/配件）。

### 第 2 步：第一轮 —— 历史中标检索（核心）
1. 脚本检索（注意 so360 频率限制，单轮 ≤3-4 条查询）：`search --source so360 --query "<产品名>中标"`；命中 `type=bid` 的结果优先。
2. 浏览器检索（`references/browser-recipes.md` 的配方 + sources.md 的 browser 源）：浙江政采、政采云、ggzy、军队采购、国铁、电信/移动/国网。
3. 每条中标记录整理为 `bid_records`：标题、日期(YYYY-MM-DD)、采购单位、中标单位、品牌、型号、金额/单价、**公开可访问的原文链接**。登录墙页面（如知了标讯）不算证据，会在报告中自动剔除并列入缺口。

### 第 3 步：第二轮 —— 厂家反查
1. `search --source so360 --query "<品牌><型号>官网"` 定位官网/产品页；必要时 `--no-cache`。
2. `detail` 抽取产品页正文与附件链接（PDF 附件需用浏览器打开）。
3. 联系方式：官网"联系我们"优先；黄页来源标注"需核实"。

### 第 4 步：参数匹配
四态：满足/部分满足（**必须附证据文本 + http(s) 公开链接，否则 match 直接报错**）/存疑/未检索到。**「部分满足/存疑」须在 `gap` 字段写明不符合点在哪**（如要求≥1800N 实测 1257N → `gap:"差 543N，不达标"`），四态中「满足/未检索到」可不填 gap（渲染为 `-`）。偏离表列含「投标可用性」，由四态推导（见 `references/output-template.md` 第 5 章）：满足→可应答、部分满足→需厂商书面确认、存疑→需核验、未检索到→留空（不得当作不符）。

**参数矛盾/冲突/取严检测（硬约束，见 `references/param-conflict-rules.md`）**：结构化参数后、生成偏离表前，必须先跑 `conflict --spec spec.json`（参数需带 `relevance` 标注）。**检测到矛盾/冲突时，必须输出「冲突清单 + 建议优先级 + 暂停确认」，并停下来请求用户确认，不得自行选定一个值继续生成偏离表。** 只对 `relevance=matched` 的参数做矛盾/取严判断；`relevance=mismatch` 的参数先走「未核验」分支，不参与取严、不参与互斥。

### 第 5 步：统计与报告
`stats --input candidates.json`（Top 品牌/采购单位/中标单位、单价区间，只统计可公开复现记录）→ `match` → `report`。

**报告结构以 `references/output-template.md` 为准（9 章：检索摘要 / 中标记录证据 / 候选产品对比 / 首选备选建议 / 参数逐条偏离表 / 价格与预算建议 / 厂家联系方式 / 数据缺口 / 合理化寻源路径建议）**。候选按「符合分」降序排列，偏离项过多（符合分占比低于阈值，默认 0.35，可 `--omit-ratio` 或 `extra.matrix.omit_ratio` 覆盖）的候选不再逐条展开偏离表，只保留对比行。用 `report` 命令渲染时模板自动套用；若手工撰写，必须先读该模板再写，不得自行组织结构。输入 JSON 的字段定义（`spec.json` / `candidates.json` / `extra.json`）也在该文件末尾。

### 第 6 步：缺口清单
无公开证据的参数、需厂商书面确认事项、不可用源（含验证码风控的源）。建议下一步。

## 无 Python 环境的降级
按 `references/source-priority.md` 的优先级链，用 WebFetch/WebSearch 执行 L3 降级检索（配方与 URL 模板见 `references/browser-recipes.md`、`references/sources.md`）；功能不删减，报告仍按 `references/output-template.md` 的 9 章结构输出。降级路径同样要在 `source_status` 里记录 `used` 与 `reason`，最终值重算为 `degraded`。

## 合规红线
- 不绕过登录、验证码、付费墙；同域 ≥1 次/秒；触发风控即停，转下一级源或稍后重试。
- **不关闭 SSL 证书校验**：证书异常的源标记"不可信"并降级，不忽略校验。
- 不虚构价格、型号、检测报告、联系方式；登录墙内容不作证据。
- 黄页信息标注"需核实"；报告区分"证据"与"推断"。
- **源不可达时不得判定"无此产品/不匹配"**，只可表述为"未能获取数据"。
