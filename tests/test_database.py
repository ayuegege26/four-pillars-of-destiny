from __future__ import annotations

import hashlib
import json
import sqlite3
import unittest
from pathlib import Path

from api.db import DEFAULT_DB_PATH


ROOT = Path(__file__).resolve().parents[1]


class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not DEFAULT_DB_PATH.exists():
            raise unittest.SkipTest("Run python scripts/seed_db.py first")
        cls.connection = sqlite3.connect(DEFAULT_DB_PATH)
        cls.connection.row_factory = sqlite3.Row

    @classmethod
    def tearDownClass(cls) -> None:
        cls.connection.close()

    def test_complete_derived_calendar_coverage(self) -> None:
        row = self.connection.execute(
            "SELECT MIN(gregorian_date), MAX(gregorian_date), COUNT(*) FROM calendar_rows "
            "WHERE source_id='calendar-derived-1901-2100'"
        ).fetchone()
        self.assertEqual(("1901-01-01", "2100-12-31", 73048), tuple(row))

    def test_year_boundary_conventions_are_explicit(self) -> None:
        counts = dict(self.connection.execute("SELECT year_boundary, COUNT(*) FROM calendar_rows GROUP BY year_boundary"))
        self.assertEqual(1096, counts["lunar_new_year"])
        self.assertEqual(73048, counts["li_chun"])

    def test_term_foundation_is_seeded(self) -> None:
        count = self.connection.execute("SELECT COUNT(*) FROM terms").fetchone()[0]
        self.assertGreaterEqual(count, 62)

    def test_school_profiles_and_rules_are_seeded_with_sources(self) -> None:
        schools = self.connection.execute("SELECT COUNT(*) FROM knowledge_schools").fetchone()[0]
        rules = self.connection.execute(
            "SELECT COUNT(*) FROM knowledge_rules WHERE source_id IN (SELECT id FROM source_documents)"
        ).fetchone()[0]
        self.assertGreaterEqual(schools, 6)
        self.assertGreaterEqual(rules, 12)

    def test_manifest_hashes_match_downloads(self) -> None:
        manifest = json.loads((ROOT / "data" / "raw" / "source-manifest.json").read_text(encoding="utf-8"))
        for item in manifest["items"]:
            with self.subTest(source=item["id"]):
                path = ROOT / item["path"]
                self.assertTrue(path.exists())
                self.assertEqual(item["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
