"""Account-scoped OpenAI-compatible AI configuration and secret storage."""

from __future__ import annotations

import os
import hashlib
from base64 import urlsafe_b64encode
from datetime import datetime, timezone
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken


CONFIG_KEY_ENV = "GUANXIANG_API_CONFIG_KEY"
PROVIDER_NAME = "openai-compatible"


class AIConfigError(RuntimeError):
    """Raised when an account AI configuration cannot be safely used."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_base_url(value: str) -> str:
    normalized = value.strip().rstrip("/")
    parsed = urlsplit(normalized)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("API 地址必须是没有账号密码、查询参数和片段的 http(s) 地址")
    return normalized


def normalize_model(value: str) -> str:
    normalized = value.strip()
    if not normalized or len(normalized) > 200:
        raise ValueError("模型名称不能为空，且不能超过 200 个字符")
    return normalized


def _fernet() -> Fernet:
    secret = os.getenv(CONFIG_KEY_ENV, "").strip()
    if not secret:
        raise AIConfigError("服务器尚未配置账户 API 密钥加密主密钥")
    key = urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_api_key(value: str) -> str:
    if not value.strip():
        raise AIConfigError("API Key 不能为空")
    return _fernet().encrypt(value.strip().encode("utf-8")).decode("ascii")


def decrypt_api_key(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise AIConfigError("账户 API Key 无法解密，请重新保存配置") from exc


def load_user_config(connection, user_id: int) -> dict[str, str] | None:
    row = connection.execute(
        "SELECT provider,base_url,model,api_key_encrypted,updated_at FROM ai_provider_configs WHERE user_id=?",
        (user_id,),
    ).fetchone()
    if not row:
        return None
    return {
        "provider": row["provider"],
        "base_url": row["base_url"],
        "model": row["model"],
        "api_key": decrypt_api_key(row["api_key_encrypted"]),
        "updated_at": row["updated_at"],
    }


def save_user_config(connection, user_id: int, base_url: str, model: str, api_key: str) -> None:
    connection.execute(
        """INSERT INTO ai_provider_configs(user_id,provider,base_url,model,api_key_encrypted,updated_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET
             provider=excluded.provider,
             base_url=excluded.base_url,
             model=excluded.model,
             api_key_encrypted=excluded.api_key_encrypted,
             updated_at=excluded.updated_at""",
        (user_id, PROVIDER_NAME, base_url, model, encrypt_api_key(api_key), now_iso()),
    )


def delete_user_config(connection, user_id: int) -> None:
    connection.execute("DELETE FROM ai_provider_configs WHERE user_id=?", (user_id,))
