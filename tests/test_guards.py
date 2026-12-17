import sys
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fetch  # noqa: E402

BASE = Path(__file__).parent


class TestGuards(unittest.TestCase):
    def test_rejects_file_scheme(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("file:///C:/secret.txt")

    def test_rejects_data_scheme(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("data:text/html,<p>x</p>")

    def test_rejects_loopback(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("http://127.0.0.1/x")

    def test_rejects_localhost(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("http://localhost/x")

    def test_rejects_private_ip(self):
        with self.assertRaises(ValueError):
            fetch.check_url_allowed("http://192.168.1.1/x")

    def test_accepts_public_https(self):
        p = fetch.check_url_allowed("https://www.so.com/s?q=x")
        self.assertEqual(p.hostname, "www.so.com")

    def test_relevance_requires_two_tokens(self):
        items = [
            {"title": "聚合（汉语词汇）_百度百科", "snippet": "化学含义"},
            {"title": "多链路聚合路由器厂家", "snippet": "4G/5G多卡聚合路由"},
        ]
        rel = fetch.relevance(items, "聚合路由器")
        self.assertLess(rel, 1.0)
        self.assertGreaterEqual(rel, 0.3)


class TestBlockedDetection(unittest.TestCase):
    def test_captcha_fixture_detected(self):
        html = (BASE / "fixtures" / "captcha.html").read_text(
            encoding="utf-8", errors="replace")
        self.assertTrue(fetch.detect_blocked(html))
        self.assertTrue(fetch.detect_blocked("", "http://qcaptcha.so.com/?x"))

    def test_normal_fixture_not_blocked(self):
        html = (BASE / "fixtures" / "so360.html").read_text(
            encoding="utf-8", errors="replace")
        self.assertFalse(fetch.detect_blocked(html))

    def test_cache_self_heals_blocked_entries(self):
        import tempfile
        from pathlib import Path as P
        with tempfile.TemporaryDirectory() as tmp:
            old = fetch.CACHE_DIR
            fetch.CACHE_DIR = P(tmp)
            try:
                captcha = (BASE / "fixtures" / "captcha.html").read_text(
                    encoding="utf-8", errors="replace")
                fetch.cache_store("https://www.so.com/s?q=x", captcha)
                self.assertIsNone(fetch.cache_load("https://www.so.com/s?q=x"))
                self.assertEqual(len(list(P(tmp).glob("*.txt"))), 0)
            finally:
                fetch.CACHE_DIR = old


class TestCertKind(unittest.TestCase):
    def _make_err(self, leaf_cls, msg="", wrapper=None):
        return leaf_cls(msg)

    def test_self_signed_is_cert_source(self):
        self.assertEqual(fetch._cert_kind(ValueError("self-signed certificate")),
                         "cert_source")

    def test_expired_is_cert_source(self):
        self.assertEqual(fetch._cert_kind(ValueError("certificate has expired")),
                         "cert_source")

    def test_local_issuer_is_cert_env(self):
        self.assertEqual(
            fetch._cert_kind(ValueError("unable to get local issuer certificate")),
            "cert_env")

    def test_first_certificate_is_cert_env(self):
        self.assertEqual(
            fetch._cert_kind(ValueError("unable to verify the first certificate")),
            "cert_env")

    def test_unknown_defaults_to_cert_env(self):
        self.assertEqual(fetch._cert_kind(ValueError("CERTIFICATE_VERIFY_FAILED")),
                         "cert_env")

    def test_cert_kind_reads_nested_reason(self):
        inner = ValueError("hostname mismatch")
        outer = urllib.error.URLError(inner)
        self.assertEqual(fetch._cert_kind(outer), "cert_source")


class TestSourceStatus(unittest.TestCase):
    def test_relevance_mismatch_marks_degraded(self):
        items = [{"title": "无关示例标题", "snippet": "与查询毫无关系"}]
        st = fetch.build_source_status(items, rel=0.1, blocked=False,
                                       errors=[], sources=["so360"])
        self.assertEqual(st["status"], "degraded")
        self.assertIn("relevance_mismatch", st["reason"])
        self.assertEqual(st["used"], ["so360"])

    def test_relevance_ok_stays_ok(self):
        items = [{"title": "聚合路由器", "snippet": "多链路聚合"}]
        st = fetch.build_source_status(items, rel=0.9, blocked=False,
                                       errors=[], sources=["so360"])
        self.assertEqual(st["status"], "ok")
        self.assertNotIn("relevance_mismatch", st["reason"])

    def test_no_gate_suppresses_relevance_mismatch(self):
        items = [{"title": "无关示例标题", "snippet": "与查询毫无关系"}]
        st = fetch.build_source_status(items, rel=0.1, blocked=False,
                                       errors=[], sources=["so360"],
                                       no_gate=True)
        self.assertEqual(st["status"], "ok")
        self.assertNotIn("relevance_mismatch", st["reason"])

    def test_used_excludes_failed_sources(self):
        errors = [{"source": "so360", "error": "x", "reason": "so360:blocked",
                   "blocked": True}]
        st = fetch.build_source_status(
            [{"title": "x"}], rel=1.0, blocked=True, errors=errors,
            sources=["so360", "suning"])
        self.assertEqual(st["used"], ["suning"])
        self.assertIn("so360:blocked", st["reason"])

    def test_empty_items_is_unavailable(self):
        st = fetch.build_source_status([], rel=0.0, blocked=True,
                                       errors=[], sources=["so360"])
        self.assertEqual(st["status"], "unavailable")
        self.assertEqual(st["used"], ["so360"])


def _spec(*params):
    return {"product": "t", "params": [{"id": f"P{i}", "text": text,
                                        "relevance": rel}
                for i, (text, rel) in enumerate(params, 1)]}


class TestParamConflicts(unittest.TestCase):
    def test_duplicate_memory_take_strict(self):
        c = fetch.detect_param_conflicts(_spec(
            ("内存≥128GB", "matched"), ("内存≥256GB", "matched")))
        self.assertTrue(c["pause_for_confirmation"])
        kinds = [x["kind"] for x in c["conflicts"]]
        self.assertIn("duplicate_take_strict", kinds)
        dup = [x for x in c["conflicts"]
               if x["kind"] == "duplicate_take_strict"]
        self.assertEqual(dup[0]["field"], "memory")
        self.assertTrue(any("256" in s for s in c["suggested_priority"]))

    def test_same_value_no_conflict(self):
        c = fetch.detect_param_conflicts(_spec(
            ("内存≥256GB", "matched"), ("内存≥256GB", "matched")))
        self.assertFalse(c["conflicts"])
        self.assertFalse(c["pause_for_confirmation"])

    def test_mutual_exclusion_triangle(self):
        c = fetch.detect_param_conflicts(_spec(
            ("重量≤1.5kg", "matched"), ("电池≥100Wh", "matched"),
            ("屏幕≥17英寸", "matched")))
        kinds = [x["kind"] for x in c["conflicts"]]
        self.assertIn("mutual_exclusion", kinds)
        self.assertTrue(c["pause_for_confirmation"])

    def test_unit_equivalence_no_false_conflict(self):
        c = fetch.detect_param_conflicts(_spec(
            ("吞吐≥1Gbps", "matched"), ("吞吐≥1000Mbps", "matched")))
        # 1Gbps == 1000Mbps 等价，不得判 duplicate 冲突
        dup = [x for x in c["conflicts"]
               if x["kind"] == "duplicate_take_strict"]
        self.assertEqual(dup, [])

    def test_hard_vs_soft_conflict_lowers_soft(self):
        c = fetch.detect_param_conflicts(_spec(
            ("功耗≤150W", "matched"), ("性能≥200Gbps", "matched")))
        kinds = [x["kind"] for x in c["conflicts"]]
        self.assertIn("mutual_exclusion", kinds)
        self.assertTrue(c["pause_for_confirmation"])

    def test_mismatch_param_excluded_from_judgment(self):
        c = fetch.detect_param_conflicts(_spec(
            ("内存≥128GB", "matched"), ("内存≥256GB", "matched"),
            ("私有延时≤50ms", "mismatch")))
        # mismatch 参数不参与取严/互斥，仅在 unverified 单列
        self.assertIn("私有延时≤50ms",
                      " ".join(u["text"] for u in c["unverified"]))
        dup = [x for x in c["conflicts"]
               if x["kind"] == "duplicate_take_strict"]
        self.assertEqual(len(dup), 1)

    def test_unannotated_defaults_unverified(self):
        c = fetch.detect_param_conflicts({"product": "t", "params": [
            {"id": "P1", "text": "内存≥128GB"},  # 未标注 relevance
            {"id": "P2", "text": "内存≥256GB"}]})
        self.assertEqual(c["conflicts"], [])
        self.assertEqual(len(c["unverified"]), 2)

    def test_size_vs_port_density_preset(self):
        c = fetch.detect_param_conflicts(_spec(
            ("尺寸≤1U", "matched"), ("端口≥48×10GE", "matched")))
        # 尺寸 vs 端口密度预置对：命中即输出（这里仅验证解析出端口/吞吐）
        self.assertTrue(c["conflicts"] or c["unverified"])


if __name__ == "__main__":
    unittest.main()
