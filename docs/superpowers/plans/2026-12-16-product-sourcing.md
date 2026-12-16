# product-sourcing 技能实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 tender-search 重构为免费、零依赖、可分发的 product-sourcing 技能：输入产品名+参数 → 查历史中标记录 → 反查厂家 → 参数对比 → 输出链接/厂家/价格/联系方式/证据。

**Architecture:** agent（SKILL.md 工作流）负责编排与浏览器兜底；`scripts/fetch.py` 一个纯标准库 CLI 负责 HTTP 源检索、详情抽取、参数匹配与报告渲染；`references/` 提供源注册表与报告模板；未验证源一律标注 browser/off，不硬碰反爬。

**Tech Stack:** Python 3.8+ 标准库（urllib/html.parser/json/hashlib），unittest 测试，PowerShell/zip 打包。

**Spec:** `docs/superpowers/specs/2026-12-16-product-sourcing-design.md`

## Global Constraints

- 纯 Python 标准库，零第三方依赖；单文件 CLI `scripts/fetch.py`。
- 同域请求间隔 ≥ 1 秒；HTTP 重试 2 次；缓存 TTL 24h（`~/.product-sourcing/cache`，可用环境变量 `PS_CACHE_DIR` 覆盖）。
- 不绕过登录/验证码/付费墙；不存 Cookie；只访问公开页面。
- 报告强制区分「检索到的证据」与「推断」；价格/联系方式/参数证据必须带来源 URL。
- 未验证的源禁止标记为 http 可用；模式取值仅限 `http` / `browser` / `off` / `pending`。
- 技能名 `product-sourcing`，版本 1.0.0；中文 SKILL.md；最终打包 zip 供 Qoder 安装。

---

### Task 1: 项目骨架 + HTTP 核心（限速/缓存/重试/HTML 工具）

**Files:**
- Create: `scripts/fetch.py`
- Create: `tests/test_core.py`
- Create: `tests/fixtures/.gitkeep`

**Interfaces:**
- Produces: `http_get(url, timeout=20, retries=2) -> str`；`throttle(domain) -> None`；`cache_load(url) -> str|None`；`cache_store(url, text) -> None`；`strip_html(html) -> str`；`SOURCES: dict`（23 源注册表，见 Task 7）；`main(argv=None) -> int`（argparse 入口）。

- [ ] **Step 1: 写失败测试** `tests/test_core.py`

```python
import os, sys, time, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch

class TestCore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        fetch.CACHE_DIR = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_cache_roundtrip(self):
        fetch.cache_store("https://example.com/a", "HELLO")
        self.assertEqual(fetch.cache_load("https://example.com/a"), "HELLO")

    def test_cache_miss_returns_none(self):
        self.assertIsNone(fetch.cache_load("https://example.com/none"))

    def test_throttle_enforces_interval(self):
        fetch._last_hit.clear()
        calls = []
        fetch.throttle("x.test", interval=0.2)
        calls.append(time.time())
        fetch.throttle("x.test", interval=0.2)
        calls.append(time.time())
        self.assertGreaterEqual(calls[1] - calls[0], 0.19)

    def test_strip_html(self):
        html = "<div><p>你好</p><script>bad()</script><style>.a{}</style></div>"
        self.assertEqual(fetch.strip_html(html), "你好")

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 运行确认失败**

Run: `cd product-sourcing && python -m unittest tests.test_core -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'fetch'` 或属性缺失）

- [ ] **Step 3: 实现 `scripts/fetch.py` 骨架**

```python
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

def throttle(domain, interval=MIN_INTERVAL):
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
                # 常见中文站点为 utf-8/gbk，优先按响应头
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

