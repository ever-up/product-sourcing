---
name: product-sourcing
version: 1.2.0
description: 产品寻源与选型分析助手。当用户给出产品名称（可附参数清单），需要查历史中标记录、反查中标品牌与厂家、对比招标参数、获取产品链接/厂家/公开价格/联系方式时，必须使用本技能。触发词：找产品、找厂家、产品寻源、查中标价格、中标品牌、参数对比、厂家联系方式、询价、选型、同款产品、供应商推荐。即使用户没有说"招投标"，只要涉及"这个产品谁家造的/多少钱/参数能不能对上"，都应使用本 SKILL。
---

# 产品寻源（product-sourcing v1.2.0）

输入：产品名称 + 参数清单（可选型号/预算/地区/用途）。
输出：候选产品（链接、厂家、公开价格、联系方式）+ 参数逐条匹配证据 + 中标记录佐证 + 统计 + 数据缺口。

> 核心原则：**先查历史中标记录找真实中标品牌/厂家，再核对产品参数与公开链接**；只用公开、可复现的数据；未检索到的写"未检索到"，绝不编造。登录墙/付费墙后的页面不能作为证据（技能会自动剔除并列入缺口）。

## 数据源与模式（2026-12-17 实测口径）

- `http`：`so360`（360 搜索，主力；**有频率风控**，连续检索约 4 次后可能出现验证码，见下）、`suning`（苏宁商品）。
- `browser`：浙江政府采购网（**实测可用**）、政采云、ggzy、广东政采、国网、电信、移动、1688/京东/淘宝。
- `pending`：其余招投标/B2B 站点（需按 sources.md 的晋升流程验证后才能用）。
- 禁用：必应（服务端对多词查询只返回首词，**浏览器同样降级**）、ccgp、慧聪、百度爱采购、搜狗等。
- 完整清单与模板见 `references/sources.md`。

## 检索命令

```bash
python scripts/fetch.py search --source so360 --query "多链路聚合设备厂家" --count 10
python scripts/fetch.py search --source so360 --query "聚合路由器" --pages 2 --from 2026-01-01 --to 2026-12-31
python scripts/fetch.py search --source all --query "聚合路由器" --resolve
python scripts/fetch.py detail --url "http://www.cnqyt.cn/product-20070913592429827.aspx"
python scripts/fetch.py stats  --input candidates.json          # Top品牌/采购单位/中标单位/单价区间
python scripts/fetch.py match  --spec spec.json --candidates candidates.json --json > matrix.json
python scripts/fetch.py report --input matrix.json --extra extra.json
python scripts/fetch.py cache              # 缓存状态（含拦截页残留检查）
python scripts/fetch.py cache --clear      # 清理缓存
```

要点：
- 输出 `{"items","errors","relevance","warning"?}`；`items[].type=bid|web`、`items[].date` 为从标题/摘要抽取的公告日期。
- **验证码风控**：触发时 `errors[].blocked=true`、退出码 `5`。此时按"浏览器实测操作配方"改用浏览器，或静置 ≥10 分钟再试；**脚本不会缓存验证码页**。
- 退出码：`0` 成功；`2` 网络失败；`3` 源未验证；`4` 输入错误/安全拦截；`5` 验证码或不匹配。
- `--no-cache` 跳过缓存（时效性敏感时使用）；JSON 输入兼容 BOM。

## 浏览器实测操作配方（已验证，2026-12-17）

**浙江政府采购网（省级采购，检索可用）**
1. 打开 `https://zfcg.czt.zj.gov.cn/site/category?parentId=600007&childrenCode=ZcyAnnouncement`（采购公告栏目，自带检索表单）。
2. 关键字输入框没有 placeholder，且选择器会命中多个元素（Playwright 严格模式会报错）。用页面内 JS 赋值并点击搜索：
   ```js
   const wrap = document.querySelector('.search-list-wrap');
   const el = [...wrap.querySelectorAll('input.po-input__inner')]
     .filter(i => i.type === 'text' && !i.readOnly)[0];
   const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
   setter.call(el, '产品关键词');
   el.dispatchEvent(new Event('input', { bubbles: true }));
   document.querySelector('button.search-btn').click();
   ```
3. 结果提取：`[...document.querySelectorAll('a')].filter(a => a.href.includes('/site/detail'))`，标题即公告名；正文用 `scripts/fetch.py detail --url <链接>`。
4. 页面显示"暂无数据"＝该省确无命中（如"多链路聚合"在浙江 2026 年无记录），不是技能失败。

**其它 browser 源**：政采云从首页导航进"采购公告"再检索（其旧深链 URL 已失效，勿使用）；ggzy 首页站内检索；1688/京东/淘宝按 sources.md 的模板。

## 工作流

### 第 1 步：参数结构化
产品名、别名、型号、参数关键词（含数值）、排除词（维修/耗材/配件）。

### 第 2 步：第一轮 —— 历史中标检索（核心）
1. 脚本检索（注意 so360 频率限制，单轮 ≤3-4 条查询）：`search --source so360 --query "<产品名>中标"`；命中 `type=bid` 的结果优先。
2. 浏览器检索（sources.md 的 browser 源 + 上面的实测配方）：浙江政采、政采云、ggzy、军队采购、国铁、电信/移动/国网。
3. 每条中标记录整理为 `bid_records`：标题、日期(YYYY-MM-DD)、采购单位、中标单位、品牌、型号、金额/单价、**公开可访问的原文链接**。登录墙页面（如知了标讯）不算证据，会在报告中自动剔除并列入缺口。

### 第 3 步：第二轮 —— 厂家反查
1. `search --source so360 --query "<品牌><型号>官网"` 定位官网/产品页；必要时 `--no-cache`。
2. `detail` 抽取产品页正文与附件链接（PDF 附件需用浏览器打开）。
3. 联系方式：官网"联系我们"优先；黄页来源标注"需核实"。

### 第 4 步：参数匹配
四态：满足/部分满足（**必须附证据文本 + http(s) 公开链接，否则 match 直接报错**）/存疑/未检索到。

### 第 5 步：统计与报告
`stats --input candidates.json`（Top 品牌/采购单位/中标单位、单价区间，只统计可公开复现记录）→ `match` → `report`。

### 第 6 步：缺口清单
无公开证据的参数、需厂商书面确认事项、不可用源（含验证码风控的源）。建议下一步。

## 无 Python 环境的降级
按 sources.md 的 URL 模板用 WebFetch/浏览器执行同样流程；功能不删减。

## 合规红线
- 不绕过登录、验证码、付费墙；同域 ≥1 次/秒；触发风控即停，转浏览器或稍后重试。
- 不虚构价格、型号、检测报告、联系方式；登录墙内容不作证据。
- 黄页信息标注"需核实"；报告区分"证据"与"推断"。
