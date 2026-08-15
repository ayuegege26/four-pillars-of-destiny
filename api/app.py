"""HTTP API for deterministic charts, direct AI analysis, and private history."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

from . import ai, ai_config
from .auth import (
    GUEST_COOKIE, PRIMARY_ADMIN_EMAIL, SESSION_COOKIE, clear_session, current_user,
    ensure_guest_token, hash_password, hash_token, is_admin, is_primary_admin,
    issue_session, now_iso, verify_password,
)
from .charting import LOCATION_PROFILES, build_chart, build_unknown_time_chart
from .db import DEFAULT_DB_PATH, connect, fetch_all, fetch_one, initialize
from .retrieval import configured_embedding_model, embedding_provider, normalize_search_text, search_reference_chunks


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("GUANXIANG_DB", str(DEFAULT_DB_PATH)))
WEB_DIST = ROOT / "web" / "dist"
app = FastAPI(title="观象 · 传统历法研究 API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)


class ChartRequest(BaseModel):
    year: int = Field(ge=1901, le=2100)
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)
    hour: int | None = Field(default=None, ge=0, le=23)
    minute: int | None = Field(default=None, ge=0, le=59)
    time_unknown: bool = False
    gender: Literal["male", "female", "unspecified"] = "unspecified"
    timezone: str = Field(default="Asia/Shanghai", min_length=1, max_length=64)
    location: str = Field(default="", max_length=120)
    true_solar_time: bool = False
    calendar: Literal["gregorian", "lunar"] = "gregorian"
    leap_month: bool = False
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("timezone")
    @classmethod
    def timezone_must_be_plausible(cls, value: str) -> str:
        if "/" not in value and value not in {"UTC", "GMT"}:
            raise ValueError("请使用 IANA 时区，例如 Asia/Shanghai")
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"无法识别时区 {value}") from exc
        return value

    @model_validator(mode="after")
    def coordinates_must_be_a_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("纬度和经度必须同时提供")
        if self.time_unknown and (self.hour is not None or self.minute is not None):
            raise ValueError("时辰未知时不应同时提供小时或分钟")
        if not self.time_unknown and (self.hour is None or self.minute is None):
            raise ValueError("请填写小时和分钟，或勾选出生时辰未知")
        if self.time_unknown and self.true_solar_time:
            raise ValueError("时辰未知时不能应用真太阳时校正")
        return self


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    username: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=8, max_length=256)
    remember_device: bool = True

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("请输入有效邮箱")
        return value

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if len(value) < 2 or len(value) > 32 or "@" in value or any(char.isspace() for char in value):
            raise ValueError("用户名需为 2-32 个字符，不能包含空格或 @")
        return value.casefold()


class LoginRequest(BaseModel):
    # Kept as ``email`` for backward-compatible clients; it now accepts either
    # an email address or a username.
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=8, max_length=256)
    remember_device: bool = True

    @field_validator("email")
    @classmethod
    def valid_identifier(cls, value: str) -> str:
        value = value.strip()
        if not value or any(char.isspace() for char in value):
            raise ValueError("请输入邮箱或用户名")
        return value


class AccountProfileRequest(BaseModel):
    username: str | None = Field(default=None, max_length=32)

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if len(value) < 2 or len(value) > 32 or "@" in value or any(char.isspace() for char in value):
            raise ValueError("用户名需为 2-32 个字符，不能包含空格或 @")
        return value.casefold()


class AIAnalyzeRequest(BaseModel):
    history_id: int = Field(gt=0)
    question: str = Field(default="请用通俗语言说明这张盘的结构，并保留不确定性。", max_length=2000)
    previous_analysis: dict[str, Any] | None = None
    max_tokens: int | None = Field(default=None, ge=1, le=120000)
    external_processing_consent: bool = False


class AIConfigRequest(BaseModel):
    base_url: str = Field(default=ai.DEEPSEEK_BASE_URL, min_length=8, max_length=500)
    model: str = Field(default=ai.DEEPSEEK_MODEL, min_length=1, max_length=200)
    api_key: str | None = Field(default=None, max_length=4096)
    clear_api_key: bool = False

    @field_validator("base_url")
    @classmethod
    def base_url_is_safe(cls, value: str) -> str:
        return ai_config.normalize_base_url(value)

    @field_validator("model")
    @classmethod
    def model_is_valid(cls, value: str) -> str:
        return ai_config.normalize_model(value)


SUSPENSION_REASON_LABELS = {
    "improper_use": "不正当使用账户",
    "owner_request": "应账号所有者要求",
    "necessary": "其他必要原因",
    "custom": "管理员手动填写",
}
SUSPENSION_CONTACT = "ayuegege26@gmail.com"


class AdminUserPatchRequest(BaseModel):
    role: Literal["user", "admin"] | None = None
    status: Literal["active", "suspended"] | None = None
    ai_analysis_enabled: bool | None = None
    suspension_reason_code: Literal["improper_use", "owner_request", "necessary", "custom"] | None = None
    suspension_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def custom_reason_is_explicit(self):
        if self.suspension_reason_code == "custom" and not (self.suspension_reason or "").strip():
            raise ValueError("手动填写停用原因时，原因内容不能为空")
        return self


class AdminPasswordResetRequest(BaseModel):
    password: str = Field(min_length=8, max_length=256)


class ChartReferenceRequest(BaseModel):
    """A deterministic chart payload used only to locate source passages."""

    chart: dict[str, Any]
    limit: int = Field(default=8, ge=1, le=12)
    system: Literal["bazi", "xingming", "calendar", "all"] = "bazi"


def _chart_reference_field_terms(chart: dict[str, Any]) -> list[tuple[str, str]]:
    """Build a transparent retrieval query without interpreting the chart."""
    day_master = chart.get("day_master") if isinstance(chart.get("day_master"), dict) else {}
    pillars = chart.get("pillars") if isinstance(chart.get("pillars"), list) else []
    elements = chart.get("elements") if isinstance(chart.get("elements"), list) else []
    kong_wang = chart.get("kong_wang") if isinstance(chart.get("kong_wang"), dict) else {}
    shen_sha = chart.get("shen_sha") if isinstance(chart.get("shen_sha"), dict) else {}

    terms: list[tuple[str, str]] = []
    stem = str(day_master.get("stem", "")).strip()
    element = str(day_master.get("wuxing", "")).strip()
    if stem:
        terms.append(("日主", f"{stem}{element}"))
    if len(pillars) > 1 and isinstance(pillars[1], dict):
        month = pillars[1]
        terms.append(("月令", f"{month.get('value', '')}月 {month.get('branch', '')}月"))
    values = [str(item.get("value", "")).strip() for item in pillars if isinstance(item, dict) and item.get("value")]
    if values:
        terms.append(("四柱", "四柱" + " ".join(values)))
    element_summary = [f"{item.get('name', '')}{item.get('count', '')}" for item in elements if isinstance(item, dict) and item.get("name")]
    if element_summary:
        terms.append(("五行", "五行 " + " ".join(element_summary)))
    na_yin = [str(item.get("na_yin", "")).strip() for item in pillars if isinstance(item, dict) and item.get("na_yin")]
    if na_yin:
        terms.append(("纳音", "纳音 " + " ".join(na_yin)))
    auxiliary = sorted({
        str(value).strip()
        for item in pillars
        if isinstance(item, dict)
        for value in (item.get("auxiliary_relations") or item.get("hidden_stem_relations") or [])
        if str(value).strip()
    })
    if auxiliary:
        terms.append(("副星", "副星 " + " ".join(auxiliary)))
    xing_yun = sorted({
        str(item.get("xing_yun") or item.get("di_shi") or "").strip()
        for item in pillars
        if isinstance(item, dict) and str(item.get("xing_yun") or item.get("di_shi") or "").strip()
    })
    if xing_yun:
        # “星运” is a modern presentation label. Classical sources normally
        # describe the same sequence as 十二长生 or 生旺死绝.
        terms.append(("星运", "星运 十二长生 " + " ".join(xing_yun)))
    self_seat = sorted({
        str(item.get("self_seat", "")).strip()
        for item in pillars
        if isinstance(item, dict) and str(item.get("self_seat", "")).strip()
    })
    if self_seat:
        self_seat_pairs = [
            f"{item.get('value', '')}{item.get('self_seat', '')}"
            for item in pillars
            if isinstance(item, dict) and item.get("value") and item.get("self_seat")
        ]
        terms.append(("自坐", "自坐 " + " ".join(self_seat_pairs)))
    empty_branches = [str(value).strip() for value in kong_wang.values() if value]
    if empty_branches:
        terms.append(("空亡", "空亡 " + " ".join(empty_branches)))
    hits = shen_sha.get("items") if isinstance(shen_sha.get("items"), list) else []
    names = [str(item.get("name", "")).strip() for item in hits if isinstance(item, dict) and item.get("name")]
    if names:
        terms.append(("神煞", "神煞 " + " ".join(names)))
    return terms


def chart_reference_query(chart: dict[str, Any]) -> tuple[str, list[str]]:
    """Build a transparent retrieval query without interpreting the chart."""
    terms = _chart_reference_field_terms(chart)
    # Labels are kept in the response for auditability. Include every
    # deterministic reference field, while capping the query sent to the
    # retriever so a long shen-sha list cannot dominate the request.
    query = "；".join(value for _, value in terms)[:500]
    return query, [value for _, value in terms]


def _reference_field_matches(snippet: str, fields: list[tuple[str, str]]) -> list[str]:
    """Identify direct text overlap only; semantic similarity remains explicitly unlabeled."""
    source = normalize_search_text(snippet)
    matches: list[str] = []
    for label, query in fields:
        normalized_query = normalize_search_text(query)
        values = normalized_query.split(maxsplit=1)
        candidates = values[1:] if len(values) > 1 else values
        if label == "日主":
            day_master = normalized_query.split(maxsplit=1)[-1]
            if day_master in source and any(marker in source for marker in ("日主", "日元", "日干")):
                matches.append(label)
            continue
        if label == "四柱":
            pairs = re.findall(r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]", normalized_query)
            hits = sum(pair in source for pair in pairs)
            # One pillar is common in examples. Treat a passage as direct
            # evidence for this specific four-pillar chart only when it gives
            # enough actual pairs in an explicit chart framework.
            if hits >= 4 or (hits >= 2 and any(marker in source for marker in ("四柱", "八字", "命造"))):
                matches.append(label)
            continue
        elif label == "月令":
            candidates = re.findall(r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]月|[子丑寅卯辰巳午未申酉戌亥]月", normalized_query)
            if any(candidate in source for candidate in candidates) and any(marker in source for marker in ("月令", "提纲", "月支", "生于")):
                matches.append(label)
            continue
        elif label == "纳音":
            candidates = [value for value in normalized_query.split()[1:] if len(value) >= 2]
            if "纳音" in source and any(candidate in source for candidate in candidates):
                matches.append(label)
            continue
        elif label == "副星":
            candidates = [value for value in normalized_query.split()[1:] if len(value) >= 2]
            hits = {candidate for candidate in candidates if candidate in source}
            if len(hits) >= 2 and any(marker in source for marker in ("副星", "十神", "藏干", "人元", "官杀", "财星", "印星", "食伤")):
                matches.append(label)
            continue
        elif label == "空亡":
            candidates = re.findall(r"[子丑寅卯辰巳午未申酉戌亥]{2}", normalized_query)
            if "空亡" in source and any(candidate in source for candidate in candidates):
                matches.append(label)
            continue
        elif label == "神煞":
            candidates = [value for value in normalized_query.split()[1:] if len(value) >= 2]
            hits = {candidate for candidate in candidates if candidate in source}
            if hits and ("神煞" in source or len(hits) >= 2):
                matches.append(label)
            continue
        elif label == "星运":
            stages = [
                candidate for candidate in normalized_query.split()
                if candidate in {"长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养"}
            ]
            # A source must name the classical stage framework and at least
            # two present stages. This avoids treating a random “墓” as a
            # field-level reference for the chart.
            has_framework = any(marker in source for marker in ("十二长生", "寄生十二宫", "生旺死绝"))
            if has_framework and sum(stage in source for stage in stages) >= 2:
                matches.append(label)
            continue
        elif label == "自坐":
            pairs = re.findall(r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]", normalized_query)
            # “自坐” by itself is a general discussion. It is direct evidence
            # for this chart only alongside one of its actual pillar pairs.
            if "自坐" in source and any(pair in source for pair in pairs):
                matches.append(label)
            continue
        if any(candidate and candidate in source for candidate in candidates):
            matches.append(label)
    return matches or ["综合盘面字段"]


def _select_diverse_chart_references(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Prefer references that directly cover fields not yet represented.

    This is selection of source passages only.  It does not score a chart or
    turn passages into conclusions.
    """
    remaining = list(items)
    selected: list[dict[str, Any]] = []
    covered: set[str] = set()
    selected_documents: set[str] = set()
    selected_sources: set[str] = set()
    while remaining and len(selected) < limit:
        def rank(item: dict[str, Any]) -> tuple[int, int, int, float, int]:
            labels = set(item.get("matched_fields", [])) - {"综合盘面字段"}
            source_id = str(item.get("source_id", ""))
            return (
                len(labels - covered),
                # Once equally useful passages are available, choose a
                # different source work/version before taking another page
                # from one already represented.  This keeps the panel useful
                # as a multi-source reading shelf rather than a single-book
                # excerpt list; it never outranks uncovered direct fields.
                int(bool(source_id and source_id not in selected_sources)),
                len(labels),
                float(item.get("score", 0)),
                int(item.get("chunk_id", 0)),
            )

        best = max(remaining, key=rank)
        remaining.remove(best)
        external_id = str(best.get("external_id", ""))
        if external_id and external_id in selected_documents:
            continue
        selected.append(best)
        if external_id:
            selected_documents.add(external_id)
        source_id = str(best.get("source_id", ""))
        if source_id:
            selected_sources.add(source_id)
        covered.update(set(best.get("matched_fields", [])) - {"综合盘面字段"})
    return selected