def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch.py",
                                 description="product-sourcing 数据抓取 CLI")
    ap.add_argument("--version", action="version", version=VERSION)
    ap.parse_args(argv)
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd product-sourcing && python -m unittest tests.test_core -v`
Expected: 4 tests PASS

- [ ] **Step 5: 提交**

```bash
git add scripts/fetch.py tests/test_core.py tests/fixtures/.gitkeep
git commit -m "feat: fetch core (http/ratelimit/cache/strip_html)"
```

---

### Task 2: 必应适配器（源码已验证可解析）

**Files:**
- Modify: `scripts/fetch.py`（新增 `parse_bing` + `cmd_search` 的 bing 分支）
- Create: `tests/fixtures/bing.html`（在线抓取保存）
- Create: `tests/test_bing.py`

**Interfaces:**
- Consumes: `http_get`, `cache_store`
- Produces: `parse_bing(html) -> list[dict]`，item 字段：`source/title/url/snippet/type="web"`
- Produces: CLI `search --source bing --query <kw> [--count N]` 输出 JSON 数组

- [ ] **Step 1: 生成 fixture（真实抓取）**

```bash
cd product-sourcing
mkdir -p tests/fixtures
curl -s -m 20 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36" \
  "https://cn.bing.com/search?q=%E8%81%9A%E5%90%88%E8%B7%AF%E7%94%B1%E5%99%A8+%E5%8E%82%E5%AE%B6" -o tests/fixtures/bing.html
```

- [ ] **Step 2: 写失败测试** `tests/test_bing.py`

```python
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch

FIXTURE = Path(__file__).parent / "fixtures" / "bing.html"

class TestBing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = fetch.parse_bing(FIXTURE.read_text(encoding="utf-8", errors="replace"))

    def test_returns_items(self):
        self.assertGreaterEqual(len(self.items), 3)

    def test_item_fields(self):
        it = self.items[0]
        self.assertTrue(it["url"].startswith("http"))
        self.assertTrue(it["title"])
        self.assertEqual(it["source"], "bing")
        self.assertEqual(it["type"], "web")

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: 运行确认失败**

Run: `python -m unittest tests.test_bing -v`
Expected: FAIL（`fetch.parse_bing` 不存在）

- [ ] **Step 4: 实现**

在 `fetch.py` 中加入（放在 `strip_html` 之后）：

```python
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
```

在 `main()` 中替换为大入口（rest 命令在后续任务补）：

```python
def cmd_search(args):
    query = args.query
    if args.source == "bing":
        url = ("https://cn.bing.com/search?q=" + urllib.parse.quote(query)
               + f"&count={args.count}")
        items = parse_bing(http_get(url))
    else:
        raise SystemExit(f"源码 {args.source} 尚未通过验证，请改用 browser 模式或等待适配")
    print(json.dumps(items[: args.count], ensure_ascii=False, indent=2))
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch.py")
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("search", help="检索")
    ps.add_argument("--source", required=True)
    ps.add_argument("--query", required=True)
    ps.add_argument("--count", type=int, default=10)
    ps.set_defaults(func=cmd_search)
    args = ap.parse_args(argv)
    return args.func(args)
```

- [ ] **Step 5: 测试通过 + 在线冒烟**

Run: `python -m unittest tests.test_bing -v`
Expected: PASS
Run: `python scripts/fetch.py search --source bing --query "聚合路由器 厂家" --count 5`
Expected: 输出 JSON 数组，元素含 url/title

- [ ] **Step 6: 提交**

```bash
git add scripts/fetch.py tests/test_bing.py tests/fixtures/bing.html
git commit -m "feat: bing search adapter"
```

---

### Task 3: 苏宁适配器（HTTP 可得商品链接/标题；价格为异步加载）

**Files:**
- Modify: `scripts/fetch.py`（`parse_suning` + cmd_search 分支）
- Create: `tests/fixtures/suning.html`
- Create: `tests/test_suning.py`

**Interfaces:**
- Produces: `parse_suning(html) -> list[dict]`，item：`source="suning"/type="product"/title/url/shop_id/product_id/price=""（HTTP 下为空，price_note="价格需浏览器获取"）`

- [ ] **Step 1: 生成 fixture**

```bash
curl -s -m 20 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36" \
  "https://search.suning.com/%E8%81%9A%E5%90%88%E8%B7%AF%E7%94%B1%E5%99%A8/" -o tests/fixtures/suning.html
```

- [ ] **Step 2: 写失败测试** `tests/test_suning.py`

