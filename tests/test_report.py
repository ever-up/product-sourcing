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

    def test_bid_record_table(self):
        md = fetch.render_report(self.m, {})
        self.assertIn("| 公告标题 | 日期 | 采购单位 |", md)
        self.assertIn("同江市应急管理局", md)
        self.assertIn("QYT-X1", md)

    def test_price_has_source(self):
        md = fetch.render_report(self.m, {})
        self.assertIn("55000元/台", md)
        self.assertIn("中标公告", md)
        self.assertNotIn("¥", md)


if __name__ == "__main__":
    unittest.main()
