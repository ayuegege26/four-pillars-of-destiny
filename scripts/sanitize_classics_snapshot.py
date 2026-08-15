"""Create a formally indexable classics snapshot from an audited snapshot.

This is intentionally conservative: rows with a known provenance mismatch are
excluded and reported, while the original snapshot remains untouched for audit.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.ingest_classics import snapshot_rejection_reason


def sanitize(source: Path, destination: Path, report: Path) -> dict:
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    kept: list[dict] = []
    rejected: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        external_id = str(row.get("external_id", ""))
        if not external_id or external_id in seen:
            raise SystemExit(f"快照含空白或重复 external_id：{external_id!r}")
        seen.add(external_id)
        reason = snapshot_rejection_reason(row)
        if reason:
            rejected.append({"external_id": external_id, "reason": reason})
        else:
            kept.append(row)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="\n") as handle:
        for row in kept:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    payload = {
        "source": str(source),
        "destination": str(destination),
        "input_documents": len(rows),
        "kept_documents": len(kept),
        "rejected_documents": len(rejected),
        "rejected": rejected,
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="清理古籍候选快照中的来源边界问题")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(sanitize(args.input, args.output, args.report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