```python
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch

FIXTURE = Path(__file__).parent / "fixtures" / "suning.html"

class TestSuning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = fetch.parse_suning(FIXTURE.read_text(encoding="utf-8", errors="replace"))

    def test_returns_products(self):
        self.assertGreaterEqual(len(self.items), 20)

    def test_product_fields(self):
        it = next(i for i in self.items if i["title"])
        self.assertTrue(it["url"].startswith("https://product.suning.com/"))
        self.assertEqual(it["type"], "product")
        self.assertEqual(it["price_note"], "价格需浏览器获取")

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: 运行确认失败**

Run: `python -m unittest tests.test_suning -v` → FAIL

- [ ] **Step 4: 实现**（加入 `fetch.py`）

```python
SUNING_LI_RE = re.compile(r'<li[^>]*docType="1"[\s\S]*?</li>', re.I)
SUNING_A_RE = re.compile(
    r'title-selling-point"><a[\s\S]{0,900}?href="(//product\.suning\.com/[^"]+)"'
    r'[^>]*>([\s\S]{0,120}?)(?:<em[\s\S]{0,300}?</em>)?</a>', re.I)

def parse_suning(html):
    items = []
    for li in SUNING_LI_RE.finditer(html):
        block = li.group(0)
        m = SUNING_A_RE.search(block)
        if not m:
            continue
        href, title = m.group(1), strip_html(m.group(2))
        ids = re.search(r'id="(\d+)-(\d+)"', block)
        items.append({
            "source": "suning",
            "type": "product",
            "title": title,
            "url": "https:" + href if href.startswith("//") else href,
            "shop_id": ids.group(1) if ids else "",
            "product_id": ids.group(2) if ids else "",
            "price": "",
            "price_note": "价格需浏览器获取",
        })
    return items
```

`cmd_search` 增加分支：

```python
    elif args.source == "suning":
        url = "https://search.suning.com/" + urllib.parse.quote(query) + "/"
        items = parse_suning(http_get(url))
```

- [ ] **Step 5: 测试通过 + 冒烟**

Run: `python -m unittest tests.test_suning -v` → PASS
Run: `python scripts/fetch.py search --source suning --query "聚合路由器" --count 5` → JSON

- [ ] **Step 6: 提交**

```bash
git add scripts/fetch.py tests/test_suning.py tests/fixtures/suning.html
git commit -m "feat: suning product adapter (links via http, price via browser)"
```

---

### Task 4: 详情抽取 `detail`

**Files:**
- Modify: `scripts/fetch.py`
- Create: `tests/fixtures/detail.html`
- Create: `tests/test_detail.py`

**Interfaces:**
- Produces: `extract_detail(html, url) -> dict`（`url/title/text_len/text`，text 截断 8000 字符）
- Produces: CLI `detail --url <u>`

- [ ] **Step 1: fixture**——直接把 Task 2 的 bing.html 复制为 detail fixture（真实页面结构即可）：

```bash
cp tests/fixtures/bing.html tests/fixtures/detail.html
```

- [ ] **Step 2: 失败测试** `tests/test_detail.py`

```python
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch

FIXTURE = Path(__file__).parent / "fixtures" / "detail.html"

class TestDetail(unittest.TestCase):
    def test_extract(self):
        d = fetch.extract_detail(FIXTURE.read_text(encoding="utf-8", errors="replace"),
                                 "https://example.com/x")
        self.assertEqual(d["url"], "https://example.com/x")
        self.assertGreater(d["text_len"], 100)
        self.assertLessEqual(len(d["text"]), 8000)

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: 确认失败** → FAIL

- [ ] **Step 4: 实现**

```python
TITLE_RE = re.compile(r"<title[^>]*>([\s\S]*?)</title>", re.I)

def extract_detail(html, url):
    tm = TITLE_RE.search(html)
    title = strip_html(tm.group(1)) if tm else ""
    text = strip_html(html)
    return {"url": url, "title": title, "text_len": len(text),
            "text": text[:8000]}

def cmd_detail(args):
    html = http_get(args.url)
    print(json.dumps(extract_detail(html, args.url), ensure_ascii=False, indent=2))
    return 0
```

`main()` 增加：

```python
    pd = sub.add_parser("detail", help="详情抽取")
    pd.add_argument("--url", required=True)
    pd.set_defaults(func=cmd_detail)
```

- [ ] **Step 5: 通过 + 冒烟**

