from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import json
from pathlib import Path


class SeedDatabaseTests(unittest.TestCase):
    def test_database_flag_writes_only_requested_database(self) -> None:
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "candidate.db"
            result = subprocess.run(
                [sys.executable, "scripts/seed_db.py", "--database", str(database)],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertTrue(database.exists())
            self.assertEqual(str(database), json.loads(result.stdout)["database"])


if __name__ == "__main__":
    unittest.main()
