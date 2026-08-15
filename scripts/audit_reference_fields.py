"""Audit direct classical-text coverage for one deterministic chart.

This is deliberately separate from AI analysis: it only reports whether the
indexed corpus contains passages with explicit lexical evidence for each chart
field.  A missing hit is reported as missing evidence, never filled by a model.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import _chart_reference_field_terms, chart_reference_query
from api.charting import build_chart
from api.db import connect
from api.retrieval import search_reference_chunks


def audit(database: Path, *, year: int, month: int, day: int, hour: int, minute: int,
          gender: str, location: str, timezone: str, limit: int) -> dict:
    chart = build_chart(
        year=year, month=month, day=day, hour=hour, minute=minute,
        gender=gender, location=location, timezone=timezone,
    )
    fields = _chart_reference_field_terms(chart)
    full_query, _ = chart_reference_query(chart)
    connection = connect(database)
    try:
        # Mirror the chart-reference endpoint: a whole-chart search can find
        # a source passage where a compact field query is too artificial for
        # the original prose (notably “自坐”). Per-field searches then add
        # narrower evidence. This remains lexical direct-match auditing only;
        # it never promotes vector similarity to evidence.
        whole_chart = search_reference_chunks(
            connection, full_query, limit=max(limit * 3, 18), mode="lexical",
            systems=("bazi",), max_per_document=1,
        )
        whole_chart_direct: dict[str, list[dict]] = {label: [] for label, _ in fields}
        for item in whole_chart.get("items", []):
            for label in _direct_labels(item.get("snippet", ""), fields):
                if label in whole_chart_direct:
                    whole_chart_direct[label].append(item)

        rows = []
        for label, field_query in fields:
            result = search_reference_chunks(
                connection, field_query, limit=limit, mode="lexical",
                systems=("bazi",), max_per_document=1,
            )
            direct = whole_chart_direct[label] + [
                item for item in result.get("items", [])
                if label in _direct_labels(item.get("snippet", ""), fields)
            ]
            seen: set[tuple[str, int]] = set()
            direct = [
                item for item in direct
                if not ((key := (str(item.get("external_id", "")), int(item.get("ordinal", 0)))) in seen or seen.add(key))
            ]
            rows.append({
                "field": label,
                "query": field_query,
                "direct_hit_count": len(direct),
                "top_sources": [
                    {"title": item["title"], "source_id": item["source_id"], "source_url": item["source_url"]}
                    for item in direct[:3]
                ],
            })
    finally:
        connection.close()
    return {
        "chart": [item["value"] for item in chart["pillars"]],
        "database": str(database),
        "system": "bazi",
        "fields": rows,
        "notice": "直接命中只表示原文出现明确字段或组合，不代表古籍对本命盘作出结论。",
    }


def _direct_labels(snippet: str, fields: list[tuple[str, str]]) -> list[str]:
    # Import lazily to keep this script's public helpers easy to test.
    from api.app import _reference_field_matches
    return _reference_field_matches(snippet, fields)


def main() -> int:
    parser = argparse.ArgumentParser(description="审计命盘字段的古籍直接命中情况")
    parser.add_argument("--database", type=Path, default=ROOT / "data" / "observatory.db")
    parser.add_argument("--year", type=int, default=2005)
    parser.add_argument("--month", type=int, default=10)
    parser.add_argument("--day", type=int, default=26)
    parser.add_argument("--hour", type=int, default=9)
    parser.add_argument("--minute", type=int, default=10)
    parser.add_argument("--gender", default="male")
    parser.add_argument("--location", default="辽宁省沈阳市沈河区")
    parser.add_argument("--timezone", default="Asia/Shanghai")
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    print(json.dumps(audit(**vars(args)), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