def _db():
    if not DB_PATH.exists():
        raise HTTPException(status_code=503, detail="数据库尚未建立，请先运行 python scripts/seed_db.py")
    connection = connect(DB_PATH)
    initialize(connection)
    return connection


def _counts(connection) -> dict[str, int]:
    tables = ("source_documents", "terms", "solar_terms", "calendar_rows", "content_tracks", "knowledge_schools", "knowledge_rules", "reference_documents", "reference_chunks")
    return {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}


def _json_row(row, fields: tuple[str, ...]) -> dict[str, Any]:
    item = dict(row)
    for field in fields:
        if field in item:
            item[field.removesuffix("_json")] = json.loads(item.pop(field))
    return item


def _identity(connection, request: Request, response: Response, create_guest: bool = False) -> tuple[Any, str | None]:
    user = current_user(connection, request)
    if user:
        if str(user["status"] or "active") != "active":
            raise _suspended_exception(user)
        return user, None
    token = ensure_guest_token(request, response) if create_guest else request.cookies.get(GUEST_COOKIE)
    return None, hash_token(token) if token else None


def _history_accessible(connection, history_id: int, request: Request, response: Response):
    user, guest_hash = _identity(connection, request, response, create_guest=False)
    row = fetch_one(connection, "SELECT * FROM chart_history WHERE id=?", (history_id,))
    if not row:
        raise HTTPException(status_code=404, detail="历史记录不存在")
    if is_admin(user) or (user and row["user_id"] == user["id"]) or (not user and guest_hash and row["guest_token_hash"] == guest_hash):
        return row, user, guest_hash
    raise HTTPException(status_code=404, detail="历史记录不存在或不可访问")


