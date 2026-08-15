"""Audit mixed star-fate texts for *candidate* Bazi reference pages.

The public corpus intentionally keeps ``bazi`` and ``xingming`` separate.
That separation should not make us overlook a useful Bazi chapter embedded in
a wider star-fate compilation, but neither should a few shared words turn an
entire book into default Bazi material.  This script makes the intermediate
review reproducible:

* it reads an existing, auditable snapshot without downloading anything;
* it records explicit Bazi-field evidence for each ``xingming`` page;
* it labels pages only as ``review`` / ``exclude`` -- never as production;
* it can write a full candidate snapshot only for an explicit approval list.

The output is evidence for a curator.  It is not an interpretation engine and
is never sent to the AI analysis endpoint.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "raw" / "classics" / "wikisource-classics.jsonl"
DEFAULT_REPORT = ROOT / "data" / "raw" / "classics" / "xingming-bazi-candidate-audit.json"


# Keep terms as Unicode escapes so this audit remains byte-for-byte portable
# through Windows shells whose active code page is not UTF-8.
FIELD_TERMS: dict[str, tuple[str, ...]] = {
    "\u56db\u67f1": ("\u56db\u67f1", "\u516b\u5b57", "\u5e74\u6708\u65e5\u65f6", "\u5e74\u6708\u65e5\u6642"),
    "\u65e5\u4e3b": ("\u65e5\u4e3b", "\u65e5\u5e72", "\u65e5\u5e79", "\u5929\u5143"),
    "\u6708\u4ee4": ("\u6708\u4ee4", "\u6708\u5efa", "\u6708\u652f"),
    "\u5341\u795e/\u526f\u661f": (
        "\u5341\u795e", "\u6b63\u5b98", "\u504f\u5b98", "\u4e03\u6740", "\u4e03\u715e", "\u6b63\u5370", "\u504f\u5370",
        "\u6b63\u8ca1", "\u504f\u8ca1", "\u50b7\u5b98", "\u98df\u795e", "\u6bd4\u80a9", "\u52ab\u8ca1",
    ),
    "\u661f\u8fd0": ("\u957f\u751f", "\u51a0\u5e26", "\u4e34\u5b98", "\u5e1d\u65fa", "\u6c90\u6d74", "\u8870\u75c5\u6b7b\u5893\u7edd\u80ce\u517b"),
    "\u81ea\u5750": ("\u81ea\u5750", "\u5e72\u5750\u652f", "\u5929\u5143\u5750"),
    "\u7a7a\u4ea1": ("\u7a7a\u4ea1", "\u65ec\u7a7a"),
    "\u7eb3\u97f3": ("\u7eb3\u97f3",),
    "\u795e\u715e": ("\u795e\u715e", "\u5929\u4e59\u8d35\u4eba", "\u5929\u5fb7\u8d35\u4eba", "\u6587\u660c", "\u7984\u9a6c"),
}

# Texts which are useful historical sources but use an essentially different
# calculation system.  They remain excluded even if they mention a shared
# Ganzhi word; the audit report tells a reviewer why.
EXCLUDED_SOURCES: dict[str, str] = {
    "wikisource-yan-qin-tong-zuan": "演禽体系，不是四柱八字字段参考。",
    "wikisource-yu-guan-zhao-shen-ju": "相术/形貌材料，不是出生四柱字段参考。",
    "wikisource-xing-ming-zong-kuo": "以十二宫星盘为主，不能因少量干支词转入八字默认库。",
}

# A source-level label is deliberately conservative.  ``review`` still
# requires a human to examine the context and the provenance before approval.
REVIEWABLE_SOURCES = {
    "wikisource-gujin-tushu-xingming",
    "wikisource-xing-xue-da-cheng",
    "wikisource-yu-zhao-ding-zhen",
}


def evidence_for(text: str) -> dict[str, dict[str, int]]:
    """Return direct occurrence counts grouped by product-visible field."""
    return {
        field: {term: text.count(term) for term in terms if text.count(term)}
        for field, terms in FIELD_TERMS.items()
        if any(text.count(term) for term in terms)
    }


def _has_four_pillars_evidence(evidence: dict[str, dict[str, int]]) -> bool:
    # A source needs either an explicit 四柱/八字 signal, or a combination of
    # day-master terminology plus another deterministically calculated field.
    if "\u56db\u67f1" in evidence:
        return True
    return "\u65e5\u4e3b" in evidence and len(evidence) >= 2


def audit_rows(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Produce a review report from an iterable of raw snapshot rows."""
    candidates: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    source_counts: Counter[str] = Counter()
    total = 0

    for row in rows:
        if row.get("system") != "xingming":
            continue
        total += 1
        source_id = str(row.get("source_id", ""))
        title = str(row.get("title", ""))
        evidence = evidence_for(str(row.get("text", "")))
        direct_fields = list(evidence)
        base = {
            "external_id": row.get("external_id", ""),
            "source_id": source_id,
            "title": title,
            "source_url": row.get("source_url", ""),
            "text_characters": len(str(row.get("text", ""))),
            "direct_fields": direct_fields,
            "evidence": evidence,
        }
        if source_id in EXCLUDED_SOURCES:
            base["decision"] = "exclude"
            base["reason"] = EXCLUDED_SOURCES[source_id]
            excluded.append(base)
            continue
        if source_id not in REVIEWABLE_SOURCES:
            base["decision"] = "exclude"
            base["reason"] = "来源未列入混合资料的八字候选审计范围。"
            excluded.append(base)
            continue
        if not _has_four_pillars_evidence(evidence):
            base["decision"] = "exclude"
            base["reason"] = "没有足以表明本页服务四柱八字的直接字段组合。"
            excluded.append(base)
            continue
        base["decision"] = "review"
        base["reason"] = "出现四柱八字或日主加确定字段组合；须人工检查上下文、版本关系和非四柱内容比例。"
        candidates.append(base)
        source_counts[source_id] += 1

    return {
        "purpose": "八字参考储备候选审计；不向 AI 分析注入任何原文。",
        "input_xingming_documents": total,
        "review_candidates": candidates,
        "excluded_documents": excluded,
        "summary": {
            "review_candidate_count": len(candidates),
            "excluded_count": len(excluded),
            "candidate_counts_by_source": dict(sorted(source_counts.items())),
        },
    }


