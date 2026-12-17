# 数据源清单与检索模板（2026-12-16 实测）

模式说明：`http` = 脚本直连（已验证）；`browser` = agent 内置浏览器；`pending` = 未验证（先跑 `python scripts/verify_sources.py`）。

## 招投标 / 政府采购

| key | 名称 | 角色 | 模式 | 检索 URL 模板 |
|---|---|---|---|---|
| cebpubservice | 中国招标投标公共服务平台 | 全国工程/服务招标 | pending | `http://www.cebpubservice.com/`（站内检索） |
| jianyu | 剑鱼标讯 | 多源聚合 | pending | `https://www.jianyu360.cn/`（站内检索） |
| qianlima | 千里马招标网 | 招标/中标 | pending | `https://www.qianlima.com/`（站内检索） |
| bidcenter | 中国采招网 | 招标/中标 | pending | `https://www.bidcenter.com.cn/`（站内检索） |
| zcy | 政采云 | 多省政府采购 | browser | `https://www.zcygov.cn/luban/announcement/announcementlist?keyword=<kw>` |
| zj_gov | 浙江政府采购网 | 省级采购 | pending | `https://zfcg.czt.zj.gov.cn/`（站内检索） |
| js_gov | 江苏政府采购网 | 省级采购 | pending | `http://www.ccgp-jiangsu.gov.cn/`（站内检索） |
| gd_gov | 广东政府采购网 | 省级采购 | browser | `https://gdgpo.czt.gd.gov.cn/`（站内检索） |
| ggzy | 全国公共资源交易平台 | 工程交易 | browser | `https://www.ggzy.gov.cn/`（站内检索） |
| plap | 军队采购网 | 军队采购 | pending | `https://www.plap.mil.cn/`（站内检索） |
| rail95306 | 国铁采购平台 | 铁路采购 | pending | `https://cg.95306.cn/`（站内检索） |
| sgcc | 国家电网电商平台 | 电力采购 | browser | `https://ecp.sgcc.com.cn/`（站内检索） |
| ct_ygcg | 中国电信阳光采购 | 电信采购 | browser | `https://caigou.chinatelecom.com.cn/`（站内检索） |
| cmcc | 中国移动采购与招标 | 运营商采购 | browser | `https://b2b.10086.cn/`（站内检索） |

## 企业 / 厂家信息

| key | 名称 | 角色 | 模式 | 检索 URL 模板 |
|---|---|---|---|---|
| aiqicha | 爱企查 | 工商/地址/电话摘要 | pending | `https://aiqicha.baidu.com/s?q=<公司名>&t=0`（需浏览器验证） |
| suqi | 顺企网 | 企业联系方式 | pending | `https://www.11467.com/`（站内检索） |
| huangye88 | 黄页88 | 企业联系方式 | pending | `https://www.huangye88.com/`（站内检索） |

## 商品 / B2B

| key | 名称 | 角色 | 模式 | 检索 URL 模板 |
|---|---|---|---|---|
| suning | 苏宁易购 | 商品链接（价格需浏览器） | http | `https://search.suning.com/<kw>/` |
| mic | 中国制造网 | 厂家/产品页 | pending | `https://www.made-in-china.com/`（站内检索） |
| makepolo | 马可波罗 | 厂家/产品页 | pending | `https://www.makepolo.com/`（站内检索） |
| chinacn | 中国供应商 | 厂家/联系方式 | pending | `https://www.china.cn/`（站内检索） |
| ecommerce | 1688/京东/淘宝 | 商品/价格 | browser | 1688 `https://s.1688.com/selloffer/offer_search.htm?keywords=<kw>`；京东 `https://search.jd.com/Search?keyword=<kw>&enc=utf-8`；淘宝 `https://s.taobao.com/search?q=<kw>` |

## 通用搜索

| key | 名称 | 角色 | 模式 | 检索 URL 模板 |
|---|---|---|---|---|
| bing | 必应 | 定位官网/产品页 | http | `https://cn.bing.com/search?q=<kw>` |

## 禁用源（实测反爬/不可达，不硬碰）

ccgp.gov.cn（频繁访问拦截）、gsxt.gov.cn（521）、cx.cnca.cn（521）、okcis.cn（403）、联通采购（412）、百度爱采购（403）、慧聪（连接失败）、搜狗（加密页）。

## 脚本用法

```bash
python scripts/fetch.py search --source bing   --query "多链路聚合设备 厂家" --count 10
python scripts/fetch.py search --source suning --query "聚合路由器" --count 10
python scripts/fetch.py detail --url "http://www.cnqyt.cn/product-20070913592429827.aspx"
python scripts/verify_sources.py
```

注意：`http` 源解析规则随站点改版可能失效，失效时改用 browser 模式并在报告缺口里注明。
