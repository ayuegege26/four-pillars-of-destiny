"""Promote reviewed reserve pages into a new, full formal snapshot.

The command does not overwrite either input.  It turns only pages marked
``reserve-auto-selected`` in a separately indexed reserve snapshot from
``xingming`` into ``bazi`` records, while retaining the original page URL,
licence, hash, and the promotion basis.  Re-index the resulting file into a
candidate database before replacing production data.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def _load(path: Path) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    identifiers = [str(row.get("external_id", "")) for row in rows]
    if not all(identifiers) or len(set(identifiers)) != len(identifiers):
        raise ValueError(f"快照含空白或重复 external_id：{path}")
    return rows


def promote(formal_rows: list[dict[str, Any]], reserve_rows: list[dict[str, Any]], *, label: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    selected = {
        str(row["external_id"]): row
        for row in reserve_rows
        if row.get("candidate_review", {}).get("status") == "reserve-auto-selected"
    }
    if not selected:
        raise ValueError("储备快照没有 reserve-auto-selected 页面，拒绝生成正式快照。")
    formal_by_id = {str(row["external_id"]): row for row in formal_rows}
    missing = sorted(set(selected) - set(formal_by_id))
    if missing:
        raise ValueError("储备页不在正式快照中，不能无来源新增：" + ", ".join(missing))
    mismatched = [
        identifier for identifier, candidate in selected.items()
        if str(formal_by_id[identifier].get("content_sha256", "")) != str(candidate.get("content_sha256", ""))
        or str(formal_by_id[identifier].get("source_url", "")) != str(candidate.get("source_url", ""))
    ]
    if mismatched:
        raise ValueError("候选页与正式快照的正文哈希或链接不一致，拒绝提升：" + ", ".join(sorted(mismatched)))

    output: list[dict[str, Any]] = []
    for original in formal_rows:
        identifier = str(original["external_id"])
        item = dict(original)
        if identifier in selected:
            item["system"] = "bazi"
            candidate_review = dict(selected[identifier].get("candidate_review", {}))
            candidate_review["status"] = "promoted-bazi-reserve"
            candidate_review["promotion_label"] = label
            item["candidate_review"] = candidate_review
        output.append(item)
    before = Counter(str(row.get("system", "bazi")) for row in formal_rows)
    after = Counter(str(row.get("system", "bazi")) for row in output)
    report = {
        "promotion_label": label,
        "input_documents": len(formal_rows),
        "output_documents": len(output),
        "promoted_documents": len(selected),
        "systems_before": dict(sorted(before.items())),
        "systems_after": dict(sorted(after.items())),
        "promoted_external_ids": sorted(selected),
        "notice": "本次只改变检索分区；不改变正文、来源 URL、许可、哈希，也不把古籍注入 AI 分析请求。",
    }
    return output, report


def main() -> int:
    parser = argparse.ArgumentParser(description="将已审计的八字储备页面生成新的正式快照")
    parser.add_argument("--formal-input", type=Path, required=True)
    parser.add_argument("--reserve-input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--delta-output", type=Path, help="可选：仅输出本次改变检索分区的页面，用于向已有业务数据库增量重建索引")
    parser.add_argument("--label", required=True, help="不可含糊的审计/发布标签，例如 20260814-sanming-reserve")
    args = parser.parse_args()
    output, report = promote(_load(args.formal_input), _load(args.reserve_input), label=args.label)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in output), encoding="utf-8")
    if args.delta_output:
        delta = [
            row for row in output
            if row.get("candidate_review", {}).get("status") == "promoted-bazi-reserve"
            and row.get("candidate_review", {}).get("promotion_label") == args.label
        ]
        if len(delta) != report["promoted_documents"]:
            raise RuntimeError("正式快照的提升页数量与审计报告不一致，未写入增量快照。")
        args.delta_output.parent.mkdir(parents=True, exist_ok=True)
        args.delta_output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in delta), encoding="utf-8")
        report["delta_output"] = str(args.delta_output)
        report["delta_documents"] = len(delta)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "report": str(args.report), **report}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
