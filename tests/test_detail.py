import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "detail.html"


class TestDetail(unittest.TestCase):
    def test_extract_product_page(self):
        d = fetch.extract_detail(
            FIXTURE.read_text(encoding="utf-8", errors="replace"),
            "https://example.com/x")
        self.assertEqual(d["url"], "https://example.com/x")
        self.assertIn("QYT-X1", d["title"] + d["text"])
        self.assertGreater(d["text_len"], 200)
        self.assertLessEqual(len(d["text"]), 8000)
        self.assertIsInstance(d["attachments"], list)


if __name__ == "__main__":
    unittest.main()