def _require_user(connection, request: Request):
    user = current_user(connection, request)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录账户")
    return user


def _suspended_exception(user) -> HTTPException:
    reason_code = str(user["suspension_reason_code"] or "necessary")
    reason = str(user["suspension_reason"] or "").strip()
    return HTTPException(
        status_code=403,
        detail={
            "code": "account_suspended",
            "message": "账户已停用",
            "reason_code": reason_code,
            "reason_label": SUSPENSION_REASON_LABELS.get(reason_code, "账户已停用"),
            "reason": reason,
            "suspended_at": user["suspended_at"],
            "contact": SUSPENSION_CONTACT,
        },
    )


def _require_active_user(connection, request: Request):
    user = _require_user(connection, request)
    if str(user["status"] or "active") != "active":
        raise _suspended_exception(user)
    return user


def _require_admin(connection, request: Request):
    user = _require_active_user(connection, request)
    if not is_admin(user):
        raise HTTPException(status_code=403, detail="仅管理员可以执行此操作")
    return user


def _require_ai_permission(user) -> None:
    if user and not bool(user["ai_analysis_enabled"]):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "ai_analysis_disabled",
                "message": "管理员已关闭该账户的 AI 分析权限，目前只能使用排盘功能",
            },
        )


def _user_payload(user) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user["email"],
        "username": user["username"],
        "role": user["role"],
        "status": user["status"],
        "ai_analysis_enabled": bool(user["ai_analysis_enabled"]),
        "suspension_reason_code": user["suspension_reason_code"] or None,
        "suspension_reason": user["suspension_reason"] or None,
        "suspended_at": user["suspended_at"],
        "created_at": user["created_at"],
        "last_login_at": user["last_login_at"],
    }


def _admin_user_item(row) -> dict[str, Any]:
    item = _user_payload(row)
    item.update({
        "is_primary_admin": is_primary_admin(row),
        "chart_count": int(row["chart_count"] or 0),
        "ai_analysis_count": int(row["ai_analysis_count"] or 0),
    })
    return item


def _active_admin_count(connection) -> int:
    return int(connection.execute(
        "SELECT COUNT(*) FROM users WHERE role='admin' AND status='active'"
    ).fetchone()[0])


def _provider_config_for_user(connection, user) -> dict[str, str] | None:
    if not user:
        return None
    try:
        return ai_config.load_user_config(connection, user["id"])
    except ai_config.AIConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _ai_config_summary(connection, user) -> dict[str, Any]:
    saved = _provider_config_for_user(connection, user)
    if saved:
        return {
            "configured": True,
            "source": "account",
            "provider": saved["provider"],
            "base_url": saved["base_url"],
            "model": saved["model"],
            "api_key_set": True,
            "updated_at": saved["updated_at"],
        }
    return {
        "configured": bool(os.getenv("DEEPSEEK_API_KEY", "").strip()),
        "source": "server" if os.getenv("DEEPSEEK_API_KEY", "").strip() else "none",
        "provider": ai_config.PROVIDER_NAME,
        "base_url": ai.DEEPSEEK_BASE_URL,
        "model": ai.DEEPSEEK_MODEL,
        "api_key_set": bool(os.getenv("DEEPSEEK_API_KEY", "").strip()),
        "updated_at": None,
    }


def _history_item(row, include_chart: bool = False) -> dict[str, Any]:
    input_data = json.loads(row["input_json"])
    time_label = "时辰未知" if input_data.get("time_unknown") else f"{int(input_data.get('hour', 0)):02d}:{int(input_data.get('minute', 0)):02d}"
    item = {
        "id": row["id"], "created_at": row["created_at"], "source": row["source"], "user_id": row["user_id"],
        "input": input_data,
        "label": f"{input_data.get('year', '')}-{int(input_data.get('month', 0)):02d}-{int(input_data.get('day', 0)):02d} {time_label}",
    }
    if include_chart:
        item["chart"] = json.loads(row["chart_json"])
    return item


@app.get("/api/health")
def health() -> dict:
    connection = _db()
    try:
        return {"ok": True, "service": "guanxiang-api", "database": str(DB_PATH), "counts": _counts(connection)}
    finally:
        connection.close()


@app.get("/api/overview")
def overview() -> dict:
    connection = _db()
    try:
        example = fetch_one(connection, "SELECT chart_json FROM chart_examples ORDER BY id LIMIT 1")
        sources = fetch_all(connection, "SELECT id, title, provider, kind, license, url, local_path, sha256 FROM source_documents ORDER BY title")
        tracks = fetch_all(connection, "SELECT slug, title, stage, status, description, next_action FROM content_tracks ORDER BY id")
        return {"counts": _counts(connection), "sources": [dict(row) for row in sources], "tracks": [dict(row) for row in tracks], "example_chart": json.loads(example["chart_json"]) if example else None}
    finally:
        connection.close()


