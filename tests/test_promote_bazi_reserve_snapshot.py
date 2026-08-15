import unittest

from scripts.promote_bazi_reserve_snapshot import promote


class PromoteBaziReserveSnapshotTests(unittest.TestCase):
    def test_only_matching_reviewed_page_changes_system(self) -> None:
        formal = [
            {"external_id": "a", "system": "xingming", "content_sha256": "one", "source_url": "https://example.test/a"},
            {"external_id": "b", "system": "calendar", "content_sha256": "two", "source_url": "https://example.test/b"},
        ]
        reserve = [{
            "external_id": "a", "system": "bazi", "content_sha256": "one", "source_url": "https://example.test/a",
            "candidate_review": {"status": "reserve-auto-selected", "score": 9},
        }]
        output, report = promote(formal, reserve, label="test")
        self.assertEqual(output[0]["system"], "bazi")
        self.assertEqual(output[1]["system"], "calendar")
        self.assertEqual(output[0]["candidate_review"]["status"], "promoted-bazi-reserve")
        self.assertEqual(output[0]["candidate_review"]["promotion_label"], "test")
        self.assertEqual(report["promoted_documents"], 1)

    def test_hash_mismatch_is_rejected(self) -> None:
        formal = [{"external_id": "a", "system": "xingming", "content_sha256": "one", "source_url": "https://example.test/a"}]
        reserve = [{"external_id": "a", "system": "bazi", "content_sha256": "different", "source_url": "https://example.test/a", "candidate_review": {"status": "reserve-auto-selected"}}]
        with self.assertRaisesRegex(ValueError, "哈希"):
            promote(formal, reserve, label="test")


if __name__ == "__main__":
    unittest.main()
