import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "bing.html"


class TestBing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = fetch.parse_bing(
            FIXTURE.read_text(encoding="utf-8", errors="replace"))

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