@app.get("/api/terms")
def terms(q: str | None = Query(default=None, max_length=80), category: str | None = Query(default=None, max_length=40), system: str | None = Query(default=None, max_length=24), limit: int = Query(default=200, ge=1, le=200)) -> dict:
    connection = _db()
    try:
        clauses, parameters = [], []
        if q:
            clauses.append("(name LIKE ? OR definition LIKE ? OR interpretation LIKE ? OR aliases_json LIKE ?)")
            parameters.extend([f"%{q}%"] * 4)
        if category:
            clauses.append("category=?"); parameters.append(category)
        if system:
            clauses.append("system=?"); parameters.append(system)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = fetch_all(connection, f"SELECT slug,name,aliases_json,category,system,definition,interpretation,source_id FROM terms {where} ORDER BY category,id LIMIT ?", [*parameters, limit])
        total = connection.execute(f"SELECT COUNT(*) FROM terms {where}", parameters).fetchone()[0]
        return {"items": [_json_row(row, ("aliases_json",)) for row in rows], "total": total}
    finally:
        connection.close()


@app.get("/api/knowledge/schools")
def knowledge_schools(domain: str | None = Query(default=None)) -> dict:
    connection = _db()
    try:
        rows = fetch_all(connection, "SELECT * FROM knowledge_schools " + ("WHERE domain=? " if domain else "") + "ORDER BY domain, default_weight DESC", (domain,) if domain else ())
        return {"items": [_json_row(row, ("focus_json", "cautions_json")) for row in rows]}
    finally:
        connection.close()


@app.get("/api/knowledge/rules")
def knowledge_rules(school_id: str | None = Query(default=None), limit: int = Query(default=100, ge=1, le=200)) -> dict:
    connection = _db()
    try:
        where, args = ("WHERE school_id=?", [school_id]) if school_id else ("", [])
        rows = fetch_all(connection, f"SELECT * FROM knowledge_rules {where} ORDER BY school_id,id LIMIT ?", [*args, limit])
        return {"items": [_json_row(row, ("procedure_json", "tags_json")) for row in rows]}
    finally:
        connection.close()


@app.get("/api/solar-terms")
def solar_terms() -> dict:
    connection = _db()
    try:
        return {"items": [dict(row) for row in fetch_all(connection, "SELECT ordinal,name,pinyin,season,month FROM solar_terms ORDER BY ordinal")]}
    finally:
        connection.close()


@app.get("/api/locations")
def locations() -> dict:
    fields = ("id", "name", "latitude", "longitude", "timezone")
    return {"items": [{field: profile[field] for field in fields} for profile in LOCATION_PROFILES]}


@app.get("/api/sources")
def sources() -> dict:
    connection = _db()
    try:
        return {"items": [dict(row) for row in fetch_all(connection, "SELECT id,title,provider,kind,license,url,local_path,sha256,accessed_at,notes FROM source_documents ORDER BY provider,title")]}
    finally:
        connection.close()


@app.get("/api/references/status")
def reference_status() -> dict:
    """Report the independently indexed corpus and embedding provenance."""
    connection = _db()
    try:
        documents = connection.execute("SELECT COUNT(*) FROM reference_documents").fetchone()[0]
        chunks = connection.execute("SELECT COUNT(*) FROM reference_chunks").fetchone()[0]
        system_counts: dict[str, dict[str, int]] = {}
        document_rows = connection.execute("SELECT id,metadata_json FROM reference_documents").fetchall()
        for row in document_rows:
            try:
                system = json.loads(row["metadata_json"] or "{}").get("system", "bazi")
            except (TypeError, ValueError, json.JSONDecodeError):
                system = "bazi"
            bucket = system_counts.setdefault(str(system), {"documents": 0, "chunks": 0})
            bucket["documents"] += 1
            bucket["chunks"] += connection.execute(
                "SELECT COUNT(*) FROM reference_chunks WHERE document_id=?", (row["id"],)
            ).fetchone()[0]
        models = [row[0] for row in connection.execute(
            "SELECT DISTINCT embedding_model FROM reference_chunks WHERE embedding_model <> '' ORDER BY embedding_model"
        ).fetchall()]
        configured_model = configured_embedding_model()
        return {
            "documents": documents, "chunks": chunks, "systems": system_counts, "indexed_embedding_models": models,
            "query_embedding_model": configured_model,
            "semantic_search_ready": bool(models) and all(model != "hash-fallback-384" for model in models) and configured_model in models,
            "separate_from_ai_analysis": True,
        }
    finally:
        connection.close()


@app.get("/api/references/search")
def reference_search(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=8, ge=1, le=50),
    mode: Literal["lexical", "vector", "hybrid"] = "hybrid",
    system: Literal["bazi", "xingming", "calendar", "all"] = "bazi",
) -> dict:
    """Search the indexed source corpus; results are references, never conclusions."""
    connection = _db()
    try:
        try:
            embedder, _ = embedding_provider() if mode in {"vector", "hybrid"} else (None, "hash-fallback-384")
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=f"古籍向量检索不可用：{exc}") from exc
        systems = None if system == "all" else (system,)
        return search_reference_chunks(connection, q.strip(), limit=limit, mode=mode, embedder=embedder, systems=systems)
    finally:
        connection.close()


