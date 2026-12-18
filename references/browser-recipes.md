# 浏览器实测操作配方（2026-12-17 验证）

> 站点改版频繁，本文件是这类易失效细节的唯一存放处。SKILL.md 只保留索引，勿把配方抄回正文。
> 修改后请同步更新文末"最后验证日期"，并跑一次真实检索确认。

## 浙江政府采购网（省级采购，检索可用）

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

3. 结果提取：`[...document.querySelectorAll('a')].filter(a => a.href.includes('/site/detail'))`，标题即公告名；浙江政采详情页为 SPA，`fetch.py detail` 只能抽到骨架脚本（无正文），**正文用浏览器读 `innerText` 提取**（点击公告条目进入详情页后取 `document.querySelector('.detail').innerText` 或正文容器）。
4. 页面显示"暂无数据"＝该省确无命中（如"多链路聚合"在浙江 2026 年无记录），**不是技能失败**，按缺口记录后换源。

## 其它 browser 源

| 源 | 入口与操作 |
|---|---|
| 政采云 | 从 `https://www.zcygov.cn/` 首页导航进"采购公告"再检索。**其旧深链 URL 已失效（实测 404），勿使用** |
| 全国公共资源交易平台 | `https://www.ggzy.gov.cn/` 首页站内检索，JS 重，等渲染完成再取结果 |
| 广东政府采购网 | `https://gdgpo.czt.gd.gov.cn/`，SPA，需等待列表渲染 |
| 国家电网 / 电信 / 移动 | 见 sources.md 的入口表；均为 SPA，按站点自身检索框操作 |
| 1688 / 京东 / 淘宝 | 见 sources.md 的 URL 模板；反爬强，需登录的页面按"登录墙规则"处理，不作证据 |

## 通用注意

- 任何页面要求登录、验证码、付费，立刻停止：不绕过、不尝试破解，转其它源或列入缺口。
- 结果只取公开可访问的详情页链接；登录墙链接一律标 `public=false`。
- 站点结构变化导致配方失效时，先修本文件，再回 SKILL.md 确认索引仍在。

---

最后验证日期：2026-12-17（浙江政采实测可用；政采云旧深链确认 404）
