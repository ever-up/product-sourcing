# 数据源清单与检索模板（v1.2.0，2026-12-17 端到端实测后更新）

**诚实口径**：注册表 23 个源 = 脚本直连 2 个（`so360` 限频、`suning`）+ 浏览器 8 个 + 待验证 13 个。被反爬/服务端降级的站点在禁用清单，不硬碰。

模式说明：`http` = 脚本直连（已通过语义冒烟）；`browser` = agent 内置浏览器（交互配方见 SKILL.md）；`pending` = 未验证。

## http（已验证）

| key | 名称 | 角色 | 检索 URL | 风控备注 |
|---|---|---|---|---|
| so360 | 360 搜索 | 网页检索：厂家/产品/公告定位 | `https://www.so.com/s?q=<kw>`（翻页 `&pn=2`） | **连续约 4 次查询后可能 302 到验证码页（qcaptcha.so.com），冷却 ≥10 分钟**；脚本已识别并不缓存验证码页 |
| suning | 苏宁易购 | 商品链接（价格需浏览器） | `https://search.suning.com/<kw>/` | 无 |

## browser（内置浏览器；zj_gov 已实测可用）

| key | 名称 | 入口 | 备注 |
|---|---|---|---|
| zj_gov | 浙江政府采购网 | `https://zfcg.czt.zj.gov.cn/site/category?parentId=600007&childrenCode=ZcyAnnouncement` | **已实测**：栏目页自带检索表单，操作配方见 SKILL.md；"暂无数据"表示该省确无命中 |
| zcy | 政采云 | 从 `https://www.zcygov.cn/` 首页导航进"采购公告"再检索 | 旧深链 URL 已失效（实测 404），勿再用 |
| ggzy | 全国公共资源交易平台 | `https://www.ggzy.gov.cn/` 站内检索 | JS 重 |
| gd_gov | 广东政府采购网 | `https://gdgpo.czt.gd.gov.cn/` | SPA |
| sgcc | 国家电网电子商务平台 | `https://ecp.sgcc.com.cn/` | SPA |
| ct_ygcg | 中国电信阳光采购 | `https://caigou.chinatelecom.com.cn/` | SPA |
| cmcc | 中国移动采购与招标 | `https://b2b.10086.cn/` | SPA |
| ecommerce | 1688/京东/淘宝 | 1688 `https://s.1688.com/selloffer/offer_search.htm?keywords=<kw>`；京东 `https://search.jd.com/Search?keyword=<kw>&enc=utf-8`；淘宝 `https://s.taobao.com/search?q=<kw>` | 反爬强，需登录的页面按"登录墙规则"处理 |

## pending（未验证）13 个

cebpubservice、jianyu、qianlima、bidcenter、js_gov、plap、rail95306、aiqicha、suqi、huangye88、mic、makepolo、chinacn。

**晋升流程**：浏览器实测检索 → 记录 URL 模板与解析规则 → `SOURCES[key]["search_tpl"]` + 解析函数 + fixture 测试 → `verify_sources.py --pending` → 改 `mode="http"` 并更新本文件。未完成不得标 http。

## 禁用（实测不可用）

| 站点 | 原因 |
|---|---|
| 必应 cn.bing.com | 服务端对多词查询只返回首词结果；**实测真实浏览器同样降级**，不可救 |
| ccgp.gov.cn | "频繁访问"拦截 |
| gsxt.gov.cn / cx.cnca.cn | 521 反爬 |
| okcis.cn | 403 |
| 联通采购 | 412 |
| 百度爱采购 | 403 安全验证 |
| 慧聪 | 连接失败 |
| 搜狗 | 加密页 |

## 登录墙规则（重要）

`zhiliaobiaoxun.com`（知了标讯）等站点的公告页需登录才可查看（实测 302 → /login）。此类链接**不得作为中标证据**：`match` 会把这类记录标记 `public=false`，报告第 2 章不采用，自动列入第 8 章缺口；`stats` 只统计 `public=true` 记录。

## 脚本用法速查

```bash
python scripts/fetch.py search --source so360 --query "多链路聚合设备厂家" --count 10
python scripts/fetch.py search --source so360 --query "聚合路由器" --from 2026-01-01 --to 2026-12-31
python scripts/fetch.py search --source all --query "聚合路由器" --pages 2 --resolve --no-cache
python scripts/fetch.py stats --input candidates.json
python scripts/fetch.py cache            # 缓存状态
python scripts/fetch.py cache --clear
python scripts/verify_sources.py         # http 语义冒烟
python scripts/verify_sources.py --pending
```
