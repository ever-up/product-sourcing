import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE / "scripts"))
import fetch  # noqa: E402


class TestMatch(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(
            (BASE / "examples/spec-example.json").read_text(encoding="utf-8"))
        self.cands = json.loads(
            (BASE / "examples/candidates-example.json").read_text(encoding="utf-8"))

    def test_matrix_counts(self):
        m = fetch.match_matrix(self.spec, self.cands)
        c0 = m["candidates"][0]
        self.assertEqual(c0["counts"]["满足"], 1)
        self.assertEqual(c0["counts"]["部分满足"], 1)
        self.assertEqual(c0["counts"]["未检索到"], 0)

    def test_missing_param_defaults(self):
        self.cands[0]["params"].pop("P2")
        m = fetch.match_matrix(self.spec, self.cands)
        row = next(r for r in m["candidates"][0]["rows"] if r["pid"] == "P2")
        self.assertEqual(row["status"], "未检索到")

    def test_invalid_status_rejected(self):
        self.cands[0]["params"]["P1"]["status"] = "满足啦"
        with self.assertRaises(ValueError):
            fetch.match_matrix(self.spec, self.cands)

    def test_met_status_requires_evidence(self):
        self.cands[0]["params"]["P1"]["evidence"] = ""
        with self.assertRaises(ValueError):
            fetch.match_matrix(self.spec, self.cands)

    def test_met_status_requires_http_source(self):
        self.cands[0]["params"]["P1"]["source"] = "厂商口述"
        with self.assertRaises(ValueError):
            fetch.match_matrix(self.spec, self.cands)

    def test_bid_records_passthrough(self):
        m = fetch.match_matrix(self.spec, self.cands)
        recs = m["candidates"][0]["bid_records"]
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["brand"], "乾元通")
        self.assertEqual(recs[0]["pub_date"], "2026-07-24")

    def test_login_walled_record_marked_non_public(self):
        m = fetch.match_matrix(self.spec, self.cands)
        self.assertFalse(m["candidates"][0]["bid_records"][0]["public"])

    def test_public_record_kept(self):
        self.cands[0]["bid_records"][0]["url"] = \
            "https://zfcg.czt.zj.gov.cn/site/detail?articleId=x"
        m = fetch.match_matrix(self.spec, self.cands)
        self.assertTrue(m["candidates"][0]["bid_records"][0]["public"])

    def test_invalid_bid_record_url_rejected(self):
        self.cands[0]["bid_records"][0]["url"] = "见公告"
        with self.assertRaises(ValueError):
            fetch.match_matrix(self.spec, self.cands)


if __name__ == "__main__":
    unittest.main()
