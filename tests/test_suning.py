import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "suning.html"


class TestSuning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = fetch.parse_suning(
            FIXTURE.read_text(encoding="utf-8", errors="replace"))

    def test_returns_products(self):
        self.assertGreaterEqual(len(self.items), 20)

    def test_product_fields(self):
        it = next(i for i in self.items if i["title"])
        self.assertTrue(it["url"].startswith("https://product.suning.com/"))
        self.assertEqual(it["type"], "product")
        self.assertEqual(it["price_note"], "价格需浏览器获取")


if __name__ == "__main__":
    unittest.main()
