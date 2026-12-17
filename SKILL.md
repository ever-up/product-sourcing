---
name: product-sourcing
version: 1.1.0
description: 产品寻源与选型分析助手。当用户给出产品名称（可附参数清单），需要查历史中标记录、反查中标品牌与厂家、对比招标参数、获取产品链接/厂家/公开价格/联系方式时，必须使用本技能。触发词：找产品、找厂家、产品寻源、查中标价格、中标品牌、参数对比、厂家联系方式、询价、选型、同款产品、供应商推荐。即使用户没有说"招投标"，只要涉及"这个产品谁家造的/多少钱/参数能不能对上"，都应使用本 SKILL。
---

# 产品寻源（product-sourcing v1.1.0）

输入：产品名称 + 参数清单（可选型号/预算/地区/用途）。
输出：候选产品（链接、厂家、公开价格、联系方式）+ 参数逐条匹配证据 + 中标记录佐证 + 数据缺口。

> 核心原则：**先查历史中标记录找真实中标品牌/厂家，再核对产品参数与公开链接**；只用公开数据；未检索到的信息写"未检索到"，绝不编造价格、型号、联系方式或检测报告。

## 数据源与模式

- `http`（脚本直连，已语义验证）：`so360`（360 搜索，主力网页检索）、`suning`（苏宁，商品链接）。
- `browser`（内置浏览器兜底）：政采云、ggzy、广东政采、国网、电信、移动、1688/京东/淘宝。
- `pending`（未验证，需先验证）：必应（国内版对多词查询只返回首词，需浏览器）、各大招投标与 B2B 站点。
- 被反爬拦截的站点已列入禁用清单，不硬碰。完整清单与检索模板见 `references/sources.md`。

## 检索命令

```bash
python scripts/fetch.py search --source so360 --query "多链路聚合设备厂家" --count 10
python scripts/fetch.py search --source all --query "聚合路由器" --pages 2
python scripts/fetch.py search --source so360 --query "多链路聚合设备" \
  --keyword-group '["5G"]' --exclude "维保,维修" --region "黑龙江"
python scripts/fetch.py detail --url "http://www.cnqyt.cn/product-20070913592429827.aspx"
python scripts/fetch.py match  --spec spec.json --candidates candidates.json
python scripts/fetch.py report --input matrix.json --extra extra.json
```

- 输出结构：`{"items":[...], "errors":[...], "relevance":0.xx}`。
- **相关性闸门**：若 `relevance < 0.3` 或结果为空，输出带 `warning` 且退出码为 `5` —— 此时必须改用内置浏览器打开目标站点检索（见 sources.md 的浏览器源清单），不得把跑偏结果当证据。
- 退出码：`0` 成功；`2` 网络失败；`3` 源未验证；`4` 输入错误；`5` 相关性不匹配。
- `--match-mode/--keyword-group/--exclude/--region` 兼容旧 API（tender-search）的查询语义；在招标适配器接入前，sm/brand/caller/winner 按"标题+摘要"近似匹配。
- `detail` 仅允许 http/https 公网地址（拒绝 file:/data:/内网/本机）；非网页内容（PDF/图片）会明确提示改用浏览器打开附件。

## 工作流

### 第 1 步：参数结构化
提取：产品名、别名、型号、参数关键词（含数值如 IP66、6路5G、12000mAh）、排除词（维修/耗材/配件）。

### 第 2 步：第一轮 —— 历史中标检索（核心）
1. 脚本检索：`search --source so360 --query "<产品名>中标"`（必要时加 `--keyword-group`）。
2. 浏览器检索招投标平台（sources.md 的 browser 源）：政采云 `https://www.zcygov.cn/luban/announcement/announcementlist?keyword=<产品名>`、ggzy、省级政采网、军队采购、国铁、电信/移动/国网。
3. 提取每条中标记录为 `bid_records` 条目：公告标题、日期(YYYY-MM-DD)、采购单位、中标单位、品牌、型号、金额/单价、公告链接。

### 第 3 步：第二轮 —— 厂家反查
1. `search --source so360 --query "<品牌><型号>官网"` 定位厂家官网与产品页；`detail` 抽取正文与附件链接。
2. 联系方式：优先官网"联系我们"页；黄页来源标注"需核实"。
3. 商品价格：`search --source suning`（价格需浏览器）；1688/京东/淘宝用浏览器。

### 第 4 步：参数匹配
为每个候选建 JSON（见 output-template.md）。四态定义：

- **满足 / 部分满足**：必须有 `evidence` 文本 + `http(s)` 证据链接，否则 `fetch.py match` 直接报错（防编造闸门）。
- **存疑**：仅有间接证据。
- **未检索到**：无公开证据（默认态）。

### 第 5 步：输出报告
`python scripts/fetch.py match ... --json > matrix.json`，再 `report --input matrix.json`；报告含 8 章节，中标记录渲染为 7 列表格。价格必须写"金额+项目名+日期+来源链接"。

### 第 6 步：缺口清单
列出：无公开证据的参数、需厂商书面确认事项、不可用源。建议下一步（补充关键词/浏览器检索/联系厂商）。

## 无 Python 环境的降级
按 `references/sources.md` 的 URL 模板用 WebFetch/curl 直接检索并解析；浏览器源用内置浏览器。功能不删减，只是更慢。

## 合规红线
- 不绕过登录、验证码、付费墙；同域 ≥1 次/秒。
- 不虚构任何价格、型号、检测报告、联系方式。
- 第三方黄页信息标注"黄页来源，需核实"。
- 报告必须区分"检索到的证据"与"推断"。