Run: `python -m unittest tests.test_detail -v` → PASS
Run: `python scripts/fetch.py detail --url "https://cn.bing.com/"` → JSON

- [ ] **Step 6: 提交**

```bash
git add scripts/fetch.py tests/test_detail.py tests/fixtures/detail.html
git commit -m "feat: detail extraction command"
```

---

### Task 5: 参数匹配矩阵 `match`

**Files:**
- Modify: `scripts/fetch.py`
- Create: `tests/test_match.py`
- Create: `examples/spec-example.json`、`examples/candidates-example.json`

**Interfaces:**
- 输入 spec：`{"product": "...", "params": [{"id": "P1", "text": "..."}]}`
- 输入 candidates：`[{"name","vendor","url","price","price_source","contacts":[{"kind","value","source"}],"params":{"P1":{"status":"满足","evidence":"...","source":"..."}}}]`
- Produces: `match_matrix(spec, candidates) -> dict`：`{"params":[...], "candidates":[{name, counts:{满足:0,...}, rows:[{pid,status,evidence,source}]}], "valid_status":[...]}`
- CLI：`match --spec <f> --candidates <f> [--json]`（默认输出 Markdown 表）
- 合法状态：`{"满足","部分满足","存疑","未检索到"}`；非法状态抛 `ValueError`；候选未给出的参数默认 `未检索到`

- [ ] **Step 1: 示例文件**

`examples/spec-example.json`：

```json
{
  "product": "多链路聚合设备",
  "params": [
    {"id": "P1", "text": "IP66 防护等级"},
    {"id": "P2", "text": "单电池续航≥6小时"}
  ]
}
```

`examples/candidates-example.json`：

```json
[
  {
    "name": "QYT-X1",
    "vendor": "青岛乾元通数码科技有限公司",
    "url": "http://www.cnqyt.cn/product-20070913592429827.aspx",
    "price": "55000元/台（同江项目中标单价，2026-07-24）",
    "price_source": "知了标讯中标记录/同江应急管理局项目",
    "contacts": [
      {"kind": "电话", "value": "0532-68982517", "source": "http://www.cnqyt.cn/aboutus/contact.aspx"}
    ],
    "params": {
      "P1": {"status": "满足", "evidence": "官网首页标明防护等级≥IP66", "source": "http://www.cnqyt.cn/"},
      "P2": {"status": "部分满足", "evidence": "官网标≥4h，未达6h", "source": "http://www.cnqyt.cn/"}
    }
  }
]
```

- [ ] **Step 2: 失败测试** `tests/test_match.py`

```python
import json, sys, unittest
from pathlib import Path
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE / "scripts"))
import fetch

class TestMatch(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((BASE / "examples/spec-example.json").read_text(encoding="utf-8"))
        self.cands = json.loads((BASE / "examples/candidates-example.json").read_text(encoding="utf-8"))

    def test_matrix_counts(self):
        m = fetch.match_matrix(self.spec, self.cands)
        c0 = m["candidates"][0]
        self.assertEqual(c0["counts"]["满足"], 1)
        self.assertEqual(c0["counts"]["部分满足"], 1)
        self.assertEqual(c0["counts"]["未检索到"], 0)

    def test_missing_param_defaults(self):
        self.cands[0]["params"].pop("P2")
        m = fetch.match_matrix(self.spec, self.cands)
        row = next(r for r in m["candidates"][0]["rows"] if r["pid"] == "P2")
        self.assertEqual(row["status"], "未检索到")

    def test_invalid_status_rejected(self):
        self.cands[0]["params"]["P1"]["status"] = "满足啦"
        with self.assertRaises(ValueError):
            fetch.match_matrix(self.spec, self.cands)

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: 确认失败** → FAIL

- [ ] **Step 4: 实现**

```python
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
                raise ValueError(f"非法状态 {status!r}（候选 {c.get('name')} / {p['id']}）")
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
            lines.append(f"| {r['pid']} {r['text']} | {r['status']} | {r['evidence'] or '-'} | {r['source'] or '-'} |")
        lines.append("")
    return "\n".join(lines)

def cmd_match(args):
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    cands = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
    m = match_matrix(spec, cands)
    print(json.dumps(m, ensure_ascii=False, indent=2) if args.json else render_matrix_md(m))
    return 0
