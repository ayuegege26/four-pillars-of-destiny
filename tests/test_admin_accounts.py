import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError
from starlette.responses import Response

from api.app import AccountProfileRequest, AdminUserPatchRequest, LoginRequest, RegisterRequest, SUSPENSION_REASON_LABELS
from api.auth import PRIMARY_ADMIN_EMAIL, hash_password, is_primary_admin, issue_session
from api.db import connect, initialize


class AdminAccountSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "accounts.db"
        self.previous_admin_email = os.environ.get("GUANXIANG_ADMIN_EMAIL")
        os.environ["GUANXIANG_ADMIN_EMAIL"] = "owner@example.test"
        self.connection = connect(self.db_path)
        initialize(self.connection)

    def tearDown(self) -> None:
        self.connection.close()
        if self.previous_admin_email is None:
            os.environ.pop("GUANXIANG_ADMIN_EMAIL", None)
        else:
            os.environ["GUANXIANG_ADMIN_EMAIL"] = self.previous_admin_email
        self.temp_dir.cleanup()

    def test_new_account_fields_and_configured_admin(self) -> None:
        self.connection.execute(
            "INSERT INTO users(email,password_hash,role,created_at) VALUES (?,?,?,?)",
            ("owner@example.test", "hash", "user", "now"),
        )
        initialize(self.connection)
        row = self.connection.execute(
            "SELECT role,status,ai_analysis_enabled,suspension_reason_code,suspension_reason FROM users WHERE email=?",
            ("owner@example.test",),
        ).fetchone()
        self.assertEqual(("admin", "active", 1, "", ""), tuple(row))
        self.connection.execute(
            "INSERT INTO users(email,password_hash,role,created_at) VALUES (?,?,?,?)",
            (PRIMARY_ADMIN_EMAIL, "hash", "user", "now"),
        )
        initialize(self.connection)
        self.assertEqual(
            "admin",
            self.connection.execute("SELECT role FROM users WHERE email=?", (PRIMARY_ADMIN_EMAIL,)).fetchone()[0],
        )
        self.assertEqual(6, int(self.connection.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0]))

    def test_username_contract_and_primary_admin_identity(self) -> None:
        registration = RegisterRequest(email="person@example.test", username="  Study_User  ", password="password123")
        self.assertEqual("study_user", registration.username)
        self.assertIsNone(RegisterRequest(email="person2@example.test", username="", password="password123").username)
        self.assertEqual("Study_User", LoginRequest(email=" Study_User ", password="password123").email)
        self.assertEqual("study_user", AccountProfileRequest(username="Study_User").username)
        with self.assertRaises(ValidationError):
            RegisterRequest(email="person3@example.test", username="bad name", password="password123")
        self.assertTrue(is_primary_admin({"email": PRIMARY_ADMIN_EMAIL.upper()}))
        self.assertFalse(is_primary_admin({"email": "other@example.test"}))

    def test_remember_device_controls_persistent_cookie(self) -> None:
        self.connection.execute(
            "INSERT INTO users(email,password_hash,role,created_at) VALUES (?,?,?,?)",
            ("cookie@example.test", hash_password("password123"), "user", "now"),
        )
        self.connection.commit()
        persistent_response = Response()
        issue_session(self.connection, persistent_response, 1, remember_device=True)
        session_response = Response()
        issue_session(self.connection, session_response, 1, remember_device=False)
        self.assertIn("Max-Age=2592000", persistent_response.headers["set-cookie"])
        self.assertNotIn("Max-Age=2592000", session_response.headers["set-cookie"])

    def test_old_users_table_migrates_without_losing_data(self) -> None:
        legacy_path = Path(self.temp_dir.name) / "legacy.db"
        old_connection = sqlite3.connect(legacy_path)
        old_connection.executescript("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL,
                last_login_at TEXT
            );
            INSERT INTO users(email,password_hash,role,created_at) VALUES ('legacy@example.test','hash','user','now');
        """)
        old_connection.commit()
        old_connection.close()
        migrated_connection = connect(legacy_path)
        try:
            initialize(migrated_connection)
            columns = {row[1] for row in migrated_connection.execute("PRAGMA table_info(users)")}
            self.assertTrue({"username", "status", "ai_analysis_enabled", "suspension_reason_code", "suspension_reason", "suspended_at", "suspended_by"} <= columns)
            self.assertEqual("legacy@example.test", migrated_connection.execute("SELECT email FROM users").fetchone()[0])
        finally:
            migrated_connection.close()

    def test_suspension_reason_contract_has_four_choices(self) -> None:
        self.assertEqual(4, len(SUSPENSION_REASON_LABELS))
        with self.assertRaises(ValidationError):
            AdminUserPatchRequest(status="suspended", suspension_reason_code="custom")
        payload = AdminUserPatchRequest(status="suspended", suspension_reason_code="custom", suspension_reason="manual review")
        self.assertEqual("manual review", payload.suspension_reason)


if __name__ == "__main__":
    unittest.main()
