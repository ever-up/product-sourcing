import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402


class TestSources(unittest.TestCase):
    def test_24_sources(self):
        self.assertEqual(len(fetch.SOURCES), 24)

    def test_modes_valid(self):
        for k, s in fetch.SOURCES.items():
            self.assertIn(s["mode"], {"http", "browser", "off", "pending"}, k)

    def test_verified_http_sources(self):
        self.assertEqual(fetch.SOURCES["so360"]["mode"], "http")
        self.assertEqual(fetch.SOURCES["suning"]["mode"], "http")
        self.assertEqual(fetch.SOURCES["bing"]["mode"], "pending")
        self.assertIn("ccgp", fetch.DISABLED)


if __name__ == "__main__":
    unittest.main()