```

`main()` 增加：

```python
    pm = sub.add_parser("match", help="参数匹配矩阵")
    pm.add_argument("--spec", required=True)
    pm.add_argument("--candidates", required=True)
    pm.add_argument("--json", action="store_true")
    pm.set_defaults(func=cmd_match)
```

- [ ] **Step 5: 通过 + CLI 冒烟**

Run: `python -m unittest tests.test_match -v` → PASS
Run: `python scripts/fetch.py match --spec examples/spec-example.json --candidates examples/candidates-example.json`

- [ ] **Step 6: 提交**

```bash
git add scripts/fetch.py tests/test_match.py examples/
git commit -m "feat: spec-vs-candidate matching matrix"
```

---

### Task 6: 报告渲染 `report`

**Files:**
- Modify: `scripts/fetch.py`
- Create: `tests/test_report.py`

**Interfaces:**
- Consumes: `match_matrix` 输出 + 可选 `{"summary": "...", "gaps": ["..."]}`
- Produces: `render_report(matrix, extra=None) -> str`（含 8 个固定章节标题）
- CLI：`report --input <matrix.json> [--extra <json>]`

- [ ] **Step 1: 失败测试**

```python
import sys, unittest
from pathlib import Path
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE / "scripts"))
import fetch, json

class TestReport(unittest.TestCase):
    def setUp(self):
        spec = json.loads((BASE / "examples/spec-example.json").read_text(encoding="utf-8"))
        cands = json.loads((BASE / "examples/candidates-example.json").read_text(encoding="utf-8"))
        self.m = fetch.match_matrix(spec, cands)

    def test_sections(self):
        md = fetch.render_report(self.m, {"summary": "测试摘要", "gaps": ["缺口1"]})
        for sec in ["检索摘要", "中标记录证据", "候选产品对比", "参数逐条偏离",
                    "价格", "厂家联系方式", "数据缺口"]:
            self.assertIn(sec, md)

    def test_evidence_required_for_price(self):
        md = fetch.render_report(self.m, {})
        self.assertIn("中标单价", md)          # 示例价格带来源
        self.assertNotIn("¥", md)              # 不允许无来源符号化价格

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 确认失败** → FAIL

- [ ] **Step 3: 实现**

```python
def render_report(m, extra=None):
    extra = extra or {}
    L = [f"# {m['product']} — 产品寻源报告", "",
         "> 本报告仅汇总公开可检索信息；「未检索到」表示无公开证据，需人工向厂商确认。", ""]
    L += ["## 1. 检索摘要", "", extra.get("summary", "（未填写）"), ""]
    L += ["## 2. 中标记录证据", ""]
    for c in m["candidates"]:
        if c.get("price"):
            L.append(f"- {c['name']}：{c['price']}（来源：{c.get('price_source') or '未标注'}）")
    L += ["", "## 3. 候选产品对比", "",
          "| 候选 | 厂家 | 链接 | 满足 | 部分 | 存疑 | 未检索到 |",
          "|---|---|---|---|---|---|---|"]
    for c in m["candidates"]:
        L.append(f"| {c['name']} | {c['vendor']} | {c['url']} | {c['counts']['满足']} "
                 f"| {c['counts']['部分满足']} | {c['counts']['存疑']} | {c['counts']['未检索到']} |")
    L += ["", "## 4. 首选/备选建议", "", extra.get("recommendation", "（由 agent 依据矩阵填写）"), ""]
    L += ["## 5. 参数逐条偏离表", "", render_matrix_md(m), ""]
    L += ["## 6. 价格与预算建议", ""]
    prices = [f"- {c['name']}：{c['price']}（{c.get('price_source') or '未标注'}）"
              for c in m["candidates"] if c.get("price")]
    L += prices or ["- 未检索到有效价格证据（禁止引用无来源价格）"]
    L += ["", "## 7. 厂家联系方式", ""]
    for c in m["candidates"]:
        L.append(f"### {c['vendor'] or c['name']}")
        L.append(f"- 产品页：{c['url'] or '未检索到'}")
        if c["contacts"]:
            for ct in c["contacts"]:
                L.append(f"- {ct.get('kind','联系方式')}：{ct.get('value','')}（来源：{ct.get('source','未标注')}）")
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
```

