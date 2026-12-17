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


if __name__ == "__main__":
    unittest.main()
