import json
import tempfile
import unittest
from pathlib import Path

from scripts.ingest_classics import snapshot_rejection_reason
from scripts.sanitize_classics_snapshot import sanitize


class CandidateBoundaryTests(unittest.TestCase):
    def test_medical_and_collection_landing_pages_are_rejected(self) -> None:
        medical = {"source_id": "wikisource-bao-ming-ji-siku", "title": "保命集（四库全书本）", "text": "医家类"}
        landing = {"source_id": "wikisource-luo-lu-zi-fu-zhu-siku", "title": "珞琭子賦註 (四庫全書本)", "text": "提要"}
        volume = {"source_id": "wikisource-luo-lu-zi-fu-zhu-siku", "title": "珞琭子賦註 (四庫全書本)/卷上", "text": "原文"}
        self.assertIn("医家类", snapshot_rejection_reason(medical) or "")
        self.assertIn("总说明", snapshot_rejection_reason(landing) or "")
        self.assertIsNone(snapshot_rejection_reason(volume))

    def test_sanitizer_keeps_audit_report_for_rejected_candidate_rows(self) -> None:
        rows = [
            {"external_id": "medical", "source_id": "wikisource-bao-ming-ji-siku", "title": "保命集", "text": "医家类"},
            {"external_id": "landing", "source_id": "wikisource-luo-lu-zi-fu-zhu-siku", "title": "珞琭子賦註", "text": "提要"},
            {"external_id": "volume", "source_id": "wikisource-luo-lu-zi-fu-zhu-siku", "title": "珞琭子賦註/卷上", "text": "原文"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, destination, report = root / "in.jsonl", root / "out.jsonl", root / "report.json"
            source.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
            result = sanitize(source, destination, report)
            self.assertEqual(result["input_documents"], 3)
            self.assertEqual(result["kept_documents"], 1)
            self.assertEqual(result["rejected_documents"], 2)
            self.assertEqual(json.loads(destination.read_text(encoding="utf-8"))["external_id"], "volume")


if __name__ == "__main__":
    unittest.main()