@app.post("/api/references/chart")
def chart_references(payload: ChartReferenceRequest) -> dict:
    """Find cited passages for a deterministic chart, never an interpretation."""
    query, terms = chart_reference_query(payload.chart)
    field_terms = _chart_reference_field_terms(payload.chart)
    if not query:
        raise HTTPException(status_code=422, detail="命盘缺少可用于检索的确定性字段")
    connection = _db()
    try:
        indexed_models = [row[0] for row in connection.execute(
            "SELECT DISTINCT embedding_model FROM reference_chunks WHERE embedding_model <> ''"
        ).fetchall()]
        configured_model = configured_embedding_model()
        use_semantic = (
            configured_model != "hash-fallback-384"
            and configured_model in indexed_models
            and all(model != "hash-fallback-384" for model in indexed_models)
        )
        try:
            embedder, _ = embedding_provider() if use_semantic else (None, "hash-fallback-384")
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=f"古籍向量检索不可用：{exc}") from exc
        mode = "hybrid" if use_semantic else "lexical"
        systems = None if payload.system == "all" else (payload.system,)
        # The full-chart query retains semantic context.  Individual lexical
        # searches give smaller fields a chance to surface their own sources.
        result = search_reference_chunks(
            connection, query, limit=max(payload.limit * 3, 18), mode=mode, embedder=embedder, systems=systems,
            max_per_document=1,
        )
        candidates: dict[tuple[str, int], dict[str, Any]] = {}
        for item in result["items"]:
            item["matched_fields"] = _reference_field_matches(item["snippet"], field_terms)
            candidates[(item["external_id"], item["ordinal"])] = item

        # The whole-chart query can already contain a direct match for a
        # field whose compact standalone query is unnatural in classical
        # prose (for example a concrete “某柱自坐某阶段”). Count that evidence
        # before running the narrower supplemental searches, so the UI does
        # not incorrectly claim that the corpus lacks a passage it is about
        # to display.
        direct_keys_by_field: dict[str, set[tuple[str, int]]] = {
            label: {
                key for key, item in candidates.items()
                if label in item.get("matched_fields", [])
            }
            for label, _ in field_terms
        }
        field_searches: dict[str, int] = {}
        for label, field_query in field_terms:
            field_result = search_reference_chunks(
                # A strict direct-match test may sit below broad lexical
                # matches. Inspect a bounded wider set before telling the
                # reader that this field has no direct source passage.
                connection, field_query, limit=12, mode="lexical", systems=systems, max_per_document=1,
            )
            direct_keys = direct_keys_by_field[label]
            for item in field_result["items"]:
                direct_labels = _reference_field_matches(item["snippet"], field_terms)
                if label not in direct_labels:
                    continue
                item["matched_fields"] = direct_labels
                key = (item["external_id"], item["ordinal"])
                existing = candidates.get(key)
                if existing:
                    existing["matched_fields"] = sorted(set(existing["matched_fields"]) | set(direct_labels))
                    existing["score"] = max(existing["score"], item["score"])
                else:
                    candidates[key] = item
                direct_keys.add(key)
            field_searches[label] = len(direct_keys)
        result["items"] = _select_diverse_chart_references(list(candidates.values()), payload.limit)
        direct_fields = sorted({
            field
            for item in result["items"]
            for field in item.get("matched_fields", [])
            if field != "综合盘面字段"
        })
        result.update({
            "query_terms": terms,
            "field_searches": field_searches,
            "reference_summary": {
                "passage_count": len(result["items"]),
                "source_count": len({str(item.get("source_id", "")) for item in result["items"] if item.get("source_id")}),
                "direct_fields": direct_fields,
            },
            "source": "deterministic_chart_fields",
            "separate_from_ai_analysis": True,
            "notice": "以下为按盘面确定性字段检索到的原文参考，不构成对这张盘的自动判断。",
        })
        return result
    finally:
        connection.close()


@app.get("/api/content/tracks")
def content_tracks() -> dict:
    connection = _db()
    try:
        return {"items": [dict(row) for row in fetch_all(connection, "SELECT slug,title,stage,status,description,next_action FROM content_tracks ORDER BY id")]}
    finally:
        connection.close()


@app.get("/api/calendar/{gregorian_date}")
def calendar_lookup(gregorian_date: date) -> dict:
    connection = _db()
    try:
        rows = fetch_all(connection, "SELECT source_id,gregorian_date,ganzhi_year,zodiac,lunar_month,lunar_day,weekday,solar_term,is_leap_month,year_boundary FROM calendar_rows WHERE gregorian_date=? ORDER BY source_id", (gregorian_date.isoformat(),))
        return {"date": gregorian_date.isoformat(), "items": [dict(row) for row in rows]}
    finally:
        connection.close()


@app.get("/api/examples/{slug}")
def example_chart(slug: str) -> dict:
    connection = _db()
    try:
        row = fetch_one(connection, "SELECT * FROM chart_examples WHERE slug=?", (slug,))
        if not row:
            raise HTTPException(status_code=404, detail="示例命盘不存在")
        return {"slug": row["slug"], "title": row["title"], "description": row["description"], "input": json.loads(row["input_json"]), "chart": json.loads(row["chart_json"])}
    finally:
        connection.close()


def _calculate(payload: ChartRequest) -> dict:
    try:
        if payload.calendar == "gregorian":
            date(payload.year, payload.month, payload.day)
            if payload.leap_month:
                raise ValueError("公历输入不能标记闰月")
        values = payload.model_dump()
        if payload.time_unknown:
            values.pop("hour", None)
            values.pop("minute", None)
            values.pop("time_unknown", None)
            values.pop("true_solar_time", None)
            return build_unknown_time_chart(**values)
        values.pop("time_unknown", None)
        return build_chart(**values)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"日期或输入无效：{exc}") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"排盘失败，请检查日期和时间：{exc}") from exc


@app.post("/api/chart")
def create_chart(payload: ChartRequest, request: Request = None, response: Response = None) -> dict:
    chart = _calculate(payload)
    if request is None or response is None:  # direct unit-test / library call
        return {"ok": True, "chart": chart}
    connection = _db()
    try:
        user, guest_hash = _identity(connection, request, response, create_guest=True)
        created_at = now_iso()
        cursor = connection.execute(
            "INSERT INTO chart_history(user_id,guest_token_hash,created_at,input_json,chart_json,source) VALUES (?, ?, ?, ?, ?, 'chart')",
            (user["id"] if user else None, guest_hash, created_at, json.dumps(payload.model_dump(), ensure_ascii=False), json.dumps(chart, ensure_ascii=False)),
        )
        connection.commit()
        return {"ok": True, "chart": chart, "history_id": cursor.lastrowid}
    finally:
        connection.close()


@app.post("/api/auth/register")
def register(payload: RegisterRequest, request: Request, response: Response) -> dict:
    connection = _db()
    try:
        admin_email = os.getenv("GUANXIANG_ADMIN_EMAIL", "").strip().lower()
        role = "admin" if payload.email == PRIMARY_ADMIN_EMAIL or (admin_email and payload.email == admin_email) else "user"
        try:
            cursor = connection.execute(
                "INSERT INTO users(email,username,password_hash,role,created_at) VALUES (?, ?, ?, ?, ?)",
                (payload.email, payload.username, hash_password(payload.password), role, now_iso()),
            )
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc).upper():
                raise HTTPException(status_code=409, detail="该邮箱或用户名已注册") from exc
            raise
        issue_session(connection, response, cursor.lastrowid, payload.remember_device)
        connection.commit()
        user = fetch_one(connection, "SELECT * FROM users WHERE id=?", (cursor.lastrowid,))
        return {"user": _user_payload(user)}
    finally:
        connection.close()


@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response) -> dict:
    connection = _db()
    try:
        user = fetch_one(
            connection,
            "SELECT * FROM users WHERE lower(email)=lower(?) "
            "OR (username IS NOT NULL AND lower(username)=lower(?)) LIMIT 1",
            (payload.email, payload.email),
        )
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="邮箱或密码错误")
        if str(user["status"] or "active") != "active":
            raise _suspended_exception(user)
        connection.execute("UPDATE users SET last_login_at=? WHERE id=?", (now_iso(), user["id"]))
        issue_session(connection, response, user["id"], payload.remember_device)
        connection.commit()
        refreshed = fetch_one(connection, "SELECT * FROM users WHERE id=?", (user["id"],))
        return {"user": _user_payload(refreshed)}
    finally:
        connection.close()


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict:
    connection = _db()
    try:
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            connection.execute("DELETE FROM auth_sessions WHERE token_hash=?", (hash_token(token),))
            connection.commit()
        clear_session(response)
        return {"ok": True}
    finally:
        connection.close()


