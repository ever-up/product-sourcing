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

    def test_login_walled_record_not_in_evidence(self):
        md = fetch.render_report(self.m, {})
        self.assertIn("需登录、不可公开复现", md)
        self.assertIn("未检索到可公开复现", md)
        # 登录墙记录的标题不应出现在第2章证据表中
        evidence = md.split("## 2.")[1].split("## 3.")[0]
        self.assertNotIn("zfcg", evidence)
        self.assertNotIn("zhiliaobiaoxun.com/content", evidence)

    def test_price_not_fabricated(self):
        md = fetch.render_report(self.m, {})
        self.assertIn("未检索到有效价格证据", md)
        self.assertNotIn("¥", md)

    def test_public_record_rendered(self):
        cands = [{
            "name": "X1", "vendor": "V", "url": "https://v.example.com/p",
            "price": "", "price_source": "", "contacts": [],
            "bid_records": [{
                "title": "某局设备中标公告", "pub_date": "2026-07-24",
                "purchaser": "某局", "winner": "某公司", "brand": "乾元通",
                "model": "QYT-X1", "amount": "6万", "unit_price": "55000元/台",
                "url": "https://ggzy.example.gov.cn/content/1",
            }],
            "params": {},
        }]
        m = fetch.match_matrix({"product": "P", "params": []}, cands)
        md = fetch.render_report(m, {})
        self.assertIn("| 公告标题 | 日期 | 采购单位 |", md)
        self.assertIn("某局设备中标公告", md)
        self.assertIn("2026-07-24", md)


if __name__ == "__main__":
    unittest.main()
