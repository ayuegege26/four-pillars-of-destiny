import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import Response

import api.app as app_module
from api.app import (
    AccountProfileRequest,
    AdminPasswordResetRequest,
    AdminUserPatchRequest,
    LoginRequest,
    RegisterRequest,
    SUSPENSION_REASON_LABELS,
    admin_users,
    delete_admin_user,
    reset_admin_user_password,
    update_admin_user,
)
from api.auth import PRIMARY_ADMIN_EMAIL, hash_password, hash_token, is_primary_admin, issue_session, now_iso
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
            """INSERT INTO users(
                email,password_hash,role,status,suspension_reason_code,
                suspension_reason,suspended_at,created_at
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (PRIMARY_ADMIN_EMAIL, "hash", "user", "suspended", "custom", "stale reason", "yesterday", "now"),
        )
        initialize(self.connection)
        self.assertEqual(
            ("admin", "active", "", "", None),
            tuple(self.connection.execute(
                "SELECT role,status,suspension_reason_code,suspension_reason,suspended_at FROM users WHERE email=?",
                (PRIMARY_ADMIN_EMAIL,),
            ).fetchone()),
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                "INSERT INTO users(email,password_hash,role,created_at) VALUES (?,?,?,?)",
                (PRIMARY_ADMIN_EMAIL.upper(), "hash", "user", "now"),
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


class AdminProtectionEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "admin-protection.db"
        self.previous_db_path = app_module.DB_PATH
        app_module.DB_PATH = self.db_path
        connection = connect(self.db_path)
        initialize(connection)
        password_hash = hash_password("password123")
        connection.executemany(
            "INSERT INTO users(email,password_hash,role,status,created_at) VALUES (?,?,?,?,?)",
            [
                (PRIMARY_ADMIN_EMAIL, password_hash, "admin", "active", "now"),
                ("test-admin@example.test", password_hash, "admin", "active", "now"),
                ("target@example.test", password_hash, "user", "active", "now"),
            ],
        )
        connection.commit()
        self.primary_id = connection.execute(
            "SELECT id FROM users WHERE email=?", (PRIMARY_ADMIN_EMAIL,)
        ).fetchone()[0]
        self.admin_id = connection.execute(
            "SELECT id FROM users WHERE email=?", ("test-admin@example.test",)
        ).fetchone()[0]
        self.target_id = connection.execute(
            "SELECT id FROM users WHERE email=?", ("target@example.test",)
        ).fetchone()[0]
        connection.execute(
            """UPDATE users SET status='suspended', suspension_reason_code='custom',
               suspension_reason='stale', suspended_at='old' WHERE id=?""",
            (self.primary_id,),
        )
        for token, user_id in (("primary-token", self.primary_id), ("admin-token", self.admin_id)):
            connection.execute(
                """INSERT INTO auth_sessions(
                    token_hash,user_id,created_at,expires_at,last_seen_at
                ) VALUES (?,?,?,?,?)""",
                (hash_token(token), user_id, now_iso(), "2099-01-01T00:00:00+00:00", now_iso()),
            )
        connection.commit()
        connection.close()

    def tearDown(self) -> None:
        app_module.DB_PATH = self.previous_db_path
        self.temp_dir.cleanup()

    @staticmethod
    def request_for(token: str) -> Request:
        return Request({
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"cookie", f"guanxiang_session={token}".encode())],
            "query_string": b"",
        })

    def assert_http_error(self, operation, status_code: int) -> None:
        with self.assertRaises(HTTPException) as context:
            operation()
        self.assertEqual(status_code, context.exception.status_code)

    def test_primary_and_self_account_protection(self) -> None:
        primary_request = self.request_for("primary-token")
        other_admin_request = self.request_for("admin-token")
        listing = admin_users(other_admin_request)
        self.assertFalse(listing["can_manage_roles"])
        self.assertEqual(self.admin_id, listing["actor_user_id"])
        self.assertTrue(next(item for item in listing["items"] if item["id"] == self.primary_id)["is_primary_admin"])

        self.assert_http_error(
            lambda: update_admin_user(
                self.primary_id,
                AdminUserPatchRequest(status="suspended", suspension_reason_code="necessary"),
                other_admin_request,
            ),
            400,
        )
        self.assert_http_error(lambda: delete_admin_user(self.primary_id, other_admin_request), 400)
        self.assert_http_error(
            lambda: reset_admin_user_password(
                self.primary_id,
                AdminPasswordResetRequest(password="new-password-123"),
                other_admin_request,
            ),
            403,
        )
        self.assert_http_error(
            lambda: update_admin_user(
                self.admin_id,
                AdminUserPatchRequest(status="suspended", suspension_reason_code="necessary"),
                other_admin_request,
            ),
            400,
        )
        self.assert_http_error(
            lambda: update_admin_user(
                self.target_id,
                AdminUserPatchRequest(role="admin"),
                other_admin_request,
            ),
            403,
        )

        promoted = update_admin_user(
            self.target_id,
            AdminUserPatchRequest(role="admin"),
            primary_request,
        )
        self.assertEqual("admin", promoted["user"]["role"])
        self.assert_http_error(
            lambda: update_admin_user(
                self.primary_id,
                AdminUserPatchRequest(role="user"),
                primary_request,
            ),
            400,
        )
        self.assert_http_error(
            lambda: update_admin_user(
                self.primary_id,
                AdminUserPatchRequest(status="suspended", suspension_reason_code="necessary"),
                primary_request,
            ),
            400,
        )
        self.assert_http_error(
            lambda: reset_admin_user_password(
                self.primary_id,
                AdminPasswordResetRequest(password="new-password-123"),
                primary_request,
            ),
            400,
        )

        connection = connect(self.db_path)
        primary = connection.execute(
            "SELECT role,status,suspension_reason_code,suspension_reason,suspended_at FROM users WHERE id=?",
            (self.primary_id,),
        ).fetchone()
        connection.close()
        self.assertEqual(("admin", "active", "", "", None), tuple(primary))


if __name__ == "__main__":
    unittest.main()
