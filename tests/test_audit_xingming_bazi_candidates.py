import unittest

from scripts.audit_xingming_bazi_candidates import audit_rows, write_approved_candidate_snapshot


class XingmingBaziCandidateAuditTests(unittest.TestCase):
    def test_only_four_pillars_evidence_becomes_review_candidate(self) -> None:
        rows = [
            {
                "system": "xingming", "source_id": "wikisource-xing-xue-da-cheng", "external_id": "mixed:25",
                "title": "星學大成/卷25", "source_url": "https://example.test/25",
                "text": "人命禀天八字，日干坐支，并论纳音。",
            },
            {
                "system": "xingming", "source_id": "wikisource-xing-xue-da-cheng", "external_id": "mixed:15",
                "title": "星學大成/卷15", "source_url": "https://example.test/15", "text": "太陽行度與星盤。",
            },
            {
                "system": "xingming", "source_id": "wikisource-yan-qin-tong-zuan", "external_id": "avian:1",
                "title": "演禽通纂/卷上", "source_url": "https://example.test/avian", "text": "八字與日干。",
            },
        ]
        report = audit_rows(rows)
        self.assertEqual(report["summary"]["review_candidate_count"], 1)
        self.assertEqual(report["review_candidates"][0]["external_id"], "mixed:25")
        self.assertIn("演禽体系", next(item for item in report["excluded_documents"] if item["external_id"] == "avian:1")["reason"])

    def test_candidate_snapshot_requires_explicit_review_approval(self) -> None:
        rows = [{
            "system": "xingming", "source_id": "wikisource-yu-zhao-ding-zhen", "external_id": "yu:1",
            "title": "玉照定真經", "source_url": "https://example.test/yu", "text": "八字日干月令。",
        }]
        report = audit_rows(rows)
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "candidate.jsonl"
            written = write_approved_candidate_snapshot(rows, report, {"yu:1"}, destination)
            self.assertEqual(written["promoted_documents"], 1)
            self.assertIn('"system": "bazi"', destination.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
