import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402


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
        html = "<div><p>\u4f60\u597d</p><script>bad()</script><style>.a{}</style></div>"
        self.assertEqual(fetch.strip_html(html), "\u4f60\u597d")


class TestSourceAll(unittest.TestCase):
    """--source all 必须展开为完整脚本源优先级链，逐级走完，不得只跑 L1。"""

    def test_resolve_all_expands_full_chain(self):
        self.assertEqual(fetch._resolve_sources("all"), ["so360", "suning"])

    def test_resolve_explicit_sources_unchanged(self):
        self.assertEqual(fetch._resolve_sources("so360,suning"),
                         ["so360", "suning"])
        self.assertEqual(fetch._resolve_sources("so360"), ["so360"])

    def test_search_all_calls_suning_after_so360_fails(self):
        # so360 被风控 → 记 reason so360:blocked 并降级到 suning；
        # 两个源都被尝试，used 仅剩 suning，绝不只跑 L1 就收工。
        calls = []

        def fake_so360(src, query, pages, resolve, use_cache=True):
            calls.append(src)
            raise fetch.SourceBlocked("验证码")

        def fake_suning(src, query, pages, resolve, use_cache=True):
            calls.append(src)
            return [{"title": "聚合路由器", "snippet": "多链路聚合",
                     "url": "https://x/suning/1", "type": "web"}]

        dispatch = {"so360": fake_so360, "suning": fake_suning}
        orig_search_one = fetch._search_one

        def stub(src, query, pages, resolve, use_cache=True):
            return dispatch[src](src, query, pages, resolve, use_cache)

        fetch._search_one = stub
        fetch.throttle = lambda domain, interval=None: None
        try:
            # 构造 Namespace，开关关闭网络、负向过滤都不影响结果
            args = fetch.argparse.Namespace(
                source="all", query="聚合路由器", pages=1, resolve=False,
                no_cache=True, match_mode=None, keyword_group=None,
                exclude=None, region=None, count=10,
                date_from=None, date_to=None, no_gate=True)
            import io
            import contextlib
            buf = io.StringIO()
            code = None
            with contextlib.redirect_stdout(buf):
                code = fetch.cmd_search(args)
            out = fetch.json.loads(buf.getvalue())
            self.assertEqual(calls, ["so360", "suning"])
            # so360 被风控 → 脚本按阶段 A 语义返回 EXIT_MISMATCH(5) 并提示降级；
            # 但 suning 仍被调用、产出保留、used/reason 覆盖多源。
            self.assertEqual(code, fetch.EXIT_MISMATCH)
            self.assertEqual(out["source_status"]["used"], ["suning"])
            self.assertIn("so360:blocked", out["source_status"]["reason"])
            self.assertTrue(any(i["title"] == "聚合路由器"
                                for i in out["items"]))
            self.assertIn("降级", out.get("warning", ""))
        finally:
            fetch._search_one = orig_search_one


if __name__ == "__main__":
    unittest.main()
