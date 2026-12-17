#!/usr/bin/env python3
"""product-sourcing 数据抓取 CLI（纯 Python 标准库，零第三方依赖）。"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

VERSION = "1.0.0"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
CACHE_DIR = Path(os.environ.get("PS_CACHE_DIR",
                                Path.home() / ".product-sourcing" / "cache"))
CACHE_TTL = 86400
MIN_INTERVAL = 1.0
_last_hit = {}

SOURCES = {
    "cebpubservice": {"name": "中国招标投标公共服务平台", "role": "工程/服务招标公告", "mode": "pending", "url": "http://www.cebpubservice.com/", "domain": "cebpubservice.com"},
    "jianyu": {"name": "剑鱼标讯", "role": "多源聚合", "mode": "pending", "url": "https://www.jianyu360.cn/", "domain": "jianyu360.cn"},
    "qianlima": {"name": "千里马招标网", "role": "招标/中标检索", "mode": "pending", "url": "https://www.qianlima.com/", "domain": "qianlima.com"},
    "bidcenter": {"name": "中国采招网", "role": "招标/中标检索", "mode": "pending", "url": "https://www.bidcenter.com.cn/", "domain": "bidcenter.com.cn"},
    "zcy": {"name": "政采云", "role": "多省政府采购", "mode": "browser", "url": "https://www.zcygov.cn/", "domain": "zcygov.cn"},
    "zj_gov": {"name": "浙江政府采购网", "role": "省级政府采购", "mode": "pending", "url": "https://zfcg.czt.zj.gov.cn/", "domain": "zfcg.czt.zj.gov.cn"},
    "js_gov": {"name": "江苏政府采购网", "role": "省级政府采购", "mode": "pending", "url": "http://www.ccgp-jiangsu.gov.cn/", "domain": "ccgp-jiangsu.gov.cn"},
    "gd_gov": {"name": "广东政府采购网", "role": "省级政府采购", "mode": "browser", "url": "https://gdgpo.czt.gd.gov.cn/", "domain": "gdgpo.czt.gd.gov.cn"},
    "ggzy": {"name": "全国公共资源交易平台", "role": "工程交易", "mode": "browser", "url": "https://www.ggzy.gov.cn/", "domain": "ggzy.gov.cn"},
    "plap": {"name": "军队采购网", "role": "军队采购", "mode": "pending", "url": "https://www.plap.mil.cn/", "domain": "plap.mil.cn"},
    "rail95306": {"name": "国铁采购平台", "role": "铁路采购", "mode": "pending", "url": "https://cg.95306.cn/", "domain": "cg.95306.cn"},
    "sgcc": {"name": "国家电网电子商务平台", "role": "电力采购", "mode": "browser", "url": "https://ecp.sgcc.com.cn/", "domain": "ecp.sgcc.com.cn"},
    "ct_ygcg": {"name": "中国电信阳光采购", "role": "电信采购", "mode": "browser", "url": "https://caigou.chinatelecom.com.cn/", "domain": "chinatelecom.com.cn"},
    "cmcc": {"name": "中国移动采购与招标", "role": "运营商采购", "mode": "browser", "url": "https://b2b.10086.cn/", "domain": "b2b.10086.cn"},
    "aiqicha": {"name": "爱企查", "role": "厂家工商/地址", "mode": "pending", "url": "https://aiqicha.baidu.com/", "domain": "aiqicha.baidu.com"},
    "suqi": {"name": "顺企网", "role": "企业联系方式", "mode": "pending", "url": "https://www.11467.com/", "domain": "11467.com"},
    "huangye88": {"name": "黄页88", "role": "企业联系方式", "mode": "pending", "url": "https://www.huangye88.com/", "domain": "huangye88.com"},
    "suning": {"name": "苏宁易购", "role": "商品链接/价格(浏览器)", "mode": "http", "url": "https://search.suning.com/", "domain": "search.suning.com"},
    "mic": {"name": "中国制造网", "role": "厂家/产品页", "mode": "pending", "url": "https://www.made-in-china.com/", "domain": "made-in-china.com"},
    "makepolo": {"name": "马可波罗", "role": "厂家/产品页", "mode": "pending", "url": "https://www.makepolo.com/", "domain": "makepolo.com"},
    "chinacn": {"name": "中国供应商", "role": "厂家/联系方式", "mode": "pending", "url": "https://www.china.cn/", "domain": "china.cn"},
    "ecommerce": {"name": "1688/京东/淘宝", "role": "商品/价格", "mode": "browser", "url": "https://www.1688.com/", "domain": "1688.com"},
    "bing": {"name": "必应搜索", "role": "定位官网/产品页", "mode": "http", "url": "https://cn.bing.com/", "domain": "cn.bing.com"},
}

DISABLED = {
    "ccgp": "脚本请求返回「频繁访问」拦截页，放弃脚本化",
    "gsxt": "521 反爬",
    "cnca": "521 反爬",
    "okcis": "403 拦截",
    "unicom": "412 反爬",
    "aicaigou": "403 安全验证",
    "hc360": "连接失败",
    "sogou": "加密页",
}


def throttle(domain, interval=None):
    interval = MIN_INTERVAL if interval is None else interval
    now = time.time()
    last = _last_hit.get(domain, 0)
    wait = last + interval - now
    if wait > 0:
        time.sleep(wait)
    _last_hit[domain] = time.time()


def _cache_path(url):
    h = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    return CACHE_DIR / f"{h}.txt"


def cache_load(url):
    p = _cache_path(url)
    if not p.exists():
        return None
    if time.time() - p.stat().st_mtime > CACHE_TTL:
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def cache_store(url, text):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _cache_path(url).write_text(text, encoding="utf-8")


def http_get(url, timeout=20, retries=2):
    domain = urllib.parse.urlparse(url).netloc
    cached = cache_load(url)
    if cached is not None:
        return cached
    last_err = None
    for attempt in range(retries + 1):
        throttle(domain)
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept-Language": "zh-CN,zh;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                m = re.search(r"charset=([\w-]+)", ctype)
                enc = m.group(1) if m else "utf-8"
                try:
                    text = raw.decode(enc, errors="replace")
                except LookupError:
                    text = raw.decode("utf-8", errors="replace")
            cache_store(url, text)
            return text
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"GET 失败: {url}: {last_err}")


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._skip_depth == 0:
            s = data.strip()
            if s:
                self.parts.append(s)


def strip_html(html):
    p = _TextExtractor()
    p.feed(html)
    return " ".join(p.parts)


BING_RE = re.compile(
    r'<h2[^>]*><a[^>]*href="(http[^"]+)"[^>]*>([\s\S]{0,300}?)</a></h2>',
    re.I)


def parse_bing(html):
    items = []
    for m in BING_RE.finditer(html):
        url, title = m.group(1), strip_html(m.group(2))
        if not title or "bing.com" in url:
            continue
        tail = html[m.end():m.end() + 600]
        pm = re.search(r"<p[^>]*>([\s\S]{0,300}?)</p>", tail, re.I)
        items.append({
            "source": "bing",
            "type": "web",
            "title": title,
            "url": url,
            "snippet": strip_html(pm.group(1)) if pm else "",
        })
    return items


SUNING_A_RE = re.compile(
    r'title-selling-point">\s*<a[\s\S]{0,900}?href="(//product\.suning\.com/[^"]+)"'
    r'[^>]*>([\s\S]{0,200}?)</a>', re.I)


def parse_suning(html):
    items = []
    for m in SUNING_A_RE.finditer(html):
        href = m.group(1)
        title = strip_html(m.group(2).split("<em")[0])
        ids = re.search(r"prdid':'(\d+)'", m.group(0))
        shop = re.search(r"shopid':'(\d+)'", m.group(0))
        items.append({
            "source": "suning",
            "type": "product",
            "title": title,
            "url": "https:" + href if href.startswith("//") else href,
            "shop_id": shop.group(1) if shop else "",
            "product_id": ids.group(1) if ids else "",
            "price": "",
            "price_note": "价格需浏览器获取",
        })
    return items


def cmd_search(args):
    query = args.query
    if args.source == "bing":
        url = ("https://cn.bing.com/search?q=" + urllib.parse.quote(query)
               + f"&count={args.count}")
        items = parse_bing(http_get(url))
    elif args.source == "suning":
        url = "https://search.suning.com/" + urllib.parse.quote(query) + "/"
        items = parse_suning(http_get(url))
    else:
        raise SystemExit(f"源 {args.source} 尚未通过验证，请改用 browser 模式或等待适配")
    print(json.dumps(items[: args.count], ensure_ascii=False, indent=2))
    return 0


TITLE_RE = re.compile(r"<title[^>]*>([\s\S]*?)</title>", re.I)


def extract_detail(html, url):
    tm = TITLE_RE.search(html)
    title = strip_html(tm.group(1)) if tm else ""
    text = strip_html(html)
    return {"url": url, "title": title, "text_len": len(text),
            "text": text[:8000]}


def cmd_detail(args):
    html = http_get(args.url)
    print(json.dumps(extract_detail(html, args.url), ensure_ascii=False,
                     indent=2))
    return 0


VALID_STATUS = ["满足", "部分满足", "存疑", "未检索到"]


def match_matrix(spec, candidates):
    params = spec.get("params", [])
    out = {"product": spec.get("product", ""), "valid_status": VALID_STATUS,
           "params": params, "candidates": []}
    for c in candidates:
        counts = {s: 0 for s in VALID_STATUS}
        rows = []
        for p in params:
            cell = (c.get("params") or {}).get(p["id"], {})
            status = cell.get("status", "未检索到")
            if status not in VALID_STATUS:
                raise ValueError(
                    f"非法状态 {status!r}（候选 {c.get('name')} / {p['id']}）")
            counts[status] += 1
            rows.append({"pid": p["id"], "text": p["text"], "status": status,
                         "evidence": cell.get("evidence", ""),
                         "source": cell.get("source", "")})
        out["candidates"].append({
            "name": c.get("name", ""), "vendor": c.get("vendor", ""),
            "url": c.get("url", ""), "price": c.get("price", ""),
            "price_source": c.get("price_source", ""),
            "contacts": c.get("contacts", []),
            "counts": counts, "rows": rows})
    return out


def render_matrix_md(m):
    lines = [f"## 参数匹配矩阵 — {m['product']}", ""]
    for c in m["candidates"]:
        lines.append(f"### {c['name']}（{c['vendor']}）")
        lines.append("| 参数 | 状态 | 证据 | 来源 |")
        lines.append("|---|---|---|---|")
        for r in c["rows"]:
            lines.append(
                f"| {r['pid']} {r['text']} | {r['status']} | "
                f"{r['evidence'] or '-'} | {r['source'] or '-'} |")
        lines.append("")
    return "\n".join(lines)


def cmd_match(args):
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    cands = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
    m = match_matrix(spec, cands)
    print(json.dumps(m, ensure_ascii=False, indent=2) if args.json
          else render_matrix_md(m))
    return 0


def render_report(m, extra=None):
    extra = extra or {}
    L = [f"# {m['product']} — 产品寻源报告", "",
         "> 本报告仅汇总公开可检索信息；「未检索到」表示无公开证据，需人工向厂商确认。",
         ""]
    L += ["## 1. 检索摘要", "", extra.get("summary", "（未填写）"), ""]
    L += ["## 2. 中标记录证据", ""]
    for c in m["candidates"]:
        if c.get("price"):
            L.append(f"- {c['name']}：{c['price']}"
                     f"（来源：{c.get('price_source') or '未标注'}）")
    L += ["", "## 3. 候选产品对比", "",
          "| 候选 | 厂家 | 链接 | 满足 | 部分 | 存疑 | 未检索到 |",
          "|---|---|---|---|---|---|---|"]
    for c in m["candidates"]:
        L.append(f"| {c['name']} | {c['vendor']} | {c['url']} "
                 f"| {c['counts']['满足']} | {c['counts']['部分满足']} "
                 f"| {c['counts']['存疑']} | {c['counts']['未检索到']} |")
    L += ["", "## 4. 首选/备选建议", "",
          extra.get("recommendation", "（由 agent 依据矩阵填写）"), ""]
    L += ["## 5. 参数逐条偏离表", "", render_matrix_md(m), ""]
    L += ["## 6. 价格与预算建议", ""]
    prices = [f"- {c['name']}：{c['price']}"
              f"（{c.get('price_source') or '未标注'}）"
              for c in m["candidates"] if c.get("price")]
    L += prices or ["- 未检索到有效价格证据（禁止引用无来源价格）"]
    L += ["", "## 7. 厂家联系方式", ""]
    for c in m["candidates"]:
        L.append(f"### {c['vendor'] or c['name']}")
        L.append(f"- 产品页：{c['url'] or '未检索到'}")
        if c["contacts"]:
            for ct in c["contacts"]:
                L.append(f"- {ct.get('kind', '联系方式')}：{ct.get('value', '')}"
                         f"（来源：{ct.get('source', '未标注')}）")
        else:
            L.append("- 联系方式：未检索到")
        L.append("")
    L += ["## 8. 数据缺口与下一步", ""]
    L += [f"- {g}" for g in extra.get("gaps", [])] or ["- （未填写）"]
    L.append("")
    return "\n".join(L)


def cmd_report(args):
    m = json.loads(Path(args.input).read_text(encoding="utf-8"))
    extra = {}
    if args.extra:
        extra = json.loads(Path(args.extra).read_text(encoding="utf-8"))
    print(render_report(m, extra))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch.py",
                                 description="product-sourcing 数据抓取 CLI")
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("search", help="检索")
    ps.add_argument("--source", required=True)
    ps.add_argument("--query", required=True)
    ps.add_argument("--count", type=int, default=10)
    ps.set_defaults(func=cmd_search)

    pd = sub.add_parser("detail", help="详情抽取")
    pd.add_argument("--url", required=True)
    pd.set_defaults(func=cmd_detail)

    pm = sub.add_parser("match", help="参数匹配矩阵")
    pm.add_argument("--spec", required=True)
    pm.add_argument("--candidates", required=True)
    pm.add_argument("--json", action="store_true")
    pm.set_defaults(func=cmd_match)

    pr = sub.add_parser("report", help="渲染报告")
    pr.add_argument("--input", required=True)
    pr.add_argument("--extra")
    pr.set_defaults(func=cmd_report)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
