#!/usr/bin/env python3
"""product-sourcing 数据抓取 CLI（纯 Python 标准库，零第三方依赖）。

v1.1.0：修复 C1（必应降级、接入 360 搜索）、C3（URL 安全护栏）、
I1（pending 源验证路径）、I4（满足态强制证据）；补中标记录数据模型、
旧 API 兼容过滤参数、分发文档。
v1.3.3：偏离表新增可选的 gap「不符合点」列（6 列）；候选按「符合分」降序
排序并输出 score/compliance_ratio；报告端按符合分占比省略偏离项过多的候选；
报告末尾新增第 9 章「合理化寻源路径建议」（extra.sourcing_guide 可覆盖）。
"""
import argparse
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

VERSION = "1.3.3"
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
EXIT_INPUT = 4
EXIT_MISMATCH = 5
# 注：未设「源未验证」退出码——脚本不主动请求 pending/禁用源，此类源经
# _search_one 抛 ValueError 后被 cmd_search 归入 reason=unsupported，最终走
# 「无结果」分支返回 5。退出码清单与 SKILL.md 保持一致：0/2/4/5 四类。

# 检索相关性闸门阈值：结果标题/摘要命中查询词的比例低于此值，视为"相关性不匹配"，
# 在 source_status 中降级为 degraded 并追加 relevance_mismatch（只影响状态标注，不动参数判断）。
RELEVANCE_MIN = 0.3

SOURCES = {
    "so360": {"name": "360搜索", "role": "网页检索（厂家/产品/公告定位）", "mode": "http", "url": "https://www.so.com/", "domain": "so.com"},
    "suning": {"name": "苏宁易购", "role": "商品链接/价格(浏览器)", "mode": "http", "url": "https://search.suning.com/", "domain": "search.suning.com"},
    "cebpubservice": {"name": "中国招标投标公共服务平台", "role": "工程/服务招标公告", "mode": "pending", "url": "http://www.cebpubservice.com/", "domain": "cebpubservice.com"},
    "jianyu": {"name": "剑鱼标讯", "role": "多源聚合", "mode": "pending", "url": "https://www.jianyu360.cn/", "domain": "jianyu360.cn"},
    "qianlima": {"name": "千里马招标网", "role": "招标/中标检索", "mode": "pending", "url": "https://www.qianlima.com/", "domain": "qianlima.com"},
    "bidcenter": {"name": "中国采招网", "role": "招标/中标检索", "mode": "pending", "url": "https://www.bidcenter.com.cn/", "domain": "bidcenter.com.cn"},
    "zcy": {"name": "政采云", "role": "多省政府采购", "mode": "browser", "url": "https://www.zcygov.cn/", "domain": "zcygov.cn"},
    "zj_gov": {"name": "浙江政府采购网", "role": "省级政府采购（浏览器实测可用）", "mode": "browser", "url": "https://zfcg.czt.zj.gov.cn/", "domain": "zfcg.czt.zj.gov.cn"},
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
    "bing": "服务端对多词查询只返回首词（实测浏览器同样降级），不可用",
}

# 脚本层可直连的检索源优先级链（对应 references/source-priority.md 的 L1→L2）。
# `--source all` 展开为整条链，逐级走完、每级失败记 reason 再降级；
# L3/L4（WebSearch/浏览器/官网 detail）属 agent 层降级，脚本在 warning 中提示，不在本链内。
SCRIPT_SOURCE_CHAIN = ("so360", "suning")

LOGIN_WALLED_HOSTS = ("zhiliaobiaoxun.com",)
BID_WORDS = re.compile(r"(中标|招标|采购|成交|公告)")
DATE_RE = re.compile(r"(20\d{2})[年./-](\d{1,2})[月./-](\d{1,2})日?")


class SourceBlocked(ValueError):
    """数据源要求验证码/风控拦截。"""


class SourceCertError(ValueError):
    """SSL 证书校验失败。严禁绕过校验，应降级换源。

    kind 二分类：
    - cert_env    本地 CA 链缺失/信任库过期（环境问题，修 certifi / 系统 CA 即可）
    - cert_source 来源证书本身无效（自签名/过期/主机名不匹配，可信度受损）
    """
    cert = True

    def __init__(self, msg, kind="cert_env"):
        super().__init__(msg)
        self.kind = kind


class SourceContentError(RuntimeError):
    """源返回了不符合预期的内容（非网页 Content-Type、超过大小上限等）。

    属源返回异常/网络侧问题，不是「源未验证/不支持」；无需重试，分类为 network。
    """


def _is_cert_error(e):
    """判断异常是否为 SSL 证书校验失败（含被 URLError 包裹的情况）。"""
    def check(x):
        return isinstance(x, (ssl.SSLCertVerificationError, ssl.CertificateError))

    if check(e):
        return True
    reason = getattr(e, "reason", None)
    if check(reason):
        return True
    cause = e.__cause__ or e.__context__
    return check(cause)


def _cert_kind(e):
    """把证书校验失败细分为 cert_env / cert_source（仅靠异常链文本启发式判断）。

    判定优先级：
    - 自签名 / 过期 / 主机名(IP)不匹配 → cert_source（来源证书本身无效）
    - 无法获取本地颁发者 / 无法验证首证书 / 部分链 → cert_env（本地 CA 链缺失）
    - 其余（规则未命中）默认 cert_env：真实世界大站的 CERTIFICATE_VERIFY_FAILED
      多因本地信任库过期，修环境即可，不应轻易怀疑来源。
    """
    parts = []
    for obj in (e, getattr(e, "reason", None), e.__cause__, e.__context__):
        if obj is None:
            continue
        parts.append(str(obj))
        vm = getattr(obj, "verify_message", None)
        if vm:
            parts.append(str(vm))
    text = " ".join(parts).lower()
    if any(k in text for k in ("self-signed", "self signed", "expired",
                               "hostname mismatch", "ip address mismatch")):
        return "cert_source"
    if any(k in text for k in ("unable to get local issuer",
                               "unable to get issuer",
                               "unable to verify the first certificate",
                               "partial chain", "unable to certify")):
        return "cert_env"
    return "cert_env"


def detect_blocked(html, final_url=""):
    if final_url and "qcaptcha." in final_url:
        return True
    head = html[:6000]
    return ("访问异常" in head) or ("qcaptcha.so.com" in head)


def extract_item_date(*texts):
    for t in texts:
        m = DATE_RE.search(t or "")
        if m:
            y, mo, d = m.groups()
            try:
                return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
            except ValueError:
                continue
    return ""


def classify_item(it):
    """标注结果类型（bid/web）并从标题/摘要中抽取公告日期。"""
    text = it.get("title") or ""
    it["date"] = extract_item_date(text, it.get("snippet") or "")
    if BID_WORDS.search(text) or BID_WORDS.search(it.get("snippet") or ""):
        it["type"] = "bid"
    return it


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
    text = p.read_text(encoding="utf-8", errors="replace")
    if detect_blocked(text):
        p.unlink(missing_ok=True)  # 自愈：验证码/拦截页不入缓存
        return None
    return text


def cache_store(url, text):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _cache_path(url).write_text(text, encoding="utf-8")


