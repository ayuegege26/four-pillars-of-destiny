import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from api import ai
from api.ai_config import (
    CONFIG_KEY_ENV,
    decrypt_api_key,
    delete_user_config,
    encrypt_api_key,
    load_user_config,
    normalize_base_url,
    normalize_model,
    save_user_config,
)
from api.db import connect, initialize


class AIConfigTests(unittest.TestCase):
    def test_secret_round_trip_is_not_plaintext(self) -> None:
        with patch.dict(os.environ, {CONFIG_KEY_ENV: "test-master-key"}):
            encrypted = encrypt_api_key("sk-account-secret")
            self.assertNotIn("sk-account-secret", encrypted)
            self.assertEqual("sk-account-secret", decrypt_api_key(encrypted))

    def test_account_config_round_trip_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            connection = connect(os.path.join(directory, "test.db"))
            initialize(connection)
            connection.execute(
                "INSERT INTO users(email,password_hash,role,created_at) VALUES (?,?,?,?)",
                ("user@example.test", "hash", "user", "now"),
            )
            connection.commit()
            with patch.dict(os.environ, {CONFIG_KEY_ENV: "test-master-key"}):
                save_user_config(connection, 1, "https://example.test/v1", "custom-model", "sk-secret")
                connection.commit()
                config = load_user_config(connection, 1)
                self.assertEqual("https://example.test/v1", config["base_url"])
                self.assertEqual("custom-model", config["model"])
                self.assertEqual("sk-secret", config["api_key"])
                raw = connection.execute("SELECT api_key_encrypted FROM ai_provider_configs WHERE user_id=1").fetchone()[0]
                self.assertNotIn("sk-secret", raw)
                delete_user_config(connection, 1)
                connection.commit()
                self.assertIsNone(load_user_config(connection, 1))
            connection.close()

    def test_old_analysis_schema_is_migrated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            connection = connect(os.path.join(directory, "old.db"))
            connection.execute(
                """CREATE TABLE ai_analyses (
                   id INTEGER PRIMARY KEY, history_id INTEGER NOT NULL, user_id INTEGER,
                   guest_token_hash TEXT, model TEXT NOT NULL, prompt_version TEXT NOT NULL,
                   school_weights_json TEXT NOT NULL DEFAULT '{}', request_json TEXT NOT NULL,
                   response_json TEXT, raw_text TEXT, prompt_tokens INTEGER,
                   completion_tokens INTEGER, total_tokens INTEGER, status TEXT NOT NULL,
                   error TEXT, created_at TEXT NOT NULL)"""
            )
            initialize(connection)
            columns = {row[1] for row in connection.execute("PRAGMA table_info(ai_analyses)")}
            self.assertIn("analysis_contract_json", columns)
            self.assertTrue(connection.execute("SELECT name FROM sqlite_master WHERE name='ai_provider_configs'").fetchone())
            connection.close()

    def test_provider_request_can_use_account_model_and_endpoint(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"choices":[{"message":{"content":"OK"}}]}'

        with patch("api.ai.urlopen", return_value=FakeResponse()) as mocked:
            result = ai.test_provider({
                "base_url": "https://provider.example/v1",
                "model": "account-model",
                "api_key": "account-key",
            })
        self.assertTrue(result["ok"])
        self.assertEqual("account-model", result["model"])
        self.assertEqual("https://provider.example/v1/chat/completions", mocked.call_args.args[0].full_url)
        self.assertEqual("Bearer account-key", mocked.call_args.args[0].headers["Authorization"])

    def test_config_validation_rejects_credentials_in_url(self) -> None:
        with self.assertRaises(ValueError):
            normalize_base_url("https://user:pass@example.test/v1")
        self.assertEqual("https://example.test/v1", normalize_base_url("https://example.test/v1/"))
        self.assertEqual("account-model", normalize_model(" account-model "))


if __name__ == "__main__":
    unittest.main()