`main()` 增加：

```python
    pr = sub.add_parser("report", help="渲染报告")
    pr.add_argument("--input", required=True)
    pr.add_argument("--extra")
    pr.set_defaults(func=cmd_report)
```

- [ ] **Step 4: 通过 + 冒烟**
Run: `python -m unittest tests.test_report -v` → PASS
Run: `python scripts/fetch.py match --spec examples/spec-example.json --candidates examples/candidates-example.json --json > /tmp/m.json && python scripts/fetch.py report --input /tmp/m.json`（Windows 用 `%TEMP%\m.json`）

- [ ] **Step 5: 提交**

```bash
git add scripts/fetch.py tests/test_report.py
git commit -m "feat: markdown report renderer"
```

---

### Task 7: 源注册表 + 验证工具

**Files:**
- Modify: `scripts/fetch.py`（`SOURCES` 常量，23 源，模式严格取值）
- Create: `scripts/verify_sources.py`
- Create: `tests/test_sources.py`

**Interfaces:**
- `SOURCES`：`{key: {"name","role","mode","url","domain"}}`；`mode ∈ {http,browser,off,pending}`
- `verify_sources.py`：逐源 GET（仅 mode=="http"），输出 `key | mode | http_code/错误 | 日期` 表格；不改状态，仅报告。

- [ ] **Step 1: 失败测试**

```python
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch

class TestSources(unittest.TestCase):
    def test_23_sources(self):
        self.assertEqual(len(fetch.SOURCES), 23)

    def test_modes_valid(self):
        for k, s in fetch.SOURCES.items():
            self.assertIn(s["mode"], {"http", "browser", "off", "pending"}, k)

    def test_verified_http_sources(self):
        self.assertEqual(fetch.SOURCES["bing"]["mode"], "http")
        self.assertEqual(fetch.SOURCES["suning"]["mode"], "http")
        self.assertIn("ccgp", fetch.DISABLED)
```

- [ ] **Step 2: 确认失败** → FAIL（SOURCES 不存在）

- [ ] **Step 3: 实现 SOURCES 与验证脚本**

`fetch.py` 增加（数据按设计文档第 4 节，key 用小写英文）：