def _ip_is_unsafe(ip):
    """判断单个 IP 地址是否命中内网/本机/回环/链路本地/保留/未指定/组播。"""
    return (ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_reserved or ip.is_unspecified or ip.is_multicast)


def _is_private_host(host):
    """仅对字面 IP 做判黑；域名交由 _resolve_public_ips 做 DNS 判黑。"""
    host = (host or "").strip("[]").lower()
    if not host:
        return True
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return _ip_is_unsafe(ip)


def _resolve_public_ips(host):
    """解析 host 的全部 IPv4/IPv6，DNS 判黑后返回去重公网 IP 列表。

    规则：
    - host 为字面 IP → 判 _ip_is_unsafe，命中即升 ValueError。
    - host 为域名（含 "127.0.0.1.nip.io" / "localtest.me" / "sslip.io" 等别名）
      → socket.getaddrinfo 拿到全部地址，任一解析到内网/回环/保留/组播即
      升 ValueError（封堵 DNS-rebinding）。
    - DNS 解析失败（无外网/无该域名）→ 保守拒绝，升 RuntimeError（归入
      network 类失败走降级路径），严禁解析失败就放行。
    """
    host = (host or "").strip("[]").lower()
    if not host:
        raise ValueError("拒绝访问内网/本机地址: （空地址）")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError(f"拒绝访问内网/本机地址: {host}")
    # 字面 IP 直接判黑，不进入 DNS 解析
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _ip_is_unsafe(ip):
            raise ValueError(f"拒绝访问内网/本机地址: {host}")
        return [host]
    # 域名 → 解析全部地址并逐个判黑
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, OSError) as e:
        raise RuntimeError(f"DNS 解析失败，无法验证目标地址: {host}") from e
    ips = []
    seen = set()
    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if _ip_is_unsafe(ip):
            raise ValueError(
                f"拒绝访问解析到内网/本机的地址: {host} -> {ip_str}")
        if ip_str not in seen:
            seen.add(ip_str)
            ips.append(ip_str)
    if not ips:
        raise RuntimeError(f"DNS 解析失败，无法验证目标地址: {host}")
    return ips


def check_url_allowed(url):
    """校验 scheme + hostname，并对域名/别名做 DNS 判黑（含 DNS-rebinding）。"""
    p = urllib.parse.urlparse(url)
    if p.scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"仅允许 http/https 链接，已拒绝: {url[:80]}")
    if not p.hostname:
        raise ValueError(f"拒绝访问内网/本机地址: {p.hostname}")
    _resolve_public_ips(p.hostname)
    return p


def _url_public_ips(url):
    """返回 url 解析出的合法公网 IP 列表（复用 scheme/hostname/DNS 判黑）。"""
    p = urllib.parse.urlparse(url)
    if p.scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"仅允许 http/https 链接，已拒绝: {url[:80]}")
    if not p.hostname:
        raise ValueError(f"拒绝访问内网/本机地址: {p.hostname}")
    return _resolve_public_ips(p.hostname)


class _PinnedConnectionMixin:
    """用已校验 IP 建连，禁止 http.client 二次解析域名（封 TOCTOU）。"""

    _pinned_ips = ()

    def _pinned_create_connection(self, address, timeout=None,
                                  source_address=None):
        del address  # 忽略默认传入的 (host, port)，改用已校验的固定 IP
        last = None
        for ip in self._pinned_ips:
            try:
                return socket.create_connection(
                    (ip, self.port), timeout or self.timeout, source_address)
            except OSError as e:
                last = e
        if last is not None:
            raise last
        raise OSError("连接失败：无可用的已校验地址")


class _PinnedHTTPConnection(_PinnedConnectionMixin, http.client.HTTPConnection):
    """TCP 直连已校验 IP，但保留原域名作为 Host 头。"""

    def __init__(self, host, port=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT,
                 ips=(), **kwargs):
        super().__init__(host, port, timeout=timeout, **kwargs)
        self._pinned_ips = tuple(ips)
        self._create_connection = self._pinned_create_connection


class _PinnedHTTPSConnection(_PinnedConnectionMixin,
                             http.client.HTTPSConnection):
    """TCP 直连已校验 IP，保留原域名作 TLS SNI 与证书校验域名。"""

    def __init__(self, host, port=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT,
                 ips=(), context=None, **kwargs):
        super().__init__(host, port, timeout=timeout, context=context, **kwargs)
        self._pinned_ips = tuple(ips)
        self._create_connection = self._pinned_create_connection


def _do_open_pinned(req, conn_class, **conn_kwargs):
    """复刻 AbstractHTTPHandler.do_open，但连接类固定使用 req._pin_ips 的 IP。"""
    host = req.host
    if not host:
        raise urllib.error.URLError("no host given")
    ips = getattr(req, "_pin_ips", None)
    if not ips:
        raise urllib.error.URLError("no pinned address for request")
    h = conn_class(host, timeout=req.timeout, ips=ips, **conn_kwargs)
    headers = dict(req.unredirected_hdrs)
    headers.update({k: v for k, v in req.headers.items() if k not in headers})
    headers["Connection"] = "close"
    headers = {name.title(): val for name, val in headers.items()}
    try:
        try:
            h.request(req.get_method(), req.selector, req.data, headers,
                      encode_chunked=req.has_header("Transfer-encoding"))
        except OSError as err:
            raise urllib.error.URLError(err)
        r = h.getresponse()
    except Exception:
        h.close()
        raise
    if h.sock:
        h.sock.close()
        h.sock = None
    r.url = req.get_full_url()
    r.msg = r.reason
    return r


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    """http 协议走已校验 IP 直连（复用同一批解析结果）。"""

    def http_open(self, req):
        return _do_open_pinned(req, _PinnedHTTPConnection)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    """https 协议走已校验 IP 直连，SNI/证书校验域名仍为原域名。"""

    def __init__(self, context=None):
        super().__init__(context=context)

    def https_open(self, req):
        return _do_open_pinned(
            req, _PinnedHTTPSConnection, context=self._context)