@app.get("/api/auth/me")
def me(request: Request) -> dict:
    connection = _db()
    try:
        user = current_user(connection, request)
        return {"user": _user_payload(user) if user else None, "tier": "registered" if user else "guest", "max_tokens": ai.tier_limit(bool(user and user["status"] == "active"))}
    finally:
        connection.close()


@app.patch("/api/account/profile")
def update_account_profile(payload: AccountProfileRequest, request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        user = _require_active_user(connection, request)
        try:
            connection.execute("UPDATE users SET username=? WHERE id=?", (payload.username, user["id"]))
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc).upper():
                raise HTTPException(status_code=409, detail="该用户名已被使用") from exc
            raise
        connection.commit()
        refreshed = fetch_one(connection, "SELECT * FROM users WHERE id=?", (user["id"],))
        return {"user": _user_payload(refreshed)}
    finally:
        connection.close()


@app.get("/api/account/ai-config")
def account_ai_config(request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        user = _require_active_user(connection, request)
        return _ai_config_summary(connection, user)
    finally:
        connection.close()


@app.put("/api/account/ai-config")
def update_account_ai_config(payload: AIConfigRequest, request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        user = _require_active_user(connection, request)
        if payload.clear_api_key:
            ai_config.delete_user_config(connection, user["id"])
            connection.commit()
            return _ai_config_summary(connection, user)

        existing = _provider_config_for_user(connection, user)
        api_key = (payload.api_key or "").strip() or (existing["api_key"] if existing else "")
        if not api_key:
            raise HTTPException(status_code=400, detail="请填写 API Key，或选择清除配置以使用服务器默认设置")
        try:
            ai_config.save_user_config(
                connection, user["id"], payload.base_url, payload.model, api_key,
            )
        except ai_config.AIConfigError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        connection.commit()
        return _ai_config_summary(connection, user)
    finally:
        connection.close()


@app.post("/api/account/ai-config/test")
def test_account_ai_config(payload: AIConfigRequest, request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        user = _require_active_user(connection, request)
        existing = _provider_config_for_user(connection, user)
        api_key = (payload.api_key or "").strip() or (existing["api_key"] if existing else "")
        if not api_key:
            api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        if not api_key:
            raise HTTPException(status_code=400, detail="没有可测试的 API Key")
        try:
            return ai.test_provider({
                "base_url": payload.base_url,
                "model": payload.model,
                "api_key": api_key,
            })
        except ai.AIServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        connection.close()


@app.get("/api/admin/users")
def admin_users(request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        actor = _require_admin(connection, request)
        rows = fetch_all(connection, """
            SELECT u.id, u.email, u.username, u.role, u.status, u.ai_analysis_enabled,
                   u.suspension_reason_code, u.suspension_reason, u.suspended_at,
                   u.created_at, u.last_login_at,
                   (SELECT COUNT(*) FROM chart_history h WHERE h.user_id=u.id) AS chart_count,
                   (SELECT COUNT(*) FROM ai_analyses a WHERE a.user_id=u.id) AS ai_analysis_count
            FROM users u
            ORDER BY CASE WHEN u.role='admin' THEN 0 ELSE 1 END, u.id
        """)
        return {
            "items": [_admin_user_item(row) for row in rows],
            "can_manage_roles": is_primary_admin(actor),
            "primary_admin_email": PRIMARY_ADMIN_EMAIL,
            "actor_user_id": actor["id"],
        }
    finally:
        connection.close()


@app.patch("/api/admin/users/{user_id}")
def update_admin_user(user_id: int, payload: AdminUserPatchRequest, request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        actor = _require_admin(connection, request)
        target = fetch_one(connection, "SELECT * FROM users WHERE id=?", (user_id,))
        if not target:
            raise HTTPException(status_code=404, detail="账户不存在")
        if is_primary_admin(target) and payload.status == "suspended":
            raise HTTPException(status_code=400, detail="主管理员账户不能被停用")
        if payload.role is not None and not is_primary_admin(actor):
            raise HTTPException(status_code=403, detail="只有主管理员可以调整账户权限等级")
        if payload.role is not None and is_primary_admin(target) and payload.role != "admin":
            raise HTTPException(status_code=400, detail="主管理员账户不能降级为普通账户")
        if target["id"] == actor["id"] and payload.status == "suspended":
            raise HTTPException(status_code=400, detail="不能停用当前登录账户")
        if target["id"] == actor["id"] and (
            payload.role is not None and payload.role != target["role"]
        ):
            raise HTTPException(status_code=400, detail="不能修改当前管理员自己的角色或账户状态")

        role = payload.role or target["role"]
        status = payload.status or target["status"]
        ai_enabled = int(payload.ai_analysis_enabled if payload.ai_analysis_enabled is not None else target["ai_analysis_enabled"])
        if role == "user" and target["role"] == "admin" and target["status"] == "active" and _active_admin_count(connection) <= 1:
            raise HTTPException(status_code=400, detail="至少需要保留一名启用中的管理员")
        if status == "suspended" and target["role"] == "admin" and target["status"] == "active" and _active_admin_count(connection) <= 1:
            raise HTTPException(status_code=400, detail="不能停用最后一名启用中的管理员")

        if status == "suspended":
            reason_code = payload.suspension_reason_code or target["suspension_reason_code"]
            reason = (payload.suspension_reason if payload.suspension_reason is not None else target["suspension_reason"] or "").strip()
            if not reason_code:
                raise HTTPException(status_code=422, detail="停用账户时必须选择停用原因")
            if reason_code == "custom" and not reason:
                raise HTTPException(status_code=422, detail="手动填写停用原因时，原因内容不能为空")
            suspended_at = target["suspended_at"] or now_iso()
            suspended_by = actor["id"]
        else:
            reason_code = ""
            reason = ""
            suspended_at = None
            suspended_by = None

        connection.execute(
            """UPDATE users SET role=?, status=?, ai_analysis_enabled=?,
               suspension_reason_code=?, suspension_reason=?, suspended_at=?, suspended_by=?
               WHERE id=?""",
            (role, status, ai_enabled, reason_code, reason, suspended_at, suspended_by, user_id),
        )
        if status == "suspended":
            connection.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
        connection.commit()
        updated = fetch_one(connection, """
            SELECT u.id, u.email, u.username, u.role, u.status, u.ai_analysis_enabled,
                   u.suspension_reason_code, u.suspension_reason, u.suspended_at,
                   u.created_at, u.last_login_at,
                   (SELECT COUNT(*) FROM chart_history h WHERE h.user_id=u.id) AS chart_count,
                   (SELECT COUNT(*) FROM ai_analyses a WHERE a.user_id=u.id) AS ai_analysis_count
            FROM users u WHERE u.id=?
        """, (user_id,))
        return {"user": _admin_user_item(updated)}
    finally:
        connection.close()


@app.post("/api/admin/users/{user_id}/reset-password")
def reset_admin_user_password(user_id: int, payload: AdminPasswordResetRequest, request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        actor = _require_admin(connection, request)
        if user_id == actor["id"]:
            raise HTTPException(status_code=400, detail="请通过登录账户自行修改当前管理员密码")
        target = fetch_one(connection, "SELECT id,email FROM users WHERE id=?", (user_id,))
        if not target:
            raise HTTPException(status_code=404, detail="账户不存在")
        if is_primary_admin(target) and not is_primary_admin(actor):
            raise HTTPException(status_code=403, detail="其他管理员不能更改主管理员密码")
        connection.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(payload.password), user_id))
        connection.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
        connection.commit()
        return {"ok": True, "user_id": user_id}
    finally:
        connection.close()


@app.delete("/api/admin/users/{user_id}")
def delete_admin_user(user_id: int, request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        actor = _require_admin(connection, request)
        if user_id == actor["id"]:
            raise HTTPException(status_code=400, detail="不能删除当前登录的管理员账户")
        target = fetch_one(connection, "SELECT id,email,role,status FROM users WHERE id=?", (user_id,))
        if not target:
            raise HTTPException(status_code=404, detail="账户不存在")
        if is_primary_admin(target):
            raise HTTPException(status_code=400, detail="主管理员账户不能删除")
        if target["role"] == "admin" and target["status"] == "active" and _active_admin_count(connection) <= 1:
            raise HTTPException(status_code=400, detail="不能删除最后一名启用中的管理员")
        connection.execute("DELETE FROM ai_analyses WHERE user_id=?", (user_id,))
        connection.execute("DELETE FROM chart_history WHERE user_id=?", (user_id,))
        connection.execute("DELETE FROM ai_provider_configs WHERE user_id=?", (user_id,))
        connection.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
        connection.execute("DELETE FROM users WHERE id=?", (user_id,))
        connection.commit()
        return {"ok": True, "deleted_user_id": user_id}
    finally:
        connection.close()


def _admin_analysis_item(row) -> dict[str, Any]:
    item = {
        "id": row["id"],
        "history_id": row["history_id"],
        "user_id": row["user_id"],
        "account_email": row["account_email"],
        "model": row["model"],
        "prompt_version": row["prompt_version"],
        "status": row["status"],
        "error": row["error"],
        "created_at": row["created_at"],
        "total_tokens": row["total_tokens"],
        "raw_text": row["raw_text"],
    }
    for source, target in (("request_json", "request"), ("response_json", "analysis")):
        try:
            item[target] = json.loads(row[source]) if row[source] else None
        except (TypeError, json.JSONDecodeError):
            item[target] = None
    try:
        input_data = json.loads(row["input_json"])
        item["chart_label"] = f"{input_data.get('year', '')}-{int(input_data.get('month', 0)):02d}-{int(input_data.get('day', 0)):02d}"
    except (TypeError, ValueError, json.JSONDecodeError):
        item["chart_label"] = "未知排盘"
    return item


@app.get("/api/admin/ai-analyses")
def admin_ai_analyses(request: Request, user_id: int | None = Query(default=None), limit: int = Query(default=200, ge=1, le=500)) -> dict[str, Any]:
    connection = _db()
    try:
        _require_admin(connection, request)
        query = """
            SELECT a.id, a.history_id, a.user_id, u.email AS account_email,
                   a.model, a.prompt_version, a.request_json, a.response_json,
                   a.raw_text, a.status, a.error, a.created_at, a.total_tokens,
                   h.input_json
            FROM ai_analyses a
            JOIN users u ON u.id=a.user_id
            JOIN chart_history h ON h.id=a.history_id
        """
        parameters: list[Any] = []
        if user_id is not None:
            query += " WHERE a.user_id=?"
            parameters.append(user_id)
        query += " ORDER BY a.id DESC LIMIT ?"
        parameters.append(limit)
        rows = fetch_all(connection, query, parameters)
        return {"items": [_admin_analysis_item(row) for row in rows]}
    finally:
        connection.close()


@app.delete("/api/admin/ai-analyses/{analysis_id}")
def delete_admin_ai_analysis(analysis_id: int, request: Request) -> dict[str, Any]:
    connection = _db()
    try:
        _require_admin(connection, request)
        row = fetch_one(connection, "SELECT id FROM ai_analyses WHERE id=?", (analysis_id,))
        if not row:
            raise HTTPException(status_code=404, detail="AI 分析记录不存在")
        connection.execute("DELETE FROM ai_analyses WHERE id=?", (analysis_id,))
        connection.commit()
        return {"ok": True, "deleted_analysis_id": analysis_id}
    finally:
        connection.close()


@app.get("/api/history")
def history(request: Request, response: Response, limit: int = Query(default=100, ge=1, le=200)) -> dict:
    connection = _db()
    try:
        user, guest_hash = _identity(connection, request, response, create_guest=False)
        if user:
            rows = fetch_all(connection, "SELECT * FROM chart_history WHERE user_id=? ORDER BY id DESC LIMIT ?", (user["id"], limit))
        elif guest_hash:
            rows = fetch_all(connection, "SELECT * FROM chart_history WHERE guest_token_hash=? ORDER BY id DESC LIMIT ?", (guest_hash, limit))
        else:
            rows = []
        return {"tier": "registered" if user else "guest", "items": [_history_item(row) for row in rows]}
    finally:
        connection.close()


@app.get("/api/history/{history_id}")
def history_detail(history_id: int, request: Request, response: Response) -> dict:
    connection = _db()
    try:
        row, _, _ = _history_accessible(connection, history_id, request, response)
        analyses = fetch_all(connection, "SELECT id,model,prompt_version,analysis_contract_json,response_json,status,error,created_at,total_tokens FROM ai_analyses WHERE history_id=? ORDER BY id DESC", (history_id,))
        result = _history_item(row, include_chart=True)
        result["analyses"] = [_json_row(item, ("analysis_contract_json", "response_json")) for item in analyses]
        return result
    finally:
        connection.close()


@app.get("/api/admin/history")
def admin_history(request: Request, response: Response, limit: int = Query(default=200, ge=1, le=500), offset: int = Query(default=0, ge=0)) -> dict:
    connection = _db()
    try:
        _require_admin(connection, request)
        rows = fetch_all(connection, """SELECT chart_history.*, users.email AS account_email, users.role AS account_role
            FROM chart_history LEFT JOIN users ON users.id=chart_history.user_id
            ORDER BY chart_history.id DESC LIMIT ? OFFSET ?""", (limit, offset))
        items = []
        for row in rows:
            item = _history_item(row)
            item["account_email"] = row["account_email"]
            item["account_role"] = row["account_role"]
            item["visitor_record"] = row["user_id"] is None
            items.append(item)
        total = connection.execute("SELECT COUNT(*) FROM chart_history").fetchone()[0]
        return {"total": total, "items": items}
    finally:
        connection.close()


@app.post("/api/ai/analyze")
def analyze(payload: AIAnalyzeRequest, request: Request, response: Response) -> dict:
    if not payload.external_processing_consent:
        raise HTTPException(status_code=400, detail="请确认可将结构化排盘数据发送给 DeepSeek 进行分析")
    connection = _db()
    try:
        history_row, user, guest_hash = _history_accessible(connection, payload.history_id, request, response)
        _require_ai_permission(user)
        chart = json.loads(history_row["chart_json"])
        if chart.get("input", {}).get("time_unknown"):
            raise HTTPException(status_code=422, detail="出生时辰未知时暂不生成单一 AI 解读，请先确认或缩小候选时段")
        tier = "registered" if user else "guest"
        limit = ai.tier_limit(bool(user))
        max_tokens = min(payload.max_tokens or limit, limit)
        provider_config = _provider_config_for_user(connection, user)
        request_payload, contract = ai.build_analysis_request(
            chart=chart, question=payload.question, max_tokens=max_tokens, account_tier=tier,
            prior_analysis=payload.previous_analysis, model=ai.provider_model(provider_config),
        )
        created_at = now_iso()
        cursor = connection.execute(
            """INSERT INTO ai_analyses(history_id,user_id,guest_token_hash,model,prompt_version,school_weights_json,analysis_contract_json,request_json,status,created_at)
               VALUES (?, ?, ?, ?, ?, '{}', ?, ?, 'pending', ?)""",
            (history_row["id"], user["id"] if user else None, guest_hash, ai.provider_model(provider_config), ai.PROMPT_VERSION,
             json.dumps(contract, ensure_ascii=False), json.dumps(request_payload, ensure_ascii=False), created_at),
        )
        analysis_id = cursor.lastrowid
        connection.commit()
        try:
            analysis_result, raw_text, usage = ai.call_deepseek(request_payload, provider_config)
        except ai.AIServiceError as exc:
            connection.execute("UPDATE ai_analyses SET status='failed', error=? WHERE id=?", (str(exc), analysis_id))
            connection.commit()
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")
        connection.execute(
            """UPDATE ai_analyses SET status='complete',response_json=?,raw_text=?,prompt_tokens=?,completion_tokens=?,total_tokens=? WHERE id=?""",
            (json.dumps(analysis_result, ensure_ascii=False), raw_text, prompt_tokens, completion_tokens, total_tokens, analysis_id),
        )
        connection.commit()
        return {"id": analysis_id, "history_id": history_row["id"], "tier": tier, "max_tokens": max_tokens, "analysis": analysis_result, "usage": usage, "request_contract": contract}
    finally:
        connection.close()


def _sse(event: str, data: dict[str, Any]) -> str:
    """Encode one Server-Sent Events message without leaking request secrets."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"


@app.post("/api/ai/analyze/stream")
def analyze_stream(payload: AIAnalyzeRequest, request: Request, response: Response):
    """Start the same AI contract over SSE so the page can show live progress."""
    if not payload.external_processing_consent:
        raise HTTPException(status_code=400, detail="请确认可将结构化排盘数据发送给 DeepSeek 进行分析")
    connection = _db()
    try:
        history_row, user, guest_hash = _history_accessible(connection, payload.history_id, request, response)
        _require_ai_permission(user)
        chart = json.loads(history_row["chart_json"])
        if chart.get("input", {}).get("time_unknown"):
            raise HTTPException(status_code=422, detail="出生时辰未知时暂不生成单一 AI 解读，请先确认或缩小候选时段")
        tier = "registered" if user else "guest"
        limit = ai.tier_limit(bool(user))
        max_tokens = min(payload.max_tokens or limit, limit)
        provider_config = _provider_config_for_user(connection, user)
        request_payload, contract = ai.build_analysis_request(
            chart=chart, question=payload.question, max_tokens=max_tokens, account_tier=tier,
            prior_analysis=payload.previous_analysis, model=ai.provider_model(provider_config),
        )
        created_at = now_iso()
        cursor = connection.execute(
            """INSERT INTO ai_analyses(history_id,user_id,guest_token_hash,model,prompt_version,school_weights_json,analysis_contract_json,request_json,status,created_at)
               VALUES (?, ?, ?, ?, ?, '{}', ?, ?, 'pending', ?)""",
            (history_row["id"], user["id"] if user else None, guest_hash, ai.provider_model(provider_config), ai.PROMPT_VERSION,
             json.dumps(contract, ensure_ascii=False), json.dumps(request_payload, ensure_ascii=False), created_at),
        )
        analysis_id = cursor.lastrowid
        connection.commit()
    except Exception:
        connection.close()
        raise

    def events():
        fragments: list[str] = []
        usage: dict[str, Any] = {}
        try:
            yield _sse("status", {"phase": "preparing", "analysis_id": analysis_id})
            connection.execute("UPDATE ai_analyses SET status='streaming' WHERE id=?", (analysis_id,))
            connection.commit()
            for item in ai.stream_deepseek(request_payload, provider_config):
                if item.get("type") == "delta":
                    text = str(item.get("text", ""))
                    fragments.append(text)
                    yield _sse("delta", {"text": text})
                elif item.get("type") == "done":
                    usage = item.get("usage") or {}
            raw_text = "".join(fragments)
            analysis_result = ai.parse_analysis_json(raw_text)
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
            total_tokens = usage.get("total_tokens")
            connection.execute(
                """UPDATE ai_analyses SET status='complete',response_json=?,raw_text=?,prompt_tokens=?,completion_tokens=?,total_tokens=? WHERE id=?""",
                (json.dumps(analysis_result, ensure_ascii=False), raw_text, prompt_tokens, completion_tokens, total_tokens, analysis_id),
            )
            connection.commit()
            yield _sse("status", {"phase": "saving", "analysis_id": analysis_id})
            yield _sse("complete", {
                "id": analysis_id, "history_id": history_row["id"], "tier": tier,
                "max_tokens": max_tokens, "analysis": analysis_result,
                "usage": usage, "request_contract": contract,
            })
        except ai.AIServiceError as exc:
            connection.execute("UPDATE ai_analyses SET status='failed', error=? WHERE id=?", (str(exc), analysis_id))
            connection.commit()
            yield _sse("error", {"message": str(exc), "analysis_id": analysis_id})
        except Exception:
            connection.execute("UPDATE ai_analyses SET status='failed', error=? WHERE id=?", ("流式分析过程中发生未预期错误", analysis_id))
            connection.commit()
            yield _sse("error", {"message": "流式分析过程中发生未预期错误", "analysis_id": analysis_id})
        finally:
            connection.close()

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/")
def root() -> dict:
    index = WEB_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"name": "观象 · 传统历法研究平台", "message": "API is running. Open /docs for interactive documentation.", "frontend": "http://localhost:5173"}


if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="web-assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa_fallback(path: str):
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        root_dir = WEB_DIST.resolve()
        candidate = (WEB_DIST / path).resolve()
        if candidate.is_file() and (candidate == root_dir or root_dir in candidate.parents):
            return FileResponse(candidate)
        return FileResponse(WEB_DIST / "index.html")
