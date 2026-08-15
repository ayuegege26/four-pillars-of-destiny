"""Build a separate Bazi *reserve* snapshot from reviewed mixed-text pages.

This never edits ``wikisource-classics.jsonl``.  The reserve snapshot is an
offline research artifact that can be indexed into a separate SQLite database
and compared with the formal corpus before publication.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "raw" / "classics" / "wikisource-classics.jsonl"
DEFAULT_OUTPUT = ROOT / "data" / "raw" / "classics" / "wikisource-classics-bazi-reserve.jsonl"

# Strong signals indicate the page is organized around Four Pillars.  Weak
# signals alone are deliberately insufficient: a star chart can mention a
# Ganzhi without being a usable Bazi passage.
STRONG_SIGNALS = (
    "四柱", "四柱八字", "八字", "日干为主", "日干爲主", "月支取格", "月令", "十神",
    "身强身弱", "身強身弱", "格局", "论十干", "論十干", "正官", "偏官", "七杀", "七殺",
    "正财", "正財", "偏财", "偏財", "食神", "伤官", "傷官", "比肩", "劫财", "劫財",
    "用神", "喜忌", "喜忌", "日主", "天元", "人元",
)
WEAK_SIGNALS = ("纳音", "納音", "空亡", "旬空", "自坐", "干支", "干支", "年月日時", "年月日时")
STAR_SIGNALS = ("十二宫", "十二宮", "星盘", "星盤", "五星", "七政", "二十八宿", "躔度", "躔度", "太阴", "太陰", "太阳", "太陽")
GUJIN_TUSHU_SOURCE = "wikisource-gujin-tushu-xingming"
SAN_MING_TONG_HUI_MARKERS = ("\u4e09\u547d\u901a\u6703", "\u4e09\u547d\u901a\u4f1a")
# In this collection, volumes 593–628 are explicitly headed 《三命通会》
# one through thirty-six. Earlier 590–592 are other star-fate texts, even
# though they sometimes share Bazi vocabulary such as 空亡 or 四柱.
GUJIN_TUSHU_SAN_MING_VOLUMES = frozenset(range(593, 629))


def score_row(row: dict[str, Any]) -> dict[str, Any]:
    text = str(row.get("text", ""))
    title = str(row.get("title", ""))
    combined = f"{title}\n{text}"
    strong = {term: combined.count(term) for term in STRONG_SIGNALS if combined.count(term)}
    weak = {term: combined.count(term) for term in WEAK_SIGNALS if combined.count(term)}
    star = {term: combined.count(term) for term in STAR_SIGNALS if combined.count(term)}
    score = min(12, sum(min(count, 5) for count in strong.values()))
    score += min(4, sum(min(count, 2) for count in weak.values()))
    score -= min(7, sum(min(count, 3) for count in star.values()))
    # Headings such as “三命通会” or a direct “论十干/格局” section are
    # especially valuable, even when the page is inside a mixed compilation.
    if any(marker in combined[:1800] for marker in ("三命通會", "三命通会", "论十干", "論十干", "月支取格")):
        score += 3
    return {
        "score": score,
        "strong_signals": strong,
        "weak_signals": weak,
        "star_signals": star,
        "classification": "reserve-review" if score >= 8 else "exclude",
    }


def _gujin_tushu_volume(value: str) -> int | None:
    match = re.search(r"\u7b2c(\d+)\u5377", value)
    return int(match.group(1)) if match else None


def is_high_confidence_mixed_bazi_page(row: dict[str, Any], evidence: dict[str, Any], threshold: int) -> bool:
    """Gate mixed material by *chapter identity*, not only shared vocabulary.

    Current review established that the collection's volumes 593–628 are the
    clearly headed ``三命通会`` run.  Earlier volumes can use terms such as
    ``天元`` or ``纳音`` inside a stellar-chart system, so a high lexical score
    is not enough.  Other mixed works remain review-only until a curator adds
    an equally explicit chapter-to-Bazi provenance rule.
    """
    if row.get("source_id") != GUJIN_TUSHU_SOURCE:
        return False
    volume = _gujin_tushu_volume(str(row.get("title", "")))
    if volume not in GUJIN_TUSHU_SAN_MING_VOLUMES:
        return False
    heading_window = str(row.get("text", ""))[:2500]
    # This is a bounded, consecutive, explicitly headed 三命通会 run. Some
    # specialist chapters (for example a 纳音 chapter) intentionally do not
    # repeat the generic “日干/月支/十神” vocabulary often enough to clear a
    # general score threshold; excluding them would weaken the very field
    # coverage the reserve is meant to provide. The chapter identity above is
    # therefore the decisive provenance gate for this one audited series.
    return any(marker in heading_window for marker in SAN_MING_TONG_HUI_MARKERS)


def build(rows: list[dict[str, Any]], *, threshold: int = 8) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    reserve: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    for row in rows:
        if row.get("system") == "bazi":
            item = dict(row)
            item["candidate_review"] = {"status": "formal-bazi-source"}
            reserve.append(item)
            continue
        if row.get("system") != "xingming":
            continue
        evidence = score_row(row)
        approved = is_high_confidence_mixed_bazi_page(row, evidence, threshold)
        audit.append({"external_id": row.get("external_id", ""), "source_id": row.get("source_id", ""), "title": row.get("title", ""), **evidence, "selected": approved})
        if approved:
            item = dict(row)
            item["system"] = "bazi"
            item["candidate_review"] = {"status": "reserve-auto-selected", **evidence}
            reserve.append(item)
    return reserve, audit


def main() -> int:
    parser = argparse.ArgumentParser(description="构建独立的八字古籍储备候选快照")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--audit", type=Path, default=DEFAULT_OUTPUT.with_suffix(".audit.json"))
    parser.add_argument("--threshold", type=int, default=8)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.input.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    reserve, audit = build(rows, threshold=args.threshold)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in reserve), encoding="utf-8")
    args.audit.write_text(json.dumps({"threshold": args.threshold, "rows": audit}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "audit": str(args.audit), "formal_bazi_documents": sum(r.get("candidate_review", {}).get("status") == "formal-bazi-source" for r in reserve), "mixed_reserve_documents": sum(r.get("candidate_review", {}).get("status") == "reserve-auto-selected" for r in reserve), "total_documents": len(reserve)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