class _ValidatingRedirect(urllib.request.HTTPRedirectHandler):
    """逐跳校验重定向目标，封堵 SSRF 跳转 TOCTOU（含 DNS-rebinding）。

    默认 opener 会跟随重定向，内网/元数据地址的请求在校验之前就已发出。
    本 handler 在每次跳转前解析并判黑 newurl，并把解析出的合法 IP 挂到新
    Request 上供 _Pinned*Handler 直连，非法目标在发出请求前即被拒绝。
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            new_req._pin_ips = _url_public_ips(newurl)
        return new_req


def _should_use_proxy(hostname, scheme):
    """判断该请求是否应走后置代理（而非直连）。

    环境里若显式配置了 HTTP(S)_PROXY，且目标 hostname 不在 no_proxy 旁路清单，
    则返回 True。此时底层由代理代发，我们仍已在请求前完成目标域名的 DNS 判黑，
    不再自行 pin IP 直连（直连会绕过代理导致超时）。
    """
    try:
        proxies = urllib.request.getproxies()
    except Exception:  # noqa: BLE001
        return False
    proxy = proxies.get(scheme)
    if not proxy:
        return False
    return not urllib.request.proxy_bypass(hostname)


def http_get(url, timeout=20, retries=2, use_cache=True):
    base = urllib.parse.urlparse(url)
    check_url_allowed(url)
    # DNS 判黑 + 解析合法公网 IP（主防线：封内网直连与 DNS-rebinding 别名）
    pins = _url_public_ips(url)
    domain = base.netloc
    use_proxy = _should_use_proxy(base.hostname, base.scheme)
    if use_cache:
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
            if use_proxy:
                # 后置代理代发：仍逐跳校验重定向目标；不 pin IP（否则绕过代理）
                opener = urllib.request.build_opener(_ValidatingRedirect)
            else:
                # 直连：pin 已校验 IP，禁止二次解析（封 TOCTOU）
                req._pin_ips = pins
                opener = urllib.request.build_opener(
                    _PinnedHTTPHandler, _PinnedHTTPSHandler,
                    _ValidatingRedirect)
            with opener.open(req, timeout=timeout) as resp:
                check_url_allowed(resp.geturl())
                full_ctype = resp.headers.get("Content-Type", "")
                ctype = full_ctype.split(";")[0].strip().lower()
                if ctype and not any(ctype.startswith(a)
                                     for a in ALLOWED_CTYPES):
                    raise SourceContentError(
                        f"非网页内容（Content-Type: {ctype}），疑似 PDF/图片等"
                        f"附件，请用浏览器打开: {url[:80]}")
                raw = resp.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise SourceContentError(
                        f"响应超过 {MAX_BYTES // 1000000}MB 上限，已拒绝: {url[:80]}")
                m = re.search(r"charset=([\w-]+)", full_ctype)
                enc = m.group(1) if m else "utf-8"
                try:
                    text = raw.decode(enc, errors="replace")
                except LookupError:
                    text = raw.decode("utf-8", errors="replace")
                if detect_blocked(text, resp.geturl()):
                    raise SourceBlocked(
                        "源被要求验证码/风控拦截，请稍后重试或改用浏览器："
                        f"{url[:60]}")
            if use_cache:
                cache_store(url, text)
            return text
        except ValueError:
            raise
        except SourceContentError:
            # 内容类拒绝（非网页/超限）无需重试，直接交由调用方归类为 network
            raise
        except Exception as e:  # noqa: BLE001
            if _is_cert_error(e):
                kind = _cert_kind(e)
                raise SourceCertError(
                    "SSL 证书校验失败（严禁绕过校验，严禁 verify=False），"
                    f"已判定为 {kind}，请降级到 WebSearch 公开检索：{url[:80]}",
                    kind=kind) from e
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

def build_source_status(items, rel, blocked, errors, sources,
                        no_gate=False):
    """构造 source_status（源级可达性 + 相关性维度）。

    规则（见 references/source-priority.md）：
    - used 只记录"成功返回数据的源"；失败源一律进 reason，不混入 used。
    - 有结果但相关性过低（rel < RELEVANCE_MIN 且未 --no-gate）→ degraded，
      并追加 `relevance_mismatch`（只改状态标注，不改 items / 参数判断）。
    - 无任何结果 → unavailable。
    """
    failures = [e.get("reason") for e in errors if e.get("reason")]
    failed_sources = {e.get("source") for e in errors}
    success_sources = [s for s in sources if s not in failed_sources]
    relevance_mismatch = bool(items) and (rel < RELEVANCE_MIN) and not no_gate
    if relevance_mismatch:
        failures = failures + ["relevance_mismatch"]
    if items:
        status = "ok" if not (blocked or relevance_mismatch) else "degraded"
    else:
        status = "unavailable"
    return {"status": status,
            "used": success_sources,
            "reason": failures}


def _search_one(src, query, pages, resolve, use_cache=True):
    if src == "so360":
        items = []
        for pn in range(max(1, pages)):
            url = "https://www.so.com/s?q=" + urllib.parse.quote(query)
            if pn:
                url += f"&pn={pn + 1}"
            items.extend(parse_so360(http_get(url, use_cache=use_cache)))
        items = [classify_item(it) for it in items]
        if resolve:
            for it in items:
                it["url"] = resolve_redirect(it["url"])
        return items
    if src == "suning":
        url = "https://search.suning.com/" + urllib.parse.quote(query) + "/"
        return parse_suning(http_get(url, use_cache=use_cache))
    if src == "bing":
        raise ValueError("必应源不可用（服务端降级，浏览器同样失效），"
                         "请改用 so360 或浏览器打开目标站点")
    if src in SOURCES:
        raise ValueError(f"源 {src} 未验证（mode={SOURCES[src]['mode']}），"
                         f"请改用 so360 或浏览器模式")
    raise ValueError(f"未知数据源: {src}")


def _resolve_sources(source_arg):
    """把 --source 参数展开为脚本源列表。

    `all` → 完整脚本源优先级链（SCRIPT_SOURCE_CHAIN）；否则按逗号拆分为显式源。
    """
    if source_arg == "all":
        return list(SCRIPT_SOURCE_CHAIN)
    return [s.strip() for s in source_arg.split(",") if s.strip()]


def cmd_search(args):
    # --source all 展开为完整脚本源优先级链（so360 → suning），逐级走完、
    # 每级失败记 reason 再降级；不得只跑第一级就收工。
    # WebSearch/浏览器的 L3 降级由 agent 依据 warning / unavailable 执行（见 SKILL.md）。
    sources = _resolve_sources(args.source)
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
                                     args.resolve, use_cache=not args.no_cache))
        except SourceBlocked as e:
            errors.append({"source": src, "error": str(e),
                           "reason": f"{src}:blocked", "blocked": True})
        except SourceCertError as e:
            kind = getattr(e, "kind", "cert_env")
            errors.append({"source": src, "error": str(e),
                           "reason": f"{src}:{kind}"})
        except ValueError as e:
            errors.append({"source": src, "error": str(e),
                           "reason": f"{src}:unsupported"})
        except RuntimeError as e:
            errors.append({"source": src, "error": str(e),
                           "reason": f"{src}:network"})
    items = apply_filters(
        items,
        keywords=None,
        keyword_groups=groups,
        exclude_keywords=[e.strip() for e in (args.exclude or "").split(",")
                          if e.strip()],
        region=args.region,
    )
    if args.date_from or args.date_to:
        lo = args.date_from or "0000-00-00"
        hi = args.date_to or "9999-99-99"
        items = [it for it in items
                 if not it.get("date") or lo <= it["date"] <= hi]
    items = _dedupe(items)[: args.count]
    rel = relevance(items, args.query)
    blocked = any(e.get("blocked") for e in errors)
    source_status = build_source_status(
        items, rel, blocked, errors, sources, no_gate=args.no_gate)
    result = {"items": items, "errors": errors,
              "source_status": source_status,
              "relevance": round(rel, 2),
              "note": ("so/brand/caller/winner 等 match_mode 在招标适配器"
                       "接入前按标题+摘要近似；date 从标题/摘要抽取，"
                       "缺失日期的结果不过滤")}
    if blocked and items:
        # 部分源被风控但有其它源命中 → degraded，有产出，退出码应为成功
        result["warning"] = ("部分源被风控/不可达（source_status=degraded，"
                             "reason=blocked），尚有其它源命中；如需覆盖被风控"
                             "来源请降级到 WebSearch/浏览器（见 "
                             "references/source-priority.md 第 L3 级）继续")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return EXIT_OK
    if blocked:
        result["warning"] = ("主源被风控/不可达（source_status=unavailable，"
                             "reason=blocked）：请降级到 WebSearch/浏览器"
                             "（见 references/source-priority.md 第 L3 级）"
                             "继续，不要把空结果判为「无此产品」")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return EXIT_MISMATCH
    if not items or (rel < 0.3 and not args.no_gate):
        result["warning"] = ("检索结果与查询不匹配（相关性 "
                             f"{round(rel, 2)}）：请降级到 WebSearch/浏览器"
                             "检索，或调整关键词；源不可达不等于「无此产品」")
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
    try:
        html = http_get(args.url, use_cache=not args.no_cache)
    except SourceBlocked as e:
        # detail 命中验证码/风控同属「验证码/不匹配」语义，退出码 5（见 SKILL.md）
        print(json.dumps({"source_status": {"status": "unavailable",
                          "used": [], "reason": ["detail:blocked"]},
                          "error": str(e)}, ensure_ascii=False))
        print(f"错误：{e}", file=sys.stderr)
        return EXIT_MISMATCH
    out = extract_detail(html, args.url)
    out["source_status"] = {"status": "ok", "used": ["detail"],
                            "reason": []}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return EXIT_OK


# ---------- 匹配与报告 ----------

VALID_STATUS = ["满足", "部分满足", "存疑", "未检索到"]
# 四态 → 符合分权重：满足=2、部分满足=1、存疑/未检索到=0（均非正向证据）。
# 「满足」的边际优势明显（一个满足等价两个部分满足），避免多个半桶水错排到实打实满足之前。
STATUS_SCORE = {"满足": 2, "部分满足": 1, "存疑": 0, "未检索到": 0}
# 报告端省略阈值默认值：符合分占比低于此值时不再逐条展开偏离表（仅 report 生效）。
DEFAULT_OMIT_RATIO = 0.35
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _score_candidate(counts):
    """由四态计数计算符合分与符合分占比。

    counts: {"满足": n, "部分满足": n, "存疑": n, "未检索到": n}。
    符合分 = 满足×2 + 部分满足×1；占比 = 符合分 / (参数总数×2)，取值 [0,1]。
    参数总数的求法：counts 各状态之和（每个参数恰好落入一个状态）。
    """
    score = sum(STATUS_SCORE.get(s, 0) * n for s, n in counts.items())
    total = sum(counts.values())
    ratio = round(score / (2 * total), 4) if total else 0.0
    return score, ratio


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
                         "source": cell.get("source", ""),
                         "gap": (cell.get("gap") or "").strip()})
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
            host = urllib.parse.urlparse(url).netloc.lower() if url else ""
            public = not any(host.endswith(h) for h in LOGIN_WALLED_HOSTS)
            records.append({
                "title": r.get("title", ""), "pub_date": d,
                "purchaser": r.get("purchaser", ""),
                "winner": r.get("winner", ""), "brand": r.get("brand", ""),
                "model": r.get("model", ""), "amount": r.get("amount", ""),
                "unit_price": r.get("unit_price", ""), "url": url,
                "public": public,
            })
        score, ratio = _score_candidate(counts)
        out["candidates"].append({
            "name": c.get("name", ""), "vendor": c.get("vendor", ""),
            "url": c.get("url", ""), "price": c.get("price", ""),
            "price_source": c.get("price_source", ""),
            "contacts": c.get("contacts", []), "bid_records": records,
            "counts": counts, "score": score, "compliance_ratio": ratio,
            "rows": rows})
    # 候选按符合分降序（同分再按满足数、部分满足数降序，稳定保持原相对顺序）
    out["candidates"].sort(
        key=lambda c: (c["score"], c["counts"]["满足"], c["counts"]["部分满足"]),
        reverse=True)
    # 每个候选内的参数行按状态权重降序（得分高的参数靠前，未检索到沉底，稳定）
    for c in out["candidates"]:
        c["rows"].sort(key=lambda r: STATUS_SCORE.get(r["status"], 0),
                       reverse=True)
    return out


def _esc(s):
    return str(s).replace("|", "\\|")


def _bid_availability(status):
    """由四态推导「投标可用性」列（规则与 output-template.md 第 5 章一致）。"""
    mapping = {
        "满足": "可应答",
        "部分满足": "需厂商书面确认",
        "存疑": "需核验",
        "未检索到": "",
    }
    return mapping.get(status, "")


def render_matrix_md(m, omit_ratio=None):
    lines = [f"### 参数匹配矩阵 — {m['product']}", ""]
    for c in m["candidates"]:
        ratio = c.get("compliance_ratio")
        if ratio is None:
            # 手写 matrix.json 无 score/compliance_ratio 的防御分支：按 counts 重算
            _, ratio = _score_candidate(c.get("counts", {}))
        if omit_ratio is not None and ratio < omit_ratio:
            lines.append(f"#### {c['name']}（{c['vendor']}）")
            lines.append(f"> 该候选偏离项过多（符合分占比 "
                         f"{round(ratio * 100, 1)}%，低于阈值 "
                         f"{round(omit_ratio * 100, 1)}%），"
                         f"不再逐条展开偏离表。")
            lines.append("")
            continue
        lines.append(f"#### {c['name']}（{c['vendor']}）")
        lines.append("| 参数 | 状态 | 不符合点 | 投标可用性 | 证据 | 来源 |")
        lines.append("|---|---|---|---|---|---|")
        for r in c["rows"]:
            avail = _bid_availability(r["status"])
            lines.append(
                f"| {_esc(r['pid'])} {_esc(r['text'])} | {r['status']} "
                f"| {_esc(r.get('gap')) or '-'} | {avail or '-'} | "
                f"{_esc(r['evidence']) or '-'} | {_esc(r['source']) or '-'} |")
        lines.append("")
    return "\n".join(lines)


def _render_bid_table(candidates):
    rows = []
    for c in candidates:
        rows.extend(r for r in (c.get("bid_records") or [])
                    if r.get("public", True))
    if not rows:
        return ["- 未检索到可公开复现的结构化中标记录（禁止引用无来源数据或"
                "需登录页面）"]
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


def _top_brand(candidates):
    """统计公开中标记录里出现频次最高的品牌（只计 public=True）。

    返回频次最高的品牌名；无公开中标记录或无品牌时返回 None。
    """
    counts = {}
    for c in candidates:
        for r in c.get("bid_records") or []:
            if not r.get("public", True):
                continue
            brand = (r.get("brand") or "").strip()
            if brand:
                counts[brand] = counts.get(brand, 0) + 1
    if not counts:
        return None
    return max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]


def _render_sourcing_guide(m, extra):
    """第 9 章「合理化寻源路径建议」。

    extra["sourcing_guide"] 存在（string 或 string[]）时直接覆盖输出；
    否则按矩阵状态（最优候选、中标品牌、缺口参数）套固定模板自动生成。
    """
    if extra.get("sourcing_guide"):
        guide = extra["sourcing_guide"]
        items = guide if isinstance(guide, list) else [guide]
        return ["## 9. 合理化寻源路径建议", ""] + [str(g) for g in items] + [""]
    cands = m["candidates"]
    if not cands:
        return ["## 9. 合理化寻源路径建议", "",
                "（无候选，无法生成寻源建议）", ""]
    best = cands[0]
    product = m.get("product", "")
    best_name = best.get("name", "") or "未检索到"
    best_vendor = best.get("vendor", "") or "未检索到"
    top_brand = _top_brand(cands)
    brand_text = top_brand if top_brand else "（暂无公开中标品牌）"
    # 最优候选的 gap 参数：部分满足/存疑/未检索到 的前 3 条 text
    gap_params = []
    for r in best.get("rows", []):
        if r.get("status") in ("部分满足", "存疑", "未检索到"):
            gap_params.append(r.get("text", "").strip())
    gap_params = [t for t in gap_params if t]
    if gap_params:
        gap_text = "；".join(gap_params[:3])
        if len(gap_params) > 3:
            gap_text += " 等"
    else:
        gap_text = "无待核验参数"
    return ["## 9. 合理化寻源路径建议", "",
            f"- 更换关键词复核：围绕「{product}」及其别名/同类词重新检索，"
            f"补全未命中参数。",
            f"- 沿中标品牌反查：若存在公开中标记录，优先核验中标品牌"
            f"「{brand_text}」及其同系列型号。",
            f"- 卡点参数向厂商索证：向最优候选「{best_name}（{best_vendor}）」"
            f"索取第三方检测报告、逐条应答偏离表与授权书，重点覆盖："
            f"{gap_text}。",
            f"- 锁定授权代理：确认「{best_vendor}」的官方/授权代理渠道与供货资质"
            f"（参加政府采购需原厂授权）。",
            "- 数据缺口定向核验：对「未检索到」项单独定向检索或咨询厂商，"
            "不臆断、不编造。",
            ""]


def render_report(m, extra=None, omit_ratio=None):
    extra = extra or {}
    # omit_ratio 取值优先级：调用方传入 > extra["matrix"]["omit_ratio"] > 内置默认
    if omit_ratio is None:
        omit_ratio = (extra.get("matrix") or {}).get("omit_ratio")
    if omit_ratio is None:
        omit_ratio = DEFAULT_OMIT_RATIO
    L = [f"# {m['product']} — 产品寻源报告", "",
         "> 本报告仅汇总公开可检索信息；「未检索到」表示无公开证据，需人工向厂商确认。",
         ""]
    L += ["## 1. 检索摘要", "", extra.get("summary", "（未填写）"), ""]
    L += ["## 2. 中标记录证据", ""] + _render_bid_table(m["candidates"]) + [""]
    L += ["## 3. 候选产品对比", "",
          "| 候选 | 厂家 | 链接 | 符合分 | 满足 | 部分 | 存疑 | 未检索到 |",
          "|---|---|---|---|---|---|---|---|"]
    for c in m["candidates"]:
        # 满分 = 参数总数 × 2；纯增量字段手写 matrix 缺失时按 counts 防御性重算
        score = c.get("score")
        ratio = c.get("compliance_ratio")
        if score is None or ratio is None:
            score, ratio = _score_candidate(c.get("counts", {}))
        full = len(m.get("params", [])) * 2
        L.append(f"| {_esc(c['name'])} | {_esc(c['vendor'])} | {c['url']} "
                 f"| {score}/{full} | {c['counts']['满足']} "
                 f"| {c['counts']['部分满足']} | {c['counts']['存疑']} "
                 f"| {c['counts']['未检索到']} |")
    L += ["", "## 4. 首选/备选建议", "",
          extra.get("recommendation", "（由 agent 依据矩阵填写）"), ""]
    L += ["## 5. 参数逐条偏离表", "", render_matrix_md(m, omit_ratio), ""]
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
    hidden = [r for c in m["candidates"] for r in (c.get("bid_records") or [])
              if not r.get("public", True)]
    if hidden:
        L.append(f"- 另有 {len(hidden)} 条中标来源需登录、不可公开复现，"
                 f"未采用为证据（需人工核验或换公开来源）：")
        for r in hidden:
            L.append(f"  - {r.get('title') or '（无标题）'}：{r.get('url')}")
    L.append("")
    # 第 9 章：合理化寻源路径建议（报告末尾固定章节）
    L += _render_sourcing_guide(m, extra)
    return "\n".join(L)


def _load_json(path):
    p = Path(path)
    if not p.exists():
        raise ValueError(f"输入文件不存在: {path}")
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 解析失败（{path}）：{e}") from e


def cmd_match(args):
    m = match_matrix(_load_json(args.spec), _load_json(args.candidates))
    print(json.dumps(m, ensure_ascii=False, indent=2) if args.json
          else render_matrix_md(m))
    return EXIT_OK


def cmd_report(args):
    m = _load_json(args.input)
    extra = _load_json(args.extra) if args.extra else {}
    print(render_report(m, extra, omit_ratio=args.omit_ratio))
    return EXIT_OK


_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(万)?")


def parse_price(text):
    """'55000元/台'→55000；'5.5万'→55000；无法解析返回 None。"""
    if not text:
        return None
    m = _PRICE_RE.search(str(text).replace(",", ""))
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2) == "万":
        v *= 10000
    return v


def _median(vals):
    s = sorted(vals)
    n = len(s)
    if not n:
        return None
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def compute_stats(data):
    candidates = data.get("candidates", []) if isinstance(data, dict) else data
    brands, purchasers, winners, prices = {}, {}, {}, []
    total = 0
    for c in candidates:
        for r in c.get("bid_records") or []:
            public = r.get("public")
            if public is None:
                url = (r.get("url") or "").strip()
                host = urllib.parse.urlparse(url).netloc.lower() if url else ""
                public = not any(host.endswith(h)
                                 for h in LOGIN_WALLED_HOSTS)
            if not public:
                continue
            total += 1
            for key, bucket in (("brand", brands),
                                ("purchaser", purchasers),
                                ("winner", winners)):
                v = (r.get(key) or "").strip()
                if v:
                    bucket[v] = bucket.get(v, 0) + 1
            p = parse_price(r.get("unit_price") or r.get("amount"))
            if p:
                prices.append(p)
    top = lambda d: dict(sorted(d.items(), key=lambda kv: -kv[1])[:10])
    return {
        "bid_records": total,
        "brands": top(brands),
        "purchasers": top(purchasers),
        "winners": top(winners),
        "price": {"count": len(prices),
                  "min": min(prices) if prices else None,
                  "median": _median(prices),
                  "max": max(prices) if prices else None},
    }


def render_stats_md(s):
    L = [f"# 中标统计（样本 {s['bid_records']} 条）", ""]
    for title, key in (("Top 品牌", "brands"),
                       ("Top 采购单位", "purchasers"),
                       ("Top 中标单位", "winners")):
        L.append(f"## {title}")
        if s[key]:
            L += ["| 名称 | 次数 |", "|---|---|"]
            L += [f"| {_esc(k)} | {v} |" for k, v in s[key].items()]
        else:
            L.append("- 未检索到")
        L.append("")
    p = s["price"]
    L.append("## 单价区间（基于可解析的金额/单价字段）")
    if p["count"]:
        L.append(f"- 样本 {p['count']} 条：最低 {p['min']:.0f} 元，"
                 f"中位 {p['median']:.0f} 元，最高 {p['max']:.0f} 元")
    else:
        L.append("- 未检索到可解析的价格证据")
    L.append("")
    return "\n".join(L)


def cmd_stats(args):
    s = compute_stats(_load_json(args.input))
    print(json.dumps(s, ensure_ascii=False, indent=2) if args.json
          else render_stats_md(s))
    return EXIT_OK


def cmd_cache(args):
    files = list(CACHE_DIR.glob("*.txt")) if CACHE_DIR.exists() else []
    if args.clear:
        n = 0
        for f in files:
            f.unlink(missing_ok=True)
            n += 1
        print(f"已清除 {n} 个缓存文件（{CACHE_DIR}）")
        return EXIT_OK
    blocked = 0
    for f in files:
        try:
            if detect_blocked(f.read_text(encoding="utf-8", errors="replace")):
                blocked += 1
        except Exception:  # noqa: BLE001
            pass
    print(json.dumps({"files": len(files), "blocked_like": blocked,
                      "dir": str(CACHE_DIR)}, ensure_ascii=False))
    return EXIT_OK


# ---------- 参数矛盾/冲突/取严检测 ----------
# 规则见 references/param-conflict-rules.md。本模块只做机械检测：
# 1) 同参数重复不同值→取严；2) 数值范围交集空/预置互斥对→暂停并列冲突；
# 3) 单位/口径不一致→等价识别不误判；4) 硬性优先、软性降权；
# 5) 预置互斥对（重量/电池/屏幕、功耗/性能、尺寸/端口密度）。
# 前置依赖：只对 relevance=matched 的参数做判断；mismatch/未标注→「未核验」分支。

# 单位 → (字段, 换算到基准的因子)。基准：memory→GB、weight→kg、battery→Wh、
# screen→英寸、power→W、throughput→Gbps、ports→口。
# 注："ge" 是千兆网口速率，不是端口数单位，故不映射；端口密度由 _PORT_DENSITY_RE
# 专用处理，避免与内存的 "g"/"t" 单字母歧义。
_UNIT_FIELD = {
    # 内存（只保留多字母单位；删除单字母 "g"/"t" 映射，避免
    # 「5G/4G」网络制式、「2T2R」天线形态被误判为内存容量）
    "gb": ("memory", 1.0), "gib": ("memory", 1.0),
    "tb": ("memory", 1024.0), "tib": ("memory", 1024.0),
    "mb": ("memory", 1 / 1024), "mib": ("memory", 1 / 1024),
    # 重量
    "kg": ("weight", 1.0), "千克": ("weight", 1.0),
    "克": ("weight", 1 / 1000.0),
    # 电池（mAh 无法与 Wh 直接换算，记口径 battery_mah 与 battery 分离）
    "wh": ("battery", 1.0),
    "mah": ("battery_mah", 1.0),
    # 屏幕
    "英寸": ("screen", 1.0), "寸": ("screen", 1.0),
    "吋": ("screen", 1.0), "inch": ("screen", 1.0),
    # 功率
    "w": ("power", 1.0), "kw": ("power", 1000.0),
    # 吞吐（统一到 Gbps）
    "gbps": ("throughput", 1.0), "mbps": ("throughput", 0.001),
    "bps": ("throughput", 1e-9),
    # 端口
    "口": ("ports", 1.0), "路": ("ports", 1.0),
}
# 字段方向：lower=值越大越严格(≥)，upper=值越小越严格(≤)，用于取严与默认操作符
_FIELD_DIRECTION = {
    "memory": "lower", "throughput": "lower", "ports": "lower",
    "battery": "lower", "screen": "lower",
    "weight": "upper", "power": "upper", "battery_mah": "lower",
}
# 标量字段：同一 field 出现多个不同值才可取严。ports/throughput 是多端口组向量
# （如 “48×10GE + 6×40GE”），属不同端口组，不参与同参数取严，只用于互斥判断。
_SCALAR_FIELDS = {"memory", "weight", "battery", "battery_mah",
                  "screen", "power"}
# 建议优先级/取严建议里展示用的规范单位（统一大小写，避免输出 256gb 这类瑕疵）
_FIELD_DISPLAY_UNIT = {
    "memory": "GB", "weight": "kg", "battery": "Wh",
    "battery_mah": "mAh", "screen": "英寸", "power": "W",
    "throughput": "Gbps", "ports": "口", "size_u": "U",
}

_SPEC_NUM_RE = re.compile(
    r"(?P<op>≥|≤|>=|<=|>|<|=)?"
    r"\s*(?P<num>\d+(?:\.\d+)?)"
    r"\s*(?P<unit>[A-Za-zμΩ%°]{1,6}|英寸|寸|吋|千克|克|口|路)?")
_PORT_DENSITY_RE = re.compile(
    r"(?P<n>\d+)\s*[×xX*]\s*(?P<sp>\d+(?:\.\d+)?)\s*(?P<u>GE|G|Gbps|Mbps)?")
_UPLINK_RE = re.compile(
    r"(?P<s>\d+(?:\.\d+)?)\s*G(?!B|E)(?:bps)?"
    r"\s*(?:上行|上联|uplink|Uplink)")
_SIZE_RE = re.compile(
    r"(?P<n>\d+(?:\.\d+)?)\s*(?P<u>U|u|mm|毫米|cm|厘米)\b")

# 预置互斥对判定阈值（可调，工程经验值，见 param-conflict-rules.md 第五节）
_IMPOSSIBLE_WEIGHT_MAX_KG = 2.0
_IMPOSSIBLE_BATTERY_MIN_WH = 80.0
_IMPOSSIBLE_SCREEN_MIN_INCH = 15.0
_LOW_POWER_MAX_W = 200.0
_HIGH_PERF_MIN_GBPS = 200.0
_HIGH_DENSITY_MIN_PORTS = 48
_COMPACT_SIZE_U = 1.0  # ≤1U 视为紧凑尺寸


def _parse_constraints(text):
    """从参数文本抽取数值约束列表。

    返回 [{"field":..., "op":'ge'|'le'|'gt'|'lt'|'eq'|None,
           "value":..., "raw":..., "unit":...}]。
    仅识别可映射到已知字段的数值；其余忽略（不参与判断）。
    """
    text = (text or "").strip()
    out = []
    # 端口密度 “48×10GE”
    for m in _PORT_DENSITY_RE.finditer(text):
        n = int(m.group("n"))
        sp = float(m.group("sp"))
        u = (m.group("u") or "GE").upper()
        # 端口数计入 ports，总容量计入 throughput（统一到 Gbps）
        out.append({"field": "ports", "op": "ge", "value": float(n),
                    "raw": m.group(0), "unit": "口"})
        if u in ("G", "GBPS", "GE"):
            out.append({"field": "throughput", "op": "ge",
                        "value": n * sp, "raw": m.group(0), "unit": "Gbps"})
        elif u == "MBPS":
            out.append({"field": "throughput", "op": "ge",
                        "value": n * sp / 1000.0,
                        "raw": m.group(0), "unit": "Gbps"})
    # 上行/裸 G：仅匹配带“上行/上联”形态
    for m in _UPLINK_RE.finditer(text):
        s = float(m.group("s"))
        out.append({"field": "throughput", "op": "ge", "value": s,
                    "raw": m.group(0), "unit": "Gbps"})
    # 尺寸（≤1U / 19 英寸 / mm 等）
    for m in _SIZE_RE.finditer(text):
        n = float(m.group("n"))
        unit = (m.group("u") or "").lower()
        # 统一到机架单位 U：1U≈44.45mm；19 英寸宽不参与高度互斥
        if unit in ("u",):
            val = n
        elif unit in ("mm", "毫米"):
            val = n / 44.45
        elif unit in ("cm", "厘米"):
            val = (n * 10) / 44.45
        else:
            continue
        out.append({"field": "size_u", "op": "le", "value": val,
                    "raw": m.group(0), "unit": "U"})
    # 通用数值+单位
    for m in _SPEC_NUM_RE.finditer(text):
        unit = (m.group("unit") or "").lower().strip()
        if not unit:
            continue
        entry = _UNIT_FIELD.get(unit)
        if entry is None:
            continue
        field, factor = entry
        value = float(m.group("num")) * factor
        op_raw = m.group("op")
        if op_raw:
            op = {"≥": "ge", ">=": "ge", ">": "gt", "≤": "le",
                  "<=": "le", "<": "lt", "=": "eq"}[op_raw]
        else:
            op = "ge" if _FIELD_DIRECTION.get(field) == "lower" else "le"
        out.append({"field": field, "op": op, "value": value,
                    "raw": m.group(0), "unit": unit})
    return out


def _take_strict(field, constraints):
    """同字段同方向(op)重复不同值→取严；跨方向(ge+le)识别为合法区间，不取严。

    返回 (kept_value, note) 表示应取严；返回 (None, None) 表示无需动作。
    仅处理标量字段（调用方已按 _SCALAR_FIELDS 过滤）。

    规则：
    - 下界组（op=ge/gt）内出现多个不同值 → 取 max（越大越严格）。
    - 上界组（op=le/lt）内出现多个不同值 → 取 min（越小越严格）。
    - ge/gt 与 le/lt 混排（或单个方向只有单一值）→ 合法取值区间，不标冲突。
    """
    if field not in _FIELD_DIRECTION:
        return None, None

    def by_op(ops):
        return [c["value"] for c in constraints if c["op"] in ops]

    lower_vals = by_op(("ge", "gt"))
    upper_vals = by_op(("le", "lt"))

    # 下界：多个不同下界 → 取最大的（更严格）
    if len(set(lower_vals)) > 1:
        return max(lower_vals), "已按更严值处理，请确认"
    # 上界：多个不同上界 → 取最小的（更严格）
    if len(set(upper_vals)) > 1:
        return min(upper_vals), "已按更严值处理，请确认"
    return None, None


def detect_param_conflicts(spec, default_relevance="unverified"):
    """检测 spec 参数之间的矛盾/冲突。只对 relevance=matched 的参数判断。

    输入 spec：{"product":..., "params":[{"id","text","relevance"?},...]}。
    返回 {"conflicts":[...], "unverified":[...], "suggested_priority":[...],
          "pause_for_confirmation":bool}。
    """
    params = spec.get("params", []) if isinstance(spec, dict) else spec
    matched = []       # (param, [constraints])
    unverified = []    # relevance=mismatch 或未标注的 param
    for p in params:
        id_ = p.get("id", "")
        text = p.get("text", "")
        rel = (p.get("relevance") or default_relevance)
        cons = _parse_constraints(text)
        if rel == "matched":
            matched.append((p, cons))
        else:
            unverified.append({"id": id_, "text": text, "relevance": rel,
                               "constraints": cons})

    conflicts = []
    suggested = []

    # 1) 按字段分组（仅 matched）
    by_field = {}
    for p, cons in matched:
        for c in cons:
            by_field.setdefault(c["field"], []).append((p, c))

    # 2) 同字段重复→取严（仅标量字段；ports/throughput 属多端口组向量，不取严）
    for field, pairs in by_field.items():
        if field not in _SCALAR_FIELDS:
            continue
        cons = [c for _, c in pairs]
        kept, note = _take_strict(field, cons)
        if kept is not None:
            raws = sorted({c["raw"] for _, c in pairs})
            conflicts.append({
                "field": field, "kind": "duplicate_take_strict",
                "values": raws, "action": "take_strict", "note": note})
            unit = _FIELD_DISPLAY_UNIT.get(field, pairs[0][1]["unit"])
            suggested.append(f"{field} 取更严值 {kept:g}{unit}")
        else:
            # ge 下界 > le 上界 → 区间交集为空，属真正的数值冲突
            lower = [c["value"] for c in cons if c["op"] in ("ge", "gt")]
            upper = [c["value"] for c in cons if c["op"] in ("le", "lt")]
            if lower and upper and max(lower) > min(upper):
                raws = sorted({c["raw"] for _, c in pairs})
                conflicts.append({
                    "field": field, "kind": "range_conflict",
                    "values": raws, "action": "pause",
                    "note": "数值范围交集为空，请确认优先级"})
                suggested.append(f"{field} 范围冲突，请确认优先级")

    # 3) 预置互斥对：重量 vs 电池 vs 屏幕（不可能三角）
    w = [c for _, c in by_field.get("weight", [])]
    b = [c for _, c in by_field.get("battery", [])]
    s = [c for _, c in by_field.get("screen", [])]
    w_hi = min((c["value"] for c in w if c["op"] in ("le", "lt")),
               default=None)
    b_lo = max((c["value"] for c in b if c["op"] in ("ge", "gt")),
               default=None)
    s_lo = max((c["value"] for c in s if c["op"] in ("ge", "gt")),
               default=None)
    if (w_hi is not None and b_lo is not None and s_lo is not None
            and w_hi <= _IMPOSSIBLE_WEIGHT_MAX_KG
            and b_lo >= _IMPOSSIBLE_BATTERY_MIN_WH
            and s_lo >= _IMPOSSIBLE_SCREEN_MIN_INCH):
        conflicts.append({
            "field": "weight/battery/screen", "kind": "mutual_exclusion",
            "values": [f"重量≤{w_hi:g}kg",
                       f"电池≥{b_lo:g}Wh", f"屏幕≥{s_lo:g}英寸"],
            "action": "pause", "note": "物理互斥（不可能三角），请确认优先级"})
        suggested.append("先确认重量/电池/屏幕三者优先级，不得自行折中")

    # 4) 预置互斥对：功耗 vs 性能档位
    pwr = [c for _, c in by_field.get("power", [])]
    pwr_hi = min((c["value"] for c in pwr if c["op"] in ("le", "lt")),
                 default=None)
    thr = [c["value"] for _, c in by_field.get("throughput", [])]
    ports = [c["value"] for _, c in by_field.get("ports", [])]
    thr_max = max(thr) if thr else 0.0
    port_max = max(ports) if ports else 0
    if (pwr_hi is not None and pwr_hi <= _LOW_POWER_MAX_W
            and (thr_max >= _HIGH_PERF_MIN_GBPS
                 or port_max >= _HIGH_DENSITY_MIN_PORTS)):
        conflicts.append({
            "field": "power/performance", "kind": "mutual_exclusion",
            "values": [f"功耗≤{pwr_hi:g}W",
                       f"吞吐峰值约{thr_max:g}Gbps/端口峰值{port_max:g}口"],
            "action": "pause", "note": "低功耗与高性能档位互斥，请确认优先级"})
        suggested.append("确认功耗与性能档位优先级，不得自行折中")

    # 5) 预置互斥对：尺寸 vs 端口密度
    sizes = [c["value"] for _, c in by_field.get("size_u", [])]
    size_min = min(sizes) if sizes else None
    port_density = [c["value"] for _, c in by_field.get("ports", [])]
    pd_max = max(port_density) if port_density else 0
    if (size_min is not None and size_min <= _COMPACT_SIZE_U
            and pd_max >= _HIGH_DENSITY_MIN_PORTS):
        conflicts.append({
            "field": "size/port_density", "kind": "mutual_exclusion",
            "values": [f"尺寸≤{size_min:g}U", f"端口密度≥{pd_max:g}口"],
            "action": "pause", "note": "紧凑尺寸与高端口密度互斥，请确认优先级"})
        suggested.append("确认尺寸与端口密度优先级，不得自行折中")

    # 5) 单位等价：不误判（说明性输出，不计入 conflicts）
    # 已在 _canonical 归一化时统一到相同基准，数值相同即等价，天然不冲突。

    pause = any(c["action"] == "pause" for c in conflicts) or \
        any(c["kind"] in ("duplicate_take_strict", "range_conflict")
            for c in conflicts)
    product = spec.get("product", "") if isinstance(spec, dict) else ""
    return {
        "product": product,
        "conflicts": conflicts,
        "unverified": unverified,
        "suggested_priority": suggested,
        "pause_for_confirmation": bool(pause),
    }


def _esc2(s):
    return str(s).replace("|", "\\|")


def render_conflicts_md(conf):
    L = [f"# 参数冲突清单 — {conf.get('product', '')}", ""]
    if not conf.get("conflicts"):
        L.append("- 未检测到参数矛盾/冲突。")
    else:
        L.append("| 字段 | 类型 | 原始值 | 处理 | 说明 |")
        L.append("|---|---|---|---|---|")
        for c in conf["conflicts"]:
            L.append(f"| {_esc2(c['field'])} | {c['kind']} "
                     f"| {'；'.join(_esc2(v) for v in c['values'])} "
                     f"| {c['action']} | {_esc2(c['note'])} |")
    L.append("")
    if conf.get("unverified"):
        L.append("## 未核验（relevance=mismatch 或未标注，不参与取严/互斥）")
        for u in conf["unverified"]:
            L.append(f"- {_esc2(u.get('id'))} {_esc2(u.get('text'))}"
                     f"（relevance={u.get('relevance')}）")
        L.append("")
    if conf.get("suggested_priority"):
        L.append("## 建议优先级")
        for s in conf["suggested_priority"]:
            L.append(f"- {s}")
        L.append("")
    L.append(f"## 暂停确认：{'是' if conf.get('pause_for_confirmation') else '否'}")
    L.append("")
    if conf.get("pause_for_confirmation"):
        L.append("> 检测到矛盾/冲突，**已暂停**。请确认优先级后，再继续生成偏离表；"
                 "**不得自行选定一个值继续。**")
    return "\n".join(L)


def cmd_conflict(args):
    spec = _load_json(args.spec)
    conf = detect_param_conflicts(spec, default_relevance=args.default_relevance)
    print(json.dumps(conf, ensure_ascii=False, indent=2) if args.json
          else render_conflicts_md(conf))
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
    ps.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD",
                    help="起始日期（基于标题/摘要抽取的公告日期）")
    ps.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD",
                    help="截止日期")
    ps.add_argument("--no-cache", action="store_true", help="跳过本地缓存")
    ps.set_defaults(func=cmd_search)

    pd = sub.add_parser("detail", help="详情抽取（仅 http/https 公网地址）")
    pd.add_argument("--url", required=True)
    pd.add_argument("--no-cache", action="store_true")
    pd.set_defaults(func=cmd_detail)

    pm = sub.add_parser("match", help="参数匹配矩阵")
    pm.add_argument("--spec", required=True)
    pm.add_argument("--candidates", required=True)
    pm.add_argument("--json", action="store_true")
    pm.set_defaults(func=cmd_match)

    pcf = sub.add_parser("conflict", help="参数矛盾/冲突/取严检测"
                         "（见 references/param-conflict-rules.md）")
    pcf.add_argument("--spec", required=True)
    pcf.add_argument("--json", action="store_true")
    pcf.add_argument("--default-relevance", default="unverified",
                     help="未标注 relevance 的参数默认取值"
                          "（matched|mismatch|unverified，默认 unverified）")
    pcf.set_defaults(func=cmd_conflict)

    pr = sub.add_parser("report", help="渲染报告")
    pr.add_argument("--input", required=True)
    pr.add_argument("--extra")
    pr.add_argument("--omit-ratio", type=float, default=None,
                    help="省略阈值：符合分占比低于该值时不再逐条展开偏离表"
                         "（缺省取 extra.matrix.omit_ratio，再缺省 0.35）")
    pr.set_defaults(func=cmd_report)

    pst = sub.add_parser("stats", help="中标统计（品牌/采购单位/中标单位/单价区间）")
    pst.add_argument("--input", required=True,
                     help="candidates.json 或 match 输出的 matrix.json")
    pst.add_argument("--json", action="store_true")
    pst.set_defaults(func=cmd_stats)

    pc = sub.add_parser("cache", help="缓存检查/清理")
    pc.add_argument("--clear", action="store_true")
    pc.set_defaults(func=cmd_cache)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except SourceCertError as e:
        # 证书异常 = 不可信（或本地 CA 链缺失），降级换源，不静默跳过
        kind = getattr(e, "kind", "cert_env")
        print(f"错误：{e}。", file=sys.stderr)
        print(json.dumps({"source_status": {"status": "unavailable",
                          "used": [], "reason": [f"detail:{kind}"]}},
                         ensure_ascii=False), file=sys.stdout)
        return EXIT_NETWORK
    except ValueError as e:
        print(f"错误：{e}", file=sys.stderr)
        return EXIT_INPUT
    except RuntimeError as e:
        print(f"错误：{e}。该网站暂时访问失败，请改用浏览器方式，"
              f"并在报告中标注该源不可用。", file=sys.stderr)
        return EXIT_NETWORK


if __name__ == "__main__":
    sys.exit(main())
