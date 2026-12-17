import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402

BASE = Path(__file__).parent


class TestGuards(unittest.TestCase):
    def test_rejects_file_scheme(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("file:///C:/secret.txt")

    def test_rejects_data_scheme(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("data:text/html,<p>x</p>")

    def test_rejects_loopback(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("http://127.0.0.1/x")

    def test_rejects_localhost(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("http://localhost/x")

    def test_rejects_private_ip(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("http://192.168.1.1/x")

    def test_accepts_public_https(self):
        p = fetch.check_url_allowed("https://www.so.com/s?q=x")
        self.assertEqual(p.hostname, "www.so.com")

    def test_relevance_requires_two_tokens(self):
        items = [
            {"title": "聚合（汉语词汇）_百度百科", "snippet": "化学含义"},
            {"title": "多链路聚合路由器厂家", "snippet": "4G/5G多卡聚合路由"},
        ]
        rel = fetch.relevance(items, "聚合路由器")
        self.assertLess(rel, 1.0)
        self.assertGreaterEqual(rel, 0.3)


class TestBlockedDetection(unittest.TestCase):
    def test_captcha_fixture_detected(self):
        html = (BASE / "fixtures" / "captcha.html").read_text(
            encoding="utf-8", errors="replace")
        self.assertTrue(fetch.detect_blocked(html))
        self.assertTrue(fetch.detect_blocked("", "http://qcaptcha.so.com/?x"))

    def test_normal_fixture_not_blocked(self):
        html = (BASE / "fixtures" / "so360.html").read_text(
            encoding="utf-8", errors="replace")
        self.assertFalse(fetch.detect_blocked(html))

    def test_cache_self_heals_blocked_entries(self):
        import tempfile
        from pathlib import Path as P
        with tempfile.TemporaryDirectory() as tmp:
            old = fetch.CACHE_DIR
            fetch.CACHE_DIR = P(tmp)
            try:
                captcha = (BASE / "fixtures" / "captcha.html").read_text(
                    encoding="utf-8", errors="replace")
                fetch.cache_store("https://www.so.com/s?q=x", captcha)
                self.assertIsNone(fetch.cache_load("https://www.so.com/s?q=x"))
                self.assertEqual(len(list(P(tmp).glob("*.txt"))), 0)
            finally:
                fetch.CACHE_DIR = old


if __name__ == "__main__":
    unittest.main()
