import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE / "scripts"))
import fetch  # noqa: E402


class TestReport(unittest.TestCase):
    def setUp(self):
        spec = json.loads(
            (BASE / "examples/spec-example.json").read_text(encoding="utf-8"))
        cands = json.loads(
            (BASE / "examples/candidates-example.json").read_text(encoding="utf-8"))
        self.m = fetch.match_matrix(spec, cands)

    def test_sections(self):
        md = fetch.render_report(self.m, {"summary": "测试摘要", "gaps": ["缺口1"]})
        for sec in ["检索摘要", "中标记录证据", "候选产品对比", "参数逐条偏离",
                    "价格", "厂家联系方式", "数据缺口"]:
            self.assertIn(sec, md)

    def test_evidence_required_for_price(self):
        md = fetch.render_report(self.m, {})
        self.assertIn("中标单价", md)
        self.assertNotIn("¥", md)


if __name__ == "__main__":
    unittest.main()
