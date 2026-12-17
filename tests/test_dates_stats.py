import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402


class TestDates(unittest.TestCase):
    def test_extract_variants(self):
        self.assertEqual(fetch.extract_item_date("2026年2月26日- 某公告"),
                         "2026-02-26")
        self.assertEqual(fetch.extract_item_date("发布时间 2026-07-24"),
                         "2026-07-24")
        self.assertEqual(fetch.extract_item_date("2025.12.1 采购"), "2025-12-01")
        self.assertEqual(fetch.extract_item_date("没有日期"), "")

    def test_classify_bid(self):
        it = fetch.classify_item({
            "title": "某单位多链路聚合设备中标公告 2026-07-24",
            "snippet": "成交结果", "type": "web"})
        self.assertEqual(it["type"], "bid")
        self.assertEqual(it["date"], "2026-07-24")

    def test_classify_web(self):
        it = fetch.classify_item({
            "title": "某厂家产品介绍", "snippet": "官网", "type": "web"})
        self.assertEqual(it["type"], "web")
        self.assertEqual(it["date"], "")


class TestStats(unittest.TestCase):
    def test_parse_price(self):
        self.assertEqual(fetch.parse_price("55000元/台"), 55000)
        self.assertEqual(fetch.parse_price("5.5万"), 55000)
        self.assertEqual(fetch.parse_price("15.8万元"), 158000)
        self.assertIsNone(fetch.parse_price("面议"))

    def test_compute_stats(self):
        data = {"candidates": [{
            "bid_records": [
                {"brand": "乾元通", "purchaser": "A局", "winner": "B公司",
                 "unit_price": "55000元/台", "public": True},
                {"brand": "乾元通", "purchaser": "A局", "winner": "C公司",
                 "amount": "6万", "public": True},
            ]}]}
        s = fetch.compute_stats(data)
        self.assertEqual(s["bid_records"], 2)
        self.assertEqual(s["brands"]["乾元通"], 2)
        self.assertEqual(s["purchasers"]["A局"], 2)
        self.assertEqual(s["price"]["count"], 2)
        self.assertEqual(s["price"]["min"], 55000)
        self.assertEqual(s["price"]["max"], 60000)

    def test_non_public_records_excluded(self):
        data = {"candidates": [{
            "bid_records": [
                {"brand": "X", "unit_price": "99999元/台", "public": False},
            ]}]}
        s = fetch.compute_stats(data)
        self.assertEqual(s["bid_records"], 0)
        self.assertEqual(s["brands"], {})
        self.assertEqual(s["price"]["count"], 0)

    def test_login_walled_url_excluded_without_flag(self):
        data = {"candidates": [{
            "bid_records": [
                {"brand": "Y", "unit_price": "1万",
                 "url": "https://www.zhiliaobiaoxun.com/content/1/b2/"},
                {"brand": "Z", "unit_price": "2万",
                 "url": "https://zfcg.czt.zj.gov.cn/site/detail?articleId=x"},
            ]}]}
        s = fetch.compute_stats(data)
        self.assertEqual(s["bid_records"], 1)
        self.assertIn("Z", s["brands"])


if __name__ == "__main__":
    unittest.main()
