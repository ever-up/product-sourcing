import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402

ITEMS = [
    {"title": "多链路聚合路由器厂家A", "snippet": "支持5G"},
    {"title": "聚合路由器维保服务", "snippet": "维修"},
    {"title": "普通无线路由器", "snippet": "家用"},
]


class TestFilters(unittest.TestCase):
    def test_exclude(self):
        out = fetch.apply_filters(ITEMS, exclude_keywords=["维保", "维修"])
        self.assertEqual(len(out), 2)

    def test_keyword_group_and(self):
        out = fetch.apply_filters(
            ITEMS, keyword_groups=[{"keywords": ["5G"]}])
        self.assertEqual(len(out), 1)
        self.assertIn("厂家A", out[0]["title"])

    def test_region(self):
        out = fetch.apply_filters(ITEMS, region="家用")
        self.assertEqual(len(out), 1)

    def test_keywords_or(self):
        out = fetch.apply_filters(ITEMS, keywords=["维保", "家用"])
        self.assertEqual(len(out), 2)

    def test_dedupe(self):
        dup = [dict(ITEMS[0]), dict(ITEMS[0])]
        self.assertEqual(len(fetch._dedupe(dup)), 1)


if __name__ == "__main__":
    unittest.main()
