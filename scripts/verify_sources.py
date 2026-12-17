#!/usr/bin/env python3
"""逐源验证（只读）：http 源做语义冒烟；--pending 尝试待验证源的检索模板。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fetch  # noqa: E402

SMOKE_QUERY = "聚合路由器"


def smoke_http(key):
    """返回 (ok, detail)。语义冒烟：抓取+解析+相关性。"""
    if key == "so360":
        url = "https://www.so.com/s?q=" + fetch.urllib.parse.quote(SMOKE_QUERY)
        items = fetch.parse_so360(fetch.http_get(url, timeout=15, retries=0))
        rel = fetch.relevance(items, SMOKE_QUERY)
        ok = len(items) >= 1 and rel >= 0.3
        return ok, f"items={len(items)} relevance={rel:.2f}"
    if key == "suning":
        url = ("https://search.suning.com/"
               + fetch.urllib.parse.quote(SMOKE_QUERY) + "/")
        items = fetch.parse_suning(fetch.http_get(url, timeout=15, retries=0))
        return len(items) >= 1, f"items={len(items)}"
    fetch.http_get(fetch.SOURCES[key]["url"], timeout=15, retries=0)
    return True, "仅可达性（无解析器）"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    include_pending = "--pending" in argv
    failures = 0
    print("key | mode | 结果")
    for key, s in fetch.SOURCES.items():
        mode = s["mode"]
        if mode == "pending":
            if not include_pending:
                print(f"{key} | pending | 跳过（--pending 可尝试验证）")
                continue
            tpl = s.get("search_tpl")
            if not tpl:
                print(f"{key} | pending | 模板缺失（检索 URL 未逆向，需浏览器）")
                continue
            try:
                html = fetch.http_get(
                    tpl.replace("{query}",
                                fetch.urllib.parse.quote(SMOKE_QUERY)),
                    timeout=15, retries=0)
                print(f"{key} | pending | 可达（{len(html)} 字符），"
                      f"但无解析器，尚不能晋升 http")
            except Exception as e:  # noqa: BLE001
                print(f"{key} | pending | 失败: {e}")
                failures += 1
            continue
        if mode != "http":
            print(f"{key} | {mode} | 跳过")
            continue
        try:
            ok, detail = smoke_http(key)
            print(f"{key} | http | {'OK' if ok else 'FAIL'}（{detail}）")
            if not ok:
                failures += 1
        except Exception as e:  # noqa: BLE001
            print(f"{key} | http | 失败: {e}")
            failures += 1
    print(f"\n结论：{failures} 个 http 源未通过" if failures
          else "\n结论：全部 http 源通过语义冒烟")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
