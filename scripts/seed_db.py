"""Create and seed the local SQLite database from downloaded snapshots."""

from __future__ import annotations

import csv
import gzip
import json
import sqlite3
import sys
import argparse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

ZODIAC_BY_BRANCH = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙", "巳": "蛇",
    "午": "马", "未": "羊", "申": "猴", "酉": "鸡", "戌": "狗", "亥": "猪",
}

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.charting import build_chart
from api.ai import OUTPUT_SCHEMA, PROMPT_VERSION, SYSTEM_PROMPT
from api.db import DEFAULT_DB_PATH, connect, initialize


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def month_number(value: str) -> int:
    months = {
        "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
        "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
    }
    day, month, year = value.split("-")
    return int(year) + 2000 if int(year) < 70 else int(year) + 1900, months[month], int(day)


def normalize_date(value: str) -> str:
    year, month, day = month_number(value)
    return f"{year:04d}-{month:02d}-{day:02d}"


def seed_sources(connection: sqlite3.Connection) -> None:
    static_sources = read_json(RAW / "sources.json")
    knowledge_sources = RAW / "knowledge_sources.json"
    if knowledge_sources.exists():
        static_sources.extend(read_json(knowledge_sources))
    manifest_path = RAW / "source-manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {"items": []}
    now = datetime.now(timezone.utc).isoformat()

    for source in static_sources:
        connection.execute(
            """INSERT INTO source_documents
               (id, title, provider, kind, url, license, local_path, sha256, accessed_at, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 title=excluded.title, provider=excluded.provider, kind=excluded.kind,
                 url=excluded.url, license=excluded.license, notes=excluded.notes""",
            (
                source["id"], source["title"], source["provider"], source["kind"],
                source.get("url", ""), source.get("license", ""), None, None, now,
                source.get("notes", ""),
            ),
        )

    for item in manifest.get("items", []):
        source_id = item["id"]
        connection.execute(
            """INSERT INTO source_documents
               (id, title, provider, kind, url, license, local_path, sha256, accessed_at, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 title=excluded.title, provider=excluded.provider, kind=excluded.kind,
                 url=excluded.url, license=excluded.license, local_path=excluded.local_path,
                 sha256=excluded.sha256, accessed_at=excluded.accessed_at""",
            (
                source_id,
                item["path"].split("/")[-1],
                item["provider"],
                item["kind"],
                item["url"],
                item["license"],
                item["path"],
                item["sha256"],
                manifest.get("generated_at", now),
                "下载快照；请在升级时重新复核上游内容。",
            ),
        )


def seed_terms(connection: sqlite3.Connection) -> None:
    term_files = [RAW / "terms.json", RAW / "terms_atoms.json"]
    for path in term_files:
        for term in read_json(path):
            connection.execute(
                """INSERT INTO terms
                   (slug, name, aliases_json, category, system, definition, interpretation, source_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(slug) DO UPDATE SET
                     name=excluded.name, aliases_json=excluded.aliases_json,
                     category=excluded.category, system=excluded.system,
                     definition=excluded.definition, interpretation=excluded.interpretation,
                     source_id=excluded.source_id""",
                (
                    term["slug"], term["name"], json.dumps(term.get("aliases", []), ensure_ascii=False),
                    term["category"], term["system"], term["definition"], term["interpretation"],
                    term["source"],
                ),
            )


def seed_solar_terms(connection: sqlite3.Connection) -> None:
    for term in read_json(RAW / "solar_terms.json"):
        connection.execute(
            """INSERT INTO solar_terms(ordinal, name, pinyin, season, month)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(ordinal) DO UPDATE SET
                 name=excluded.name, pinyin=excluded.pinyin,
                 season=excluded.season, month=excluded.month""",
            (term["ordinal"], term["name"], term["pinyin"], term["season"], term["month"]),
        )


def seed_calendar(connection: sqlite3.Connection) -> None:
    manifest = read_json(RAW / "source-manifest.json") if (RAW / "source-manifest.json").exists() else {"items": []}
    calendar_items = [item for item in manifest.get("items", []) if item["kind"] == "calendar_snapshot"]
    for item in calendar_items:
        path = ROOT / item["path"]
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                connection.execute(
                    """INSERT INTO calendar_rows
                       (source_id, gregorian_date, ganzhi_year, zodiac, lunar_month, lunar_day, year_boundary)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(source_id, gregorian_date) DO UPDATE SET
                         ganzhi_year=excluded.ganzhi_year, zodiac=excluded.zodiac,
                         lunar_month=excluded.lunar_month, lunar_day=excluded.lunar_day,
                         year_boundary=excluded.year_boundary""",
                    (
                        item["id"],
                        normalize_date(row["Gregorian Date"]),
                        row["Chinese year (Gan-Zhi)"],
                        row["Chinese year (Zodiac)"],
                        row["Lunar month"],
                        row["Lunar Date"],
                        "lunar_new_year",
                    ),
                )

    derived_items = [item for item in manifest.get("items", []) if item["kind"] == "derived_calendar_dataset"]
    for item in derived_items:
        path = ROOT / item["path"]
        if not path.exists():
            continue
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            rows = json.load(handle)
        parameters = []
        for row in rows:
            gregorian = row["gregorian"]
            lunar = row["lunar"]
            lunar_month = lunar["month"].replace("閏", "闰")
            if lunar.get("leapMonth") and not lunar_month.startswith("闰"):
                lunar_month = f"闰{lunar_month}"
            parameters.append(
                (
                    item["id"],
                    f"{gregorian['year']:04d}-{gregorian['month']:02d}-{gregorian['date']:02d}",
                    lunar["year"],
                    row.get("zodiac", ZODIAC_BY_BRANCH.get(lunar["year"][-1], "")),
                    lunar_month,
                    lunar["date"],
                    row.get("day", ""),
                    row.get("solarTerm", ""),
                    1 if lunar.get("leapMonth") else 0,
                    "li_chun",
                )
            )
        connection.executemany(
            """INSERT INTO calendar_rows
               (source_id, gregorian_date, ganzhi_year, zodiac, lunar_month, lunar_day,
                weekday, solar_term, is_leap_month, year_boundary)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(source_id, gregorian_date) DO UPDATE SET
                 ganzhi_year=excluded.ganzhi_year, zodiac=excluded.zodiac,
                 lunar_month=excluded.lunar_month, lunar_day=excluded.lunar_day,
                 weekday=excluded.weekday, solar_term=excluded.solar_term,
                 is_leap_month=excluded.is_leap_month,
                 year_boundary=excluded.year_boundary""",
            parameters,
        )


