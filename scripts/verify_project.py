"""End-to-end, read-only acceptance checks for the first-phase deliverable."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.charting import build_chart
from api.db import DEFAULT_DB_PATH


checks: list[dict[str, object]] = []


def record(name: str, passed: bool, detail: object) -> None:
    checks.append({"name": name, "passed": passed, "detail": detail})


def verify_manifest() -> None:
    manifest_path = ROOT / "data" / "raw" / "source-manifest.json"
    if not manifest_path.exists():
        record("source manifest exists", False, str(manifest_path))
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mismatches = []
    for item in manifest["items"]:
        path = ROOT / item["path"]
        if not path.exists():
            mismatches.append({"id": item["id"], "reason": "missing"})
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != item["sha256"]:
            mismatches.append({"id": item["id"], "reason": "sha256", "actual": digest})
    record("downloaded source hashes", not mismatches, {"items": len(manifest["items"]), "mismatches": mismatches})


def verify_database() -> None:
    if not DEFAULT_DB_PATH.exists():
        record("database exists", False, str(DEFAULT_DB_PATH))
        return
    connection = sqlite3.connect(DEFAULT_DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        record("sqlite integrity", integrity == "ok" and not foreign_keys, {"integrity": integrity, "foreign_key_errors": len(foreign_keys)})
        counts = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("source_documents", "terms", "solar_terms", "calendar_rows", "content_tracks", "chart_examples", "knowledge_schools", "knowledge_rules", "ai_prompt_templates", "reference_documents", "reference_chunks")
        }
        record(
            "database minimum counts",
            counts["source_documents"] >= 19
            and counts["terms"] >= 62
            and counts["solar_terms"] == 24
            and counts["calendar_rows"] == 74144
            and counts["content_tracks"] >= 6
            and counts["chart_examples"] == 1
            and counts["knowledge_schools"] >= 6
            and counts["knowledge_rules"] >= 12
            and counts["ai_prompt_templates"] >= 1,
            counts,
        )
        record(
            "classical reference index",
            counts["reference_documents"] >= 225 and counts["reference_chunks"] >= 4449,
            {"documents": counts["reference_documents"], "chunks": counts["reference_chunks"]},
        )
        systems = {
            row[0] or "bazi": row[1]
            for row in connection.execute(
                "SELECT json_extract(metadata_json, '$.system'), COUNT(*) FROM reference_documents GROUP BY 1"
            )
        }
        record(
            "classical reference systems remain separated",
            systems.get("bazi", 0) >= 120
            and systems.get("xingming", 0) >= 65
            and systems.get("calendar", 0) >= 43,
            systems,
        )
        coverage = tuple(
            connection.execute(
                "SELECT MIN(gregorian_date), MAX(gregorian_date), COUNT(*) FROM calendar_rows "
                "WHERE source_id='calendar-derived-1901-2100'"
            ).fetchone()
        )
        record("1901-2100 coverage", coverage == ("1901-01-01", "2100-12-31", 73048), coverage)

        rows = connection.execute(
            """SELECT h.gregorian_date, h.lunar_month AS official_month,
                      d.lunar_month AS derived_month, h.lunar_day AS official_day,
                      d.lunar_day AS derived_day
               FROM calendar_rows h
               JOIN calendar_rows d
                 ON d.source_id='calendar-derived-1901-2100'
                AND d.gregorian_date=h.gregorian_date
               WHERE h.source_id LIKE 'hko-calendar-20%'"""
        ).fetchall()
        mismatches = [
            row["gregorian_date"]
            for row in rows
            if row["official_month"].replace("閏", "闰") != row["derived_month"]
            or row["official_day"] != row["derived_day"]
        ]
        record("official vs derived lunar dates", len(rows) == 1096 and not mismatches, {"compared": len(rows), "mismatches": mismatches[:10]})

        boundaries = {
            row[0]: row[1]
            for row in connection.execute(
                "SELECT year_boundary, COUNT(*) FROM calendar_rows GROUP BY year_boundary"
            ).fetchall()
        }
        record(
            "year-boundary conventions explicit",
            boundaries.get("lunar_new_year") == 1096 and boundaries.get("li_chun") == 73048,
            boundaries,
        )
    finally:
        connection.close()


def verify_charting() -> None:
    chart = build_chart(
        year=1994, month=8, day=16, hour=14, minute=30,
        gender="male", timezone="Asia/Shanghai", location="香港",
    )
    pillars = " ".join(item["value"] for item in chart["pillars"])
    nearby = [item["name"] for item in chart["nearby_solar_terms"]]
    record("deterministic sample pillars", pillars == "甲戌 壬申 甲戌 辛未", pillars)
    record(
        "advanced pillar fields",
        all(item.get("auxiliary_relations") and item.get("xing_yun") and item.get("self_seat") and item.get("xun_kong") and item.get("na_yin") for item in chart["pillars"]),
        [{key: item.get(key) for key in ("value", "auxiliary_relations", "xing_yun", "self_seat", "xun_kong", "na_yin")} for item in chart["pillars"]],
    )
    record("nearby solar terms", "立秋" in nearby and "处暑" in nearby and len(nearby) == 4, nearby)
    record("twelve dayun periods generated when gender provided", bool(chart["dayun"] and len(chart["dayun"]["periods"]) == 12), chart["dayun"]["start_solar"] if chart["dayun"] else None)

    lunar_input = build_chart(
        year=1994, month=7, day=10, hour=14, minute=30,
        gender="unspecified", timezone="Asia/Shanghai", calendar="lunar",
    )
    record(
        "lunar input matches Gregorian pillars",
        [item["value"] for item in lunar_input["pillars"]] == [item["value"] for item in chart["pillars"]],
        lunar_input["input"],
    )
    leap_input = build_chart(
        year=2023, month=2, day=1, hour=12, minute=0,
        calendar="lunar", leap_month=True,
    )
    record(
        "leap lunar input converts to civil date",
        leap_input["input"]["civil_local_datetime"] == "2023-03-22 12:00:00",
        leap_input["input"],
    )
    hong_kong_civil = build_chart(
        year=1994, month=8, day=16, hour=14, minute=30,
        timezone="Asia/Hong_Kong", location="\u9999\u6e2f",
    )
    hong_kong_solar = build_chart(
        year=1994, month=8, day=16, hour=14, minute=30,
        timezone="Asia/Hong_Kong", location="\u9999\u6e2f", true_solar_time=True,
    )
    record(
        "Hong Kong true-solar correction applied without pillar change",
        hong_kong_solar["input"]["true_solar_time_applied"]
        and abs(hong_kong_solar["input"]["true_solar_correction_minutes"] + 27.2) < 0.2
        and [item["value"] for item in hong_kong_solar["pillars"]] == [item["value"] for item in hong_kong_civil["pillars"]],
        hong_kong_solar["input"],
    )

    boundary = build_chart(
        year=2024, month=2, day=10, hour=23, minute=30,
        gender="unspecified", timezone="Australia/Perth", location="珀斯",
    )
    record(
        "boundary warnings",
        any("子时" in warning for warning in boundary["warnings"])
        and any("Australia/Perth" in warning for warning in boundary["warnings"])
        and boundary["dayun"] is None,
        boundary["warnings"],
    )

    # Direct invocation remains deterministic. HTTP requests additionally create
    # private visitor/account history; that behavior is covered by runtime checks.
    try:
        from api.app import ChartRequest, create_chart, locations

        with sqlite3.connect(DEFAULT_DB_PATH) as check_connection:
            before = check_connection.execute("SELECT COUNT(*) FROM chart_examples").fetchone()[0]
        response = create_chart(
            ChartRequest(
                year=1994, month=8, day=16, hour=14, minute=30,
                gender="unspecified", timezone="Asia/Shanghai", location="测试",
            )
        )
        with sqlite3.connect(DEFAULT_DB_PATH) as check_connection:
            after = check_connection.execute("SELECT COUNT(*) FROM chart_examples").fetchone()[0]
        record("direct chart calculation does not mutate reference examples", response["ok"] and before == after, {"before": before, "after": after})
        profiles = locations()["items"]
        hong_kong = next((profile for profile in profiles if profile["id"] == "hong-kong"), None)
        record("locations API exposes Hong Kong", bool(hong_kong and hong_kong["timezone"] == "Asia/Hong_Kong"), hong_kong)
        invalid_calendar = False
        try:
            create_chart(ChartRequest(
                year=2024, month=1, day=1, hour=12, minute=0,
                calendar="gregorian", leap_month=True,
            ))
        except Exception as exc:
            invalid_calendar = getattr(exc, "status_code", None) == 422
        record("invalid calendar combination rejected", invalid_calendar, "gregorian leap_month")
        invalid_timezone = False
        try:
            ChartRequest(year=2024, month=1, day=1, hour=12, minute=0, timezone="Asia/NotAPlace")
        except ValueError:
            invalid_timezone = True
        record("invalid timezone rejected", invalid_timezone, "Asia/NotAPlace")
        from api.ai import GUEST_MAX_TOKENS, REGISTERED_MAX_TOKENS, build_analysis_request
        request_payload, contract = build_analysis_request(
            chart=response["chart"], question="验收", max_tokens=GUEST_MAX_TOKENS, account_tier="guest",
        )
        context = json.loads(request_payload["messages"][1]["content"])
        record(
            "direct AI request contract and tier limits",
            request_payload["model"] == "deepseek-v4-flash"
            and request_payload["response_format"] == {"type": "json_object"}
            and request_payload["max_tokens"] == 2000
            and request_payload["thinking"] == {"type": "disabled"}
            and request_payload["temperature"] == 0.5
            and GUEST_MAX_TOKENS == 2000
            and REGISTERED_MAX_TOKENS == 120000
            and contract["classical_reference_library"] == "not queried"
            and context["classical_reference_library"].startswith("not queried")
            and "research_materials" not in context
            and "school_profiles" not in context
            and "rule_cards" not in context,
            {"model": request_payload["model"], "guest": GUEST_MAX_TOKENS, "registered": REGISTERED_MAX_TOKENS, "library": contract["classical_reference_library"]},
        )
    except Exception as exc:
        record("direct chart calculation does not mutate reference examples", False, repr(exc))


def verify_frontend() -> None:
    expected = [
        ROOT / "web" / "dist" / "index.html",
        ROOT / "web" / "src" / "App.tsx",
        ROOT / "web" / "src" / "styles.css",
    ]
    missing = [str(path.relative_to(ROOT)) for path in expected if not path.exists()]
    record("frontend build artifacts", not missing, {"missing": missing})


def main() -> int:
    verify_manifest()
    verify_database()
    verify_charting()
    verify_frontend()
    passed = all(item["passed"] for item in checks)
    print(json.dumps({"passed": passed, "checks": checks}, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