```python
SOURCES = {
    "cebpubservice": {"name": "中国招标投标公共服务平台", "role": "工程/服务招标公告", "mode": "pending", "url": "http://www.cebpubservice.com/", "domain": "cebpubservice.com"},
    "jianyu":       {"name": "剑鱼标讯", "role": "多源聚合", "mode": "pending", "url": "https://www.jianyu360.cn/", "domain": "jianyu360.cn"},
    "qianlima":     {"name": "千里马招标网", "role": "招标/中标检索", "mode": "pending", "url": "https://www.qianlima.com/", "domain": "qianlima.com"},
    "bidcenter":    {"name": "中国采招网", "role": "招标/中标检索", "mode": "pending", "url": "https://www.bidcenter.com.cn/", "domain": "bidcenter.com.cn"},
    "zcy":          {"name": "政采云", "role": "多省政府采购", "mode": "browser", "url": "https://www.zcygov.cn/", "domain": "zcygov.cn"},
    "zj_gov":       {"name": "浙江政府采购网", "role": "省级政府采购", "mode": "pending", "url": "https://zfcg.czt.zj.gov.cn/", "domain": "zfcg.czt.zj.gov.cn"},
    "js_gov":       {"name": "江苏政府采购网", "role": "省级政府采购", "mode": "pending", "url": "http://www.ccgp-jiangsu.gov.cn/", "domain": "ccgp-jiangsu.gov.cn"},
    "gd_gov":       {"name": "广东政府采购网", "role": "省级政府采购", "mode": "browser", "url": "https://gdgpo.czt.gd.gov.cn/", "domain": "gdgpo.czt.gd.gov.cn"},
    "ggzy":         {"name": "全国公共资源交易平台", "role": "工程交易", "mode": "browser", "url": "https://www.ggzy.gov.cn/", "domain": "ggzy.gov.cn"},
    "plap":         {"name": "军队采购网", "role": "军队采购", "mode": "pending", "url": "https://www.plap.mil.cn/", "domain": "plap.mil.cn"},
    "rail95306":    {"name": "国铁采购平台", "role": "铁路采购", "mode": "pending", "url": "https://cg.95306.cn/", "domain": "cg.95306.cn"},
    "sgcc":         {"name": "国家电网电子商务平台", "role": "电力采购", "mode": "browser", "url": "https://ecp.sgcc.com.cn/", "domain": "ecp.sgcc.com.cn"},
    "ct_ygcg":      {"name": "中国电信阳光采购", "role": "电信采购", "mode": "browser", "url": "https://caigou.chinatelecom.com.cn/", "domain": "chinatelecom.com.cn"},
    "cmcc":         {"name": "中国移动采购与招标", "role": "运营商采购", "mode": "browser", "url": "https://b2b.10086.cn/", "domain": "b2b.10086.cn"},
    "aiqicha":      {"name": "爱企查", "role": "厂家工商/地址", "mode": "pending", "url": "https://aiqicha.baidu.com/", "domain": "aiqicha.baidu.com"},
    "suqi":         {"name": "顺企网", "role": "企业联系方式", "mode": "pending", "url": "https://www.11467.com/", "domain": "11467.com"},
    "huangye88":    {"name": "黄页88", "role": "企业联系方式", "mode": "pending", "url": "https://www.huangye88.com/", "domain": "huangye88.com"},
    "suning":       {"name": "苏宁易购", "role": "商品链接/价格(浏览器)", "mode": "http", "url": "https://search.suning.com/", "domain": "search.suning.com"},
    "mic":          {"name": "中国制造网", "role": "厂家/产品页", "mode": "pending", "url": "https://www.made-in-china.com/", "domain": "made-in-china.com"},
    "makepolo":     {"name": "马可波罗", "role": "厂家/产品页", "mode": "pending", "url": "https://www.makepolo.com/", "domain": "makepolo.com"},
    "chinacn":      {"name": "中国供应商", "role": "厂家/联系方式", "mode": "pending", "url": "https://www.china.cn/", "domain": "china.cn"},
    "ecommerce":    {"name": "1688/京东/淘宝", "role": "商品/价格", "mode": "browser", "url": "https://www.1688.com/", "domain": "1688.com"},
    "bing":         {"name": "必应搜索", "role": "定位官网/产品页", "mode": "http", "url": "https://cn.bing.com/", "domain": "cn.bing.com"},
}

# 禁用源只记录原因，不进入 SOURCES（不进检索流程）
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
```

> `SOURCES` 恰好 23 项：cebpubservice/jianyu/qianlima/bidcenter/zcy/zj_gov/js_gov/gd_gov/ggzy/plap/rail95306/sgcc/ct_ygcg/cmcc/aiqicha/suqi/huangye88/suning/mic/makepolo/chinacn/ecommerce/bing。

`scripts/verify_sources.py`：

```python
#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import fetch

def main():
    print("key | mode | 结果")
    for key, s in fetch.SOURCES.items():
        if s["mode"] != "http":
            print(f"{key} | {s['mode']} | 跳过")
            continue
        try:
            fetch.http_get(s["url"], timeout=15, retries=0)
            print(f"{key} | http | OK")
        except Exception as e:  # noqa: BLE001
            print(f"{key} | http | 失败: {e}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: 通过**

Run: `python -m unittest tests.test_sources -v` → PASS
Run: `python scripts/verify_sources.py` → 输出各源状态（bing/suning OK；其余跳过）

- [ ] **Step 5: 提交**

```bash
git add scripts/fetch.py scripts/verify_sources.py tests/test_sources.py
git commit -m "feat: 23-source registry + verification tool"
```

---

### Task 8: 文档（SKILL.md / references / README）

**Files:**
- Create: `SKILL.md`
- Create: `references/sources.md`
- Create: `references/output-template.md`
- Create: `README.md`

**Interfaces:** 无代码；文档内容如下要求。

- [ ] **Step 1: 写 `SKILL.md`**（frontmatter + 工作流；中文）

要点（完整写入文件）：
- frontmatter：`name: product-sourcing`；description 覆盖触发词：找产品/找厂家/产品寻源/参数对比/查中标价格/厂家联系方式/询价/选型。
- 工作流六步（参数结构化 → 第一轮中标检索 → 第二轮厂家反查 → 参数匹配 → 报告 → 缺口清单），每步写明：http 源用 `python scripts/fetch.py`；browser 源用 agent 内置浏览器打开的**具体 URL 列表**（1688 `https://s.1688.com/selloffer/offer_search.htm?keywords=...`、京东 `https://search.jd.com/Search?keyword=...`、淘宝 `https://s.taobao.com/search?q=...`、政采云 `https://www.zcygov.cn/luban/announcement/announcementlist?keyword=...`、ggzy 首页检索）。
- 无 Python 时：用 WebFetch 打开各 http 源检索 URL 并手工解析（给出 URL 模板）。
- 四态判定规则（沿用 spec 第 7 节）；合规红线（不绕过登录/验证码、限速、不编造）。
- 明确禁止：「不要虚构价格/型号/联系方式/检测报告」。