def load_rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_approved_candidate_snapshot(
    rows: list[dict[str, Any]], report: dict[str, Any], approved_ids: set[str], output: Path,
) -> dict[str, int]:
    """Write a *candidate* full snapshot with only explicit approvals promoted.

    The original rows are transformed in place (rather than duplicated), so a
    candidate SQLite index cannot silently overwrite one system classification
    with another for the same external page identifier.
    """
    reviewable = {str(item["external_id"]): item for item in report["review_candidates"]}
    unknown = sorted(approved_ids - set(reviewable))
    if unknown:
        raise ValueError("下列批准页面不在本次 review 候选中：" + ", ".join(unknown))
    promoted = 0
    prepared: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        external_id = str(item.get("external_id", ""))
        if external_id in approved_ids:
            item["system"] = "bazi"
            item["candidate_review"] = {
                "status": "approved-for-candidate-only",
                "audit_direct_fields": reviewable[external_id]["direct_fields"],
                "audit_reason": reviewable[external_id]["reason"],
            }
            promoted += 1
        prepared.append(item)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in prepared), encoding="utf-8")
    return {"snapshot_documents": len(prepared), "promoted_documents": promoted}


def main() -> int:
    parser = argparse.ArgumentParser(description="审计扩展星命资料中可能服务八字字段的页面")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--candidate-output", type=Path, help="仅在显式 --approve 后写入完整候选快照")
    parser.add_argument("--approve", action="append", default=[], metavar="EXTERNAL_ID", help="人工复核后批准的页面 ID；可重复")
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f"找不到快照：{args.input}")
    rows = load_rows(args.input)
    report = audit_rows(rows)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result: dict[str, Any] = {"report": str(args.report), **report["summary"]}
    if args.candidate_output:
        if not args.approve:
            raise SystemExit("--candidate-output 必须配合至少一个人工复核后的 --approve；未写入候选快照。")
        result["candidate_snapshot"] = str(args.candidate_output)
        result.update(write_approved_candidate_snapshot(rows, report, set(args.approve), args.candidate_output))
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
