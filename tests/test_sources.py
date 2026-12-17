import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402


class TestSources(unittest.TestCase):
    def test_23_sources(self):
        self.assertEqual(len(fetch.SOURCES), 23)

    def test_modes_valid(self):
        for k, s in fetch.SOURCES.items():
            self.assertIn(s["mode"], {"http", "browser", "off", "pending"}, k)

    def test_verified_http_sources(self):
        self.assertEqual(fetch.SOURCES["so360"]["mode"], "http")
        self.assertEqual(fetch.SOURCES["suning"]["mode"], "http")

    def test_bing_disabled(self):
        self.assertIn("bing", fetch.DISABLED)
        self.assertNotIn("bing", fetch.SOURCES)

    def test_ccgp_disabled(self):
        self.assertIn("ccgp", fetch.DISABLED)


if __name__ == "__main__":
    unittest.main()
