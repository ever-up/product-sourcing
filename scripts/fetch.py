#!/usr/bin/env python3
"""product-sourcing 数据抓取 CLI（纯 Python 标准库，零第三方依赖）。

v1.1.0：修复 C1（必应降级、接入 360 搜索）、C3（URL 安全护栏）、
I1（pending 源验证路径）、I4（满足态强制证据）；补中标记录数据模型、
旧 API 兼容过滤参数、分发文档。
"""
import argparse
import hashlib
import ipaddress
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

VERSION = "1.1.0"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
CACHE_DIR = Path(os.environ.get("PS_CACHE_DIR",
                                Path.home() / ".product-sourcing" / "cache"))
CACHE_TTL = int(os.environ.get("PS_CACHE_TTL", "86400"))
MIN_INTERVAL = 1.0
MAX_BYTES = 5_000_000
ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_CTYPES = ("text/html", "application/xhtml+xml", "text/plain",
                  "application/xml", "text/xml", "application/rss+xml",
                  "application/atom+xml")
_last_hit = {}

EXIT_OK = 0
EXIT_NETWORK = 2
EXIT_UNVERIFIED = 3
EXIT_INPUT = 4
EXIT_MISMATCH = 5

SOURCES = {
    "so360": {"name": "360搜索", "role": "网页检索（厂家/产品/公告定位）", "mode": "http", "url": "https://www.so.com/", "domain": "so.com"},
    "suning": {"name": "苏宁易购", "role": "商品链接/价格(浏览器)", "mode": "http", "url": "https://search.suning.com/", "domain": "search.suning.com"},
    "bing": {"name": "必应搜索", "role": "浏览器兜底（国内版多词查询降级）", "mode": "pending", "url": "https://cn.bing.com/", "domain": "cn.bing.com"},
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
    "mic": {"name": "中国制造网", "role": "厂家/产品页", "mode": "pending", "url": "https://www.made-in-china.com/", "domain": "made-in-china.com"},
    "makepolo": {"name": "马可波罗", "role": "厂家/产品页", "mode": "pending", "url": "https://www.makepolo.com/", "domain": "makepolo.com"},
    "chinacn": {"name": "中国供应商", "role": "厂家/联系方式", "mode": "pending", "url": "https://www.china.cn/", "domain": "china.cn"},
    "ecommerce": {"name": "1688/京东/淘宝", "role": "商品/价格", "mode": "browser", "url": "https://www.1688.com/", "domain": "1688.com"},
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


def _is_private_host(host):
    host = (host or "").strip("[]").lower()
    if not host:
        return True
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_unspecified)
    except ValueError:
        return False


def check_url_allowed(url):
    p = urllib.parse.urlparse(url)
    if p.scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"仅允许 http/https 链接，已拒绝: {url[:80]}")
    if not p.hostname or _is_private_host(p.hostname):
        raise ValueError(f"拒绝访问内网/本机地址: {p.hostname}")
    return p


def http_get(url, timeout=20, retries=2):
    check_url_allowed(url)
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
                "Accept": ("text/html,application/xhtml+xml,application/xml;"
                           "q=0.9,*/*;q=0.8"),
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                check_url_allowed(resp.geturl())
                full_ctype = resp.headers.get("Content-Type", "")
                ctype = full_ctype.split(";")[0].strip().lower()
                if ctype and not any(ctype.startswith(a)
                                     for a in ALLOWED_CTYPES):
                    raise ValueError(
                        f"非网页内容（Content-Type: {ctype}），疑似 PDF/图片等"
                        f"附件，请用浏览器打开: {url[:80]}")
                raw = resp.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise ValueError(
                        f"响应超过 {MAX_BYTES // 1000000}MB 上限，已拒绝: {url[:80]}")
                m = re.search(r"charset=([\w-]+)", full_ctype)
                enc = m.group(1) if m else "utf-8"
                try:
                    text = raw.decode(enc, errors="replace")
                except LookupError:
                    text = raw.decode("utf-8", errors="replace")
            cache_store(url, text)
            return text
        except ValueError:
            raise
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"访问失败（网络错误）: {url[:80]}: {last_err}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_redirect(url, timeout=10):
    """把跳转链接（如 360 的 so.com/link?...）解析为最终 URL。"""
    check_url_allowed(url)
    throttle(urllib.parse.urlparse(url).netloc)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        opener.open(urllib.request.Request(
            url, headers={"User-Agent": UA}), timeout=timeout)
        return url
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location")
        if loc:
            final = urllib.parse.urljoin(url, loc)
            try:
                check_url_allowed(final)
                return final
            except ValueError:
                return url
        return url
    except Exception:  # noqa: BLE001
        return url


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


