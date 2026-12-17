# 数据源清单与检索模板（v1.1.0，2026-12-17 复核）

**诚实口径**：注册表共 24 个源。当前**脚本直连并通过语义验证**的只有 2 个：`so360`（360 搜索）、`suning`（苏宁；价格需浏览器）；8 个为浏览器兜底；14 个为待验证（pending）。

模式说明：`http` = 脚本直连（已通过语义冒烟）；`browser` = agent 内置浏览器；`pending` = 未验证，需先按"晋升流程"验证。

## http（已验证）

| key | 名称 | 角色 | 检索 URL |
|---|---|---|---|
| so360 | 360 搜索 | 网页检索：厂家/产品/公告定位 | `https://www.so.com/s?q=<kw>`（翻页 `&pn=2`） |
| suning | 苏宁易购 | 商品链接（价格需浏览器） | `https://search.suning.com/<kw>/` |

> 备注：360 结果链接为 `so.com/link?m=...` 跳转格式（脚本 URL 中显示为原样链接）；需要最终地址时用 `search --resolve` 解析。必应（bing）因国内版对多词查询只返回首词结果，已从 http 降为 pending（浏览器兜底）。

## browser（内置浏览器）

| key | 名称 | 检索入口 |
|---|---|---|
| zcy | 政采云 | `https://www.zcygov.cn/luban/announcement/announcementlist?keyword=<kw>` |
| ggzy | 全国公共资源交易平台 | `https://www.ggzy.gov.cn/` 站内检索 |
| gd_gov | 广东政府采购网 | `https://gdgpo.czt.gd.gov.cn/` 站内检索 |
| sgcc | 国家电网电子商务平台 | `https://ecp.sgcc.com.cn/` 站内检索 |
| ct_ygcg | 中国电信阳光采购 | `https://caigou.chinatelecom.com.cn/` 站内检索 |
| cmcc | 中国移动采购与招标 | `https://b2b.10086.cn/` 站内检索 |
| ecommerce | 1688/京东/淘宝 | 1688 `https://s.1688.com/selloffer/offer_search.htm?keywords=<kw>`；京东 `https://search.jd.com/Search?keyword=<kw>&enc=utf-8`；淘宝 `https://s.taobao.com/search?q=<kw>` |

## pending（未验证，需晋升）

cebpubservice（中国招标投标公共服务平台）、jianyu（剑鱼标讯）、qianlima（千里马）、bidcenter（中国采招网）、zj_gov（浙江政采）、js_gov（江苏政采）、plap（军队采购网）、rail95306（国铁采购）、aiqicha（爱企查）、suqi（顺企网）、huangye88（黄页88）、mic（中国制造网）、makepolo（马可波罗）、chinacn（中国供应商）、bing（必应）。

**晋升流程（把 pending 变成 http）**：
1. 用浏览器打开站点检索一次，记录真实检索 URL 模板；
2. 在 `scripts/fetch.py` 的 `SOURCES[key]` 增加 `"search_tpl": "<URL 含 {query}>"`，并编写解析函数；
3. 运行 `python scripts/verify_sources.py --pending` 确认可达；
4. 为解析函数写 fixture 测试；
5. 把 `mode` 改为 `http`，更新本文件。**未完成上述步骤的源不得标记 http。**

## 禁用源（实测反爬/不可达，不硬碰）

ccgp.gov.cn（频繁访问拦截）、gsxt.gov.cn（521）、cx.cnca.cn（521）、okcis.cn（403）、联通采购（412）、百度爱采购（403）、慧聪（连接失败）、搜狗（加密页）。

## 脚本用法速查

```bash
python scripts/fetch.py search --source so360 --query "多链路聚合设备厂家" --count 10
python scripts/fetch.py search --source all --query "聚合路由器" --pages 2 --resolve
python scripts/fetch.py search --source so360 --query "多链路聚合设备" --keyword-group '["5G"]' --exclude "维保,维修"
python scripts/fetch.py detail --url "http://www.cnqyt.cn/product-20070913592429827.aspx"
python scripts/verify_sources.py            # http 语义冒烟
python scripts/verify_sources.py --pending  # 尝试 pending 源
```

注意：`http` 源解析规则随站点改版可能失效；`verify_sources.py` 语义冒烟失败或 `search` 返回 `warning` 时，改用 browser 模式并在报告缺口里注明。
