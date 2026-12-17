import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "detail.html"


class TestDetail(unittest.TestCase):
    def test_extract(self):
        d = fetch.extract_detail(
            FIXTURE.read_text(encoding="utf-8", errors="replace"),
            "https://example.com/x")
        self.assertEqual(d["url"], "https://example.com/x")
        self.assertGreater(d["text_len"], 100)
        self.assertLessEqual(len(d["text"]), 8000)


if __name__ == "__main__":
    unittest.main()