# ---------- 搜索引擎适配器 ----------

BING_RE = re.compile(
    r'<h2[^>]*><a[^>]*href="(http[^"]+)"[^>]*>([\s\S]{0,300}?)</a></h2>',
    re.I)


def parse_bing(html):
    """必应国内版对多词查询会降级为首词结果，保留解析仅供诊断/浏览器参考。"""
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


SO_LI_RE = re.compile(r'<li class="res-list"[\s\S]*?</li>', re.I)
SO_A_RE = re.compile(
    r'<h3[^>]*>[\s\S]{0,300}?<a[^>]*href="([^"]+)"[^>]*>([\s\S]{0,200}?)</a>',
    re.I)
SO_DESC_RE = re.compile(
    r'class="res-desc"[^>]*>([\s\S]{0,400}?)</(?:p|div|span)>', re.I)


def parse_so360(html):
    items = []
    for li in SO_LI_RE.finditer(html):
        block = li.group(0)
        a = SO_A_RE.search(block)
        if not a:
            continue
        title = strip_html(a.group(2))
        if not title:
            continue
        d = SO_DESC_RE.search(block)
        items.append({
            "source": "so360",
            "type": "web",
            "title": title,
            "url": a.group(1),
            "snippet": strip_html(d.group(1)) if d else "",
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


# ---------- 相关性与过滤（旧 API 语义兼容） ----------

_CJK_RUN = re.compile(r"[\u3400-\u9fff]+")
_LATIN = re.compile(r"[A-Za-z0-9.]{2,}")


def query_tokens(query):
    toks = set()
    for run in _CJK_RUN.findall(query):
        if len(run) == 1:
            toks.add(run)
        else:
            for i in range(len(run) - 1):
                toks.add(run[i:i + 2])
    for w in _LATIN.findall(query):
        toks.add(w.lower())
    return toks


def relevance(items, query):
    """结果为对象时：标题/摘要命中 ≥2 个不同查询词才算相关，返回相关占比。"""
    toks = query_tokens(query)
    if not items:
        return 0.0
    if not toks:
        return 1.0
    need = 1 if len(toks) == 1 else 2
    hit = 0
    for it in items:
        text = ((it.get("title") or "") + " " +
                (it.get("snippet") or "")).lower()
        if sum(1 for t in toks if t in text) >= need:
            hit += 1
    return hit / len(items)


MATCH_MODES = {"sm", "title", "brand", "fulltext", "caller", "winner",
               "winner_tender"}


def apply_filters(items, keywords=None, keyword_groups=None,
                  exclude_keywords=None, region=None):
    """旧 API（keyword_groups AND / exclude OR）语义的本地近似实现。

    当前 http 源只提供标题与摘要文本，sm/brand/caller/winner 等模式在招标
    适配器接入前一律按“标题+摘要”近似匹配。
    """
    kws = [k.strip() for k in (keywords or []) if k and k.strip()]
    excl = [k.strip() for k in (exclude_keywords or []) if k and k.strip()]
    groups = keyword_groups or []
    out = []
    for it in items:
        low = ((it.get("title") or "") + " " +
               (it.get("snippet") or "")).lower()
        if kws and not any(k.lower() in low for k in kws):
            continue
        if excl and any(k.lower() in low for k in excl):
            continue
        ok = True
        for g in groups:
            gk = [k.strip() for k in (g.get("keywords") or []) if k.strip()]
            if gk and not any(k.lower() in low for k in gk):
                ok = False
                break
        if not ok:
            continue
        if region and region.strip().lower() not in low:
            continue
        out.append(it)
    return out


def _dedupe(items):
    seen = set()
    out = []
    for it in items:
        key = (it.get("url") or "").strip().rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


# ---------- 检索命令 ----------

def _search_one(src, query, pages, resolve):
    if src == "so360":
        items = []
        for pn in range(max(1, pages)):
            url = "https://www.so.com/s?q=" + urllib.parse.quote(query)
            if pn:
                url += f"&pn={pn + 1}"
            items.extend(parse_so360(http_get(url)))
        if resolve:
            for it in items:
                it["url"] = resolve_redirect(it["url"])
        return items
    if src == "suning":
        url = "https://search.suning.com/" + urllib.parse.quote(query) + "/"
        return parse_suning(http_get(url))
    if src == "bing":
        raise ValueError("必应源需浏览器兜底（国内版对多词查询只返回首词结果）")
    if src in SOURCES:
        raise ValueError(f"源 {src} 未验证（mode={SOURCES[src]['mode']}），"
                         f"请改用 so360 或浏览器模式")
    raise ValueError(f"未知数据源: {src}")


def cmd_search(args):
    sources = (["so360"] if args.source == "all"
               else [s.strip() for s in args.source.split(",") if s.strip()])
    if args.match_mode:
        bad = [m for m in args.match_mode if m not in MATCH_MODES]
        if bad:
            raise ValueError(f"非法 match_mode: {bad}（可选: "
                             f"{sorted(MATCH_MODES)}）")
    groups = []
    for g in args.keyword_group or []:
        try:
            kws = json.loads(g)
        except json.JSONDecodeError:
            kws = [k.strip() for k in g.split(",") if k.strip()]
        if not isinstance(kws, list):
            raise ValueError("--keyword-group 需要 JSON 数组或逗号分隔词")
        groups.append({"keywords": kws})

    items, errors = [], []
    for src in sources:
        try:
            items.extend(_search_one(src, args.query, args.pages,
                                     args.resolve))
        except ValueError as e:
            errors.append({"source": src, "error": str(e)})
        except RuntimeError as e:
            errors.append({"source": src, "error": str(e)})
    items = apply_filters(
        items,
        keywords=None,
        keyword_groups=groups,
        exclude_keywords=[e.strip() for e in (args.exclude or "").split(",")
                          if e.strip()],
        region=args.region,
    )
    items = _dedupe(items)[: args.count]
    rel = relevance(items, args.query)
    result = {"items": items, "errors": errors,
              "relevance": round(rel, 2),
              "note": ("so/brand/caller/winner 等 match_mode 在招标适配器"
                       "接入前按标题+摘要近似")}
    if not items or (rel < 0.3 and not args.no_gate):
        result["warning"] = ("检索结果与查询不匹配（相关性 "
                             f"{round(rel, 2)}）：请改用浏览器打开目标站点"
                             "检索，或调整关键词")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return EXIT_MISMATCH
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return EXIT_OK


# ---------- 详情 ----------

TITLE_RE = re.compile(r"<title[^>]*>([\s\S]*?)</title>", re.I)


def extract_detail(html, url):
    tm = TITLE_RE.search(html)
    title = strip_html(tm.group(1)) if tm else ""
    text = strip_html(html)
    attachments = re.findall(
        r'href="([^"]+\.(?:pdf|doc|docx|xls|xlsx|zip|rar))"', html, re.I)
    return {"url": url, "title": title, "text_len": len(text),
            "attachments": attachments[:20],
            "text": text[:8000]}


def cmd_detail(args):
    html = http_get(args.url)
    print(json.dumps(extract_detail(html, args.url), ensure_ascii=False,
                     indent=2))
    return EXIT_OK


# ---------- 匹配与报告 ----------

VALID_STATUS = ["满足", "部分满足", "存疑", "未检索到"]
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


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
            if status in ("满足", "部分满足"):
                evidence = (cell.get("evidence") or "").strip()
                source = (cell.get("source") or "").strip()
                if not evidence:
                    raise ValueError(
                        f"状态「{status}」必须附证据（候选 {c.get('name')} / "
                        f"{p['id']}）")
                if not source.startswith(("http://", "https://")):
                    raise ValueError(
                        f"状态「{status}」的证据来源必须是 http(s) 链接"
                        f"（候选 {c.get('name')} / {p['id']}）")
            counts[status] += 1
            rows.append({"pid": p["id"], "text": p["text"], "status": status,
                         "evidence": cell.get("evidence", ""),
                         "source": cell.get("source", "")})
        records = []
        for r in c.get("bid_records") or []:
            url = (r.get("url") or "").strip()
            if url and not url.startswith(("http://", "https://")):
                raise ValueError(
                    f"中标记录链接必须是 http(s)（候选 {c.get('name')}）")
            d = (r.get("pub_date") or "").strip()
            if d and not _DATE_RE.fullmatch(d):
                raise ValueError(
                    f"中标记录日期需为 YYYY-MM-DD（候选 {c.get('name')}）")
            records.append({
                "title": r.get("title", ""), "pub_date": d,
                "purchaser": r.get("purchaser", ""),
                "winner": r.get("winner", ""), "brand": r.get("brand", ""),
                "model": r.get("model", ""), "amount": r.get("amount", ""),
                "unit_price": r.get("unit_price", ""), "url": url,
            })
        out["candidates"].append({
            "name": c.get("name", ""), "vendor": c.get("vendor", ""),
            "url": c.get("url", ""), "price": c.get("price", ""),
            "price_source": c.get("price_source", ""),
            "contacts": c.get("contacts", []), "bid_records": records,
            "counts": counts, "rows": rows})
    return out


def _esc(s):
    return str(s).replace("|", "\\|")


def render_matrix_md(m):
    lines = [f"### 参数匹配矩阵 — {m['product']}", ""]
    for c in m["candidates"]:
        lines.append(f"#### {c['name']}（{c['vendor']}）")
        lines.append("| 参数 | 状态 | 证据 | 来源 |")
        lines.append("|---|---|---|---|")
        for r in c["rows"]:
            lines.append(
                f"| {_esc(r['pid'])} {_esc(r['text'])} | {r['status']} | "
                f"{_esc(r['evidence']) or '-'} | {_esc(r['source']) or '-'} |")
        lines.append("")
    return "\n".join(lines)


def _render_bid_table(candidates):
    rows = []
    for c in candidates:
        rows.extend(c.get("bid_records") or [])
    if not rows:
        return ["- 未检索到结构化中标记录（禁止引用无来源数据）"]
    L = ["| 公告标题 | 日期 | 采购单位 | 中标单位 | 品牌 | 型号 | 金额/单价 | 来源链接 |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        money = " / ".join(x for x in (r.get("amount"),
                                       r.get("unit_price")) if x)
        L.append(f"| {_esc(r.get('title'))} | {r.get('pub_date') or '-'} "
                 f"| {_esc(r.get('purchaser')) or '-'} "
                 f"| {_esc(r.get('winner')) or '-'} "
                 f"| {_esc(r.get('brand')) or '-'} "
                 f"| {_esc(r.get('model')) or '-'} "
                 f"| {_esc(money) or '-'} | {r.get('url') or '-'} |")
    return L


def render_report(m, extra=None):
    extra = extra or {}
    L = [f"# {m['product']} — 产品寻源报告", "",
         "> 本报告仅汇总公开可检索信息；「未检索到」表示无公开证据，需人工向厂商确认。",
         ""]
    L += ["## 1. 检索摘要", "", extra.get("summary", "（未填写）"), ""]
    L += ["## 2. 中标记录证据", ""] + _render_bid_table(m["candidates"]) + [""]
    L += ["## 3. 候选产品对比", "",
          "| 候选 | 厂家 | 链接 | 满足 | 部分 | 存疑 | 未检索到 |",
          "|---|---|---|---|---|---|---|"]
    for c in m["candidates"]:
        L.append(f"| {_esc(c['name'])} | {_esc(c['vendor'])} | {c['url']} "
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


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def cmd_match(args):
    m = match_matrix(_load_json(args.spec), _load_json(args.candidates))
    print(json.dumps(m, ensure_ascii=False, indent=2) if args.json
          else render_matrix_md(m))
    return EXIT_OK


def cmd_report(args):
    m = _load_json(args.input)
    extra = _load_json(args.extra) if args.extra else {}
    print(render_report(m, extra))
    return EXIT_OK


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(prog="fetch.py",
                                 description="product-sourcing 数据抓取 CLI")
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("search", help="检索（支持多源聚合与旧 API 过滤语义）")
    ps.add_argument("--source", required=True,
                    help="so360 | suning | all（逗号分隔可多选）")
    ps.add_argument("--query", required=True)
    ps.add_argument("--count", type=int, default=10)
    ps.add_argument("--pages", type=int, default=1)
    ps.add_argument("--match-mode", action="append",
                    help="兼容旧 API：sm/title/brand/fulltext/caller/winner")
    ps.add_argument("--keyword-group", action="append",
                    help='AND 组，如 \'["5G","聚合"]\' 或 "5G,聚合"')
    ps.add_argument("--exclude", help="排除词，逗号分隔")
    ps.add_argument("--region", help="地区过滤（标题/摘要包含）")
    ps.add_argument("--resolve", action="store_true",
                    help="解析跳转链接为最终 URL（逐条请求，较慢）")
    ps.add_argument("--no-gate", action="store_true",
                    help="关闭相关性闸门")
    ps.set_defaults(func=cmd_search)

    pd = sub.add_parser("detail", help="详情抽取（仅 http/https 公网地址）")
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
    try:
        return args.func(args)
    except ValueError as e:
        print(f"错误：{e}", file=sys.stderr)
        return EXIT_INPUT
    except RuntimeError as e:
        print(f"错误：{e}。该网站暂时访问失败，请改用浏览器方式，"
              f"并在报告中标注该源不可用。", file=sys.stderr)
        return EXIT_NETWORK


if __name__ == "__main__":
    sys.exit(main())