- [ ] **Step 2: 写 `references/sources.md`**

23 源表格：key、名称、角色、模式、检索 URL 模板、（http 源）解析要点、（browser 源）操作步骤；每个模式为 `pending` 的源标注「未验证，使用前先跑 verify_sources.py」。

- [ ] **Step 3: 写 `references/output-template.md`**

8 章节报告模板（与 `render_report` 输出一致），并注明「证据/推断分离、价格必须带来源」。

- [ ] **Step 4: 写 `README.md`**

安装（zip → Qoder 安装技能）、快速开始（示例命令）、源清单摘要、免责声明、版本。

- [ ] **Step 5: 提交**

```bash
git add SKILL.md references/ README.md
git commit -m "docs: skill workflow, sources registry, report template, readme"
```

---

### Task 9: 打包 + 端到端冒烟

**Files:**
- Create: `scripts/package.ps1`
- Output: `dist/product-sourcing-1.0.0.zip`（不入库，加入 .gitignore）

- [ ] **Step 1: 写打包脚本** `scripts/package.ps1`

```powershell
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$stage = Join-Path $dist "stage"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
Copy-Item (Join-Path $root "SKILL.md") $stage
Copy-Item (Join-Path $root "README.md") $stage
Copy-Item (Join-Path $root "scripts") (Join-Path $stage "scripts") -Recurse
Copy-Item (Join-Path $root "references") (Join-Path $stage "references") -Recurse
$zip = Join-Path $dist "product-sourcing-1.0.0.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip
Write-Host "packaged: $zip"
```

- [ ] **Step 2: 端到端冒烟（真实在线）**

Run:
```bash
python scripts/fetch.py search --source bing --query "多链路聚合设备 厂家" --count 8
python scripts/fetch.py search --source suning --query "聚合路由器" --count 8
python scripts/fetch.py detail --url "http://www.cnqyt.cn/product-20070913592429827.aspx"
python scripts/fetch.py match --spec examples/spec-example.json --candidates examples/candidates-example.json
```
Expected: 均输出有效内容（browser/off 源不参与冒烟）。

- [ ] **Step 3: 全量测试**

Run: `python -m unittest discover -s tests -v`
Expected: 全部 PASS

- [ ] **Step 4: 打包并记录**

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/package.ps1`
Expected: `dist/product-sourcing-1.0.0.zip` 生成，内含 SKILL.md/scripts/references

- [ ] **Step 5: 提交**

```bash
printf "dist/\n__pycache__/\n*.pyc\n" > .gitignore
git add .gitignore scripts/package.ps1
git commit -m "chore: packaging script + gitignore"
```

---

## Self-Review（计划自查记录）

1. **Spec coverage**：23 源注册表→Task 7；中标优先工作流→Task 8 SKILL.md；http 适配器→Task 2/3；详情/匹配/报告→Task 4/5/6；缓存限速→Task 1；降级路径→Task 8；打包分发→Task 9；测试→各任务。无遗漏。
2. **Placeholder scan**：已清除——SOURCES 块已补全为完整 23 项，禁用源移入 `DISABLED` 常量。
3. **Type consistency**：`match_matrix` 返回结构与 `render_report` 消费字段（candidates[].counts/rows/contacts/price/price_source）一致；`parse_bing/parse_suning` 输出源/类型字段与归一化字段一致。