def seed_content_tracks(connection: sqlite3.Connection) -> None:
    for track in read_json(RAW / "content_tracks.json"):
        connection.execute(
            """INSERT INTO content_tracks(slug, title, stage, status, description, next_action)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(slug) DO UPDATE SET
                 title=excluded.title, stage=excluded.stage, status=excluded.status,
                 description=excluded.description, next_action=excluded.next_action""",
            (
                track["slug"], track["title"], track["stage"], track["status"],
                track["description"], track["next_action"],
            ),
        )


def seed_knowledge(connection: sqlite3.Connection) -> None:
    for school in read_json(RAW / "school_profiles.json"):
        connection.execute(
            """INSERT INTO knowledge_schools
               (id, name, domain, description, focus_json, cautions_json, default_weight, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 name=excluded.name, domain=excluded.domain, description=excluded.description,
                 focus_json=excluded.focus_json, cautions_json=excluded.cautions_json,
                 default_weight=excluded.default_weight, status=excluded.status""",
            (
                school["id"], school["name"], school["domain"], school["description"],
                json.dumps(school.get("focus", []), ensure_ascii=False),
                json.dumps(school.get("cautions", []), ensure_ascii=False),
                school.get("default_weight", 0), school.get("status", "curated"),
            ),
        )
    for rule in read_json(RAW / "knowledge_rules.json"):
        connection.execute(
            """INSERT INTO knowledge_rules
               (slug, school_id, title, summary, procedure_json, source_id, evidence_grade,
                review_status, tags_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(slug) DO UPDATE SET
                 school_id=excluded.school_id, title=excluded.title, summary=excluded.summary,
                 procedure_json=excluded.procedure_json, source_id=excluded.source_id,
                 evidence_grade=excluded.evidence_grade, review_status=excluded.review_status,
                 tags_json=excluded.tags_json""",
            (
                rule["slug"], rule["school_id"], rule["title"], rule["summary"],
                json.dumps(rule.get("procedure", []), ensure_ascii=False), rule["source_id"],
                rule["evidence_grade"], rule["review_status"],
                json.dumps(rule.get("tags", []), ensure_ascii=False),
            ),
        )

    template = {
        "slug": "direct-bazi-analysis",
        "version": PROMPT_VERSION,
        "system_prompt": SYSTEM_PROMPT,
        "output_schema": OUTPUT_SCHEMA,
    }
    connection.execute(
        """INSERT INTO ai_prompt_templates(slug, version, system_prompt, output_schema_json, status, created_at)
           VALUES (?, ?, ?, ?, 'active', ?)
           ON CONFLICT(slug) DO UPDATE SET version=excluded.version,
             system_prompt=excluded.system_prompt, output_schema_json=excluded.output_schema_json,
             status=excluded.status, created_at=excluded.created_at""",
        (template["slug"], template["version"], template["system_prompt"],
         json.dumps(template["output_schema"], ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
    )


def seed_example(connection: sqlite3.Connection) -> None:
    input_data = {
        "year": 1994, "month": 8, "day": 16, "hour": 14, "minute": 30,
        "gender": "male", "timezone": "Asia/Hong_Kong", "location": "香港",
        "true_solar_time": True,
    }
    chart = build_chart(**input_data)
    connection.execute(
        """INSERT INTO chart_examples(slug, title, description, input_json, chart_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(slug) DO UPDATE SET
             title=excluded.title, description=excluded.description,
             input_json=excluded.input_json, chart_json=excluded.chart_json,
             created_at=excluded.created_at""",
        (
            "sample-1994-hk",
            "示例命盘 · 1994 年香港",
            "完全虚构的演示资料，仅用于展示结构化结果和来源链。",
            json.dumps(input_data, ensure_ascii=False),
            json.dumps(chart, ensure_ascii=False),
            datetime.now(timezone.utc).isoformat(),
        ),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Create and seed a SQLite research database")
    parser.add_argument("--database", type=Path, default=DEFAULT_DB_PATH, help="Output SQLite path")
    args = parser.parse_args()
    connection = connect(args.database)
    try:
        initialize(connection)
        seed_sources(connection)
        seed_terms(connection)
        seed_solar_terms(connection)
        seed_calendar(connection)
        seed_content_tracks(connection)
        seed_knowledge(connection)
        seed_example(connection)
        connection.commit()
        counts = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("source_documents", "terms", "solar_terms", "calendar_rows", "content_tracks", "chart_examples", "knowledge_schools", "knowledge_rules", "ai_prompt_templates")
        }
        print(json.dumps({"database": str(args.database), "counts": counts}, ensure_ascii=False, indent=2))
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
