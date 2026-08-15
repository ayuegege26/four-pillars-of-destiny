"""Small, auditable BaZi shen-sha rule set.

These are calculation rules, not interpretations.  The first release uses a
single, explicit common口径: day-stem rules use the day stem and group rules
use the day branch.  A future school can register a second version instead of
silently changing these results.
"""

from __future__ import annotations

from typing import Any


STEMS = "\u7532\u4e59\u4e19\u4e01\u620a\u5df1\u5e9a\u8f9b\u58ec\u7678"
BRANCHES = "\u5b50\u4e11\u5bc5\u536f\u8fb0\u5df3\u5348\u672a\u7533\u9149\u620c\u4ea5"

# Common口诀 mappings.  Keeping these as data makes each rule reviewable and
# lets tests exercise the table without depending on an LLM.
DAY_STEM_RULES = {
    "tian_yi_gui_ren": {
        "name": "\u5929\u4e59\u8d35\u4eba",
        "targets": {"\u7532": "\u4e11\u672a", "\u620a": "\u4e11\u672a", "\u5e9a": "\u4e11\u672a", "\u4e59": "\u5b50\u7533", "\u5df1": "\u5b50\u7533", "\u4e19": "\u4ea5\u9149", "\u4e01": "\u4ea5\u9149", "\u58ec": "\u536f\u5df3", "\u7678": "\u536f\u5df3", "\u8f9b": "\u5bc5\u5348"},
        "basis": "day_stem",
        "source_note": "\u7532\u620a\u5e9a\u725b\u7f8a\uff0c\u4e59\u5df1\u9f20\u7334\u4e61\uff0c\u4e19\u4e01\u732a\u9e21\u4f4d\uff0c\u58ec\u7678\u5154\u86c7\u85cf\uff0c\u516d\u8f9b\u9022\u9a6c\u864e\u3002",
    },
    "wen_chang": {
        "name": "\u6587\u660c\u8d35\u4eba",
        "targets": {"\u7532": "\u5df3", "\u4e59": "\u5348", "\u4e19": "\u7533", "\u4e01": "\u9149", "\u620a": "\u7533", "\u5df1": "\u9149", "\u5e9a": "\u4ea5", "\u8f9b": "\u5b50", "\u58ec": "\u5bc5", "\u7678": "\u536f"},
        "basis": "day_stem",
        "source_note": "\u6587\u660c\u4ee5\u65e5\u5e72\u5b9a\u4f4d\uff1a\u7532\u5df3\u4e59\u5348\u4e19\u7533\u4e01\u9149\u620a\u7533\u5df1\u9149\u5e9a\u4ea5\u8f9b\u5b50\u58ec\u5bc5\u7678\u536f\u3002",
    },
    "tai_ji_gui_ren": {
        "name": "太极贵人",
        "targets": {"甲": "子午", "乙": "子午", "丙": "卯酉", "丁": "卯酉", "戊": "辰戌丑未", "己": "辰戌丑未", "庚": "寅亥", "辛": "寅亥", "壬": "巳申", "癸": "巳申"},
        "basis": "day_stem",
        "source_note": "太极贵人常用日干取法：甲乙子午，丙丁卯酉，戊己辰戌丑未，庚辛寅亥，壬癸巳申。",
    },
    "fei_ren": {
        "name": "飞刃",
        "targets": {"甲": "酉", "乙": "戌", "丙": "子", "丁": "丑", "戊": "子", "己": "丑", "庚": "卯", "辛": "辰", "壬": "午", "癸": "未"},
        "basis": "day_stem",
        "source_note": "飞刃按日干阳刃对冲支取：甲酉、乙戌、丙戊子、丁己丑、庚卯、辛辰、壬午、癸未。不同资料也有按年干或其他基础柱取法。",
    },
}

DAY_BRANCH_GROUP_RULES = {
    "yi_ma": ("\u9a7f\u9a6c", {"\u7533\u5b50\u8fb0": "\u5bc5", "\u5bc5\u5348\u620c": "\u7533", "\u5df3\u9149\u4e11": "\u4ea5", "\u4ea5\u536f\u672a": "\u5df3"}, "\u5bc5\u7533\u5df3\u4ea5\u987a\u5e8f\u4e3a\u7533\u5b50\u8fb0\u3001\u5bc5\u5348\u620c\u3001\u5df3\u9149\u4e11\u3001\u4ea5\u536f\u672a\u3002"),
    "tao_hua": ("\u6843\u82b1\uff08\u54b8\u6c60\uff09", {"\u7533\u5b50\u8fb0": "\u9149", "\u5bc5\u5348\u620c": "\u536f", "\u5df3\u9149\u4e11": "\u5348", "\u4ea5\u536f\u672a": "\u5b50"}, "\u54b8\u6c60\u6309\u4e09\u5408\u5c40\u53d6\u6c90\u6d74\u5730\u652f\u3002"),
    "hua_gai": ("\u534e\u76d6", {"\u7533\u5b50\u8fb0": "\u8fb0", "\u5bc5\u5348\u620c": "\u620c", "\u5df3\u9149\u4e11": "\u4e11", "\u4ea5\u536f\u672a": "\u672a"}, "\u534e\u76d6\u6309\u4e09\u5408\u5c40\u7684\u5893\u5e93\u5730\u652f\u3002"),
    "jiang_xing": ("\u5c06\u661f", {"\u7533\u5b50\u8fb0": "\u5b50", "\u5bc5\u5348\u620c": "\u5348", "\u5df3\u9149\u4e11": "\u9149", "\u4ea5\u536f\u672a": "\u536f"}, "\u5c06\u661f\u6309\u4e09\u5408\u5c40\u7684\u4e2d\u795e\u53d6\u5730\u652f\u3002"),
}

YEAR_BRANCH_EXTRA_RULES = {
    "diao_ke": (
        "吊客",
        {"申子辰": "戌", "寅午戌": "辰", "巳酉丑": "未", "亥卯未": "丑"},
        "吊客按年支三合局取：申子辰戌、寅午戌辰、巳酉丑未、亥卯未丑。",
    ),
}

# These rules intentionally expose their different basis instead of silently
# folding them into the day-pillar rules above.  That distinction matters when
# comparing chart products: some apply them to year, month or day differently.
MONTH_BRANCH_STEM_RULES = {
    "tian_yi_medical": (
        "天医",
        {"子": "亥", "丑": "子", "寅": "丑", "卯": "寅", "辰": "卯", "巳": "辰", "午": "巳", "未": "午", "申": "未", "酉": "申", "戌": "酉", "亥": "戌"},
        "采用月支取天医：正月丑、二月寅，顺序递推至十二月子；此处以节气月支为计算基础。",
    ),
    "tian_de_gui_ren": (
        "天德贵人",
        {"寅": "丁", "卯": "申", "辰": "壬", "巳": "辛", "午": "亥", "未": "甲", "申": "癸", "酉": "寅", "戌": "丙", "亥": "乙", "子": "巳", "丑": "庚"},
        "以月支查天德：寅丁、卯申、辰壬、巳辛、午亥、未甲、申癸、酉寅、戌丙、亥乙、子巳、丑庚。",
    ),
    "yue_de_gui_ren": (
        "月德贵人",
        {"寅卯辰": "甲", "巳午未": "丙", "申酉戌": "庚", "亥子丑": "壬"},
        "以月支三合季查月德：寅卯辰甲、巳午未丙、申酉戌庚、亥子丑壬。",
    ),
    "de_xiu_gui_ren": (
        "德秀贵人",
        {"寅午戌": "丙丁", "申子辰": "壬癸", "亥卯未": "甲乙", "巳酉丑": "庚辛"},
        "以月支三合局查德秀：寅午戌丙丁、申子辰壬癸、亥卯未甲乙、巳酉丑庚辛。",
    ),
    "xue_ren": (
        "血刃",
        {"寅": "丑", "卯": "寅", "辰": "卯", "巳": "辰", "午": "巳", "未": "午", "申": "未", "酉": "申", "戌": "酉", "亥": "戌", "子": "亥", "丑": "子"},
        "血刃按月支顺序取前一位地支：寅丑、卯寅、辰卯，依次至丑子。不同资料存在取法差异。",
    ),
}

YEAR_STEM_RULES = {
    "jin_yu": (
        "金舆",
        {"甲": "辰", "乙": "巳", "丙": "未", "丁": "申", "戊": "未", "己": "申", "庚": "戌", "辛": "亥", "壬": "丑", "癸": "寅"},
        "采用年干取法：甲辰、乙巳、丙未、丁申、戊未、己申、庚戌、辛亥、壬丑、癸寅。不同资料亦有日干取法，故基础柱位会单独返回。",
    ),
}

YEAR_BRANCH_RULES = {
    "gua_su": (
        "寡宿",
        {"亥子丑": "戌", "寅卯辰": "丑", "巳午未": "辰", "申酉戌": "未"},
        "采用年支三合局取寡宿：亥子丑戌、寅卯辰丑、巳午未辰、申酉戌未。",
    ),
    "gu_chen": (
        "孤辰",
        {"亥子丑": "寅", "寅卯辰": "巳", "巳午未": "申", "申酉戌": "亥"},
        "采用年支三合局取孤辰：亥子丑寅、寅卯辰巳、巳午未申、申酉戌亥。",
    ),
}

SHI_LING_DAYS = {"甲辰", "乙亥", "丙辰", "丁酉", "戊午", "庚戌", "庚寅", "辛亥", "壬辰", "癸未"}


def _locations_for_target(pillars: list[dict[str, Any]], target: str) -> list[str]:
    return [item["name"] for item in pillars if item["branch"] == target]


def _locations_for_stem(pillars: list[dict[str, Any]], target: str) -> list[str]:
    return [item["name"] for item in pillars if item["stem"] == target]


def _target_from_groups(groups: dict[str, str], basis: str) -> str | None:
    return next((value for group, value in groups.items() if basis in group), None)


def _item(
    *, rule_id: str, name: str, basis: str, target: str, target_kind: str,
    matched_pillars: list[str], source_note: str,
) -> dict[str, Any]:
    return {
        "id": rule_id, "name": name, "basis": basis, "target": target,
        "target_kind": target_kind, "target_branch": target if target_kind == "branch" else None,
        "matched_pillars": matched_pillars, "rule_version": "common-v3",
        "source_note": source_note,
    }


def calculate_shen_sha(pillars: list[dict[str, Any]]) -> dict[str, Any]:
    """Return computed hits plus the exact rule metadata used for them."""
    if len(pillars) != 4:
        raise ValueError("shen-sha calculation requires four pillars")
    year_stem, year_branch = pillars[0]["stem"], pillars[0]["branch"]
    month_branch = pillars[1]["branch"]
    day_stem, day_branch = pillars[2]["stem"], pillars[2]["branch"]
    items: list[dict[str, Any]] = []
    for rule_id, rule in DAY_STEM_RULES.items():
        target_branches = list(rule["targets"][day_stem])
        for target in target_branches:
            locations = _locations_for_target(pillars, target)
            if locations:
                items.append(_item(rule_id=rule_id, name=rule["name"], basis=rule["basis"], target=target, target_kind="branch", matched_pillars=locations, source_note=rule["source_note"]))
    for rule_id, (name, groups, source_note) in DAY_BRANCH_GROUP_RULES.items():
        target = next((value for group, value in groups.items() if day_branch in group), None)
        if target:
            locations = _locations_for_target(pillars, target)
            if locations:
                items.append(_item(rule_id=rule_id, name=name, basis="day_branch", target=target, target_kind="branch", matched_pillars=locations, source_note=source_note))
    for rule_id, (name, groups, source_note) in YEAR_BRANCH_EXTRA_RULES.items():
        target = _target_from_groups(groups, year_branch)
        if target:
            locations = _locations_for_target(pillars, target)
            if locations:
                items.append(_item(rule_id=rule_id, name=name, basis="year_branch", target=target, target_kind="branch", matched_pillars=locations, source_note=source_note))
    for rule_id, (name, groups, source_note) in MONTH_BRANCH_STEM_RULES.items():
        target = _target_from_groups(groups, month_branch)
        if target:
            target_kind = "branch" if rule_id == "tian_yi_medical" else "stem_or_branch"
            locations = [item["name"] for item in pillars if item["branch"] in target] if target_kind == "branch" else [item["name"] for item in pillars if item["stem"] in target or item["branch"] in target]
            if locations:
                items.append(_item(rule_id=rule_id, name=name, basis="month_branch", target=target, target_kind=target_kind, matched_pillars=locations, source_note=source_note))
    for rule_id, (name, targets, source_note) in YEAR_STEM_RULES.items():
        target = targets[year_stem]
        locations = _locations_for_target(pillars, target)
        if locations:
            items.append(_item(rule_id=rule_id, name=name, basis="year_stem", target=target, target_kind="branch", matched_pillars=locations, source_note=source_note))
    for rule_id, (name, groups, source_note) in YEAR_BRANCH_RULES.items():
        target = _target_from_groups(groups, year_branch)
        if target:
            locations = _locations_for_target(pillars, target)
            if locations:
                items.append(_item(rule_id=rule_id, name=name, basis="year_branch", target=target, target_kind="branch", matched_pillars=locations, source_note=source_note))
    if pillars[2]["value"] in SHI_LING_DAYS:
        items.append(_item(rule_id="shi_ling_day", name="十灵日", basis="day_pillar", target=pillars[2]["value"], target_kind="pillar", matched_pillars=["日柱"], source_note="十灵日常用十日表：甲辰、乙亥、丙辰、丁酉、戊午、庚戌、庚寅、辛亥、壬辰、癸未。"))
    return {"status": "computed", "rule_set": "common-v3", "basis": "day-pillar-primary-with-explicit-year-month-extensions", "items": items, "note": "已计算日干、日支、月支和年干/年支取法的常用神煞，并补充吊客、飞刃、血刃；每项保留基础柱位，不能视为各流派统一全表。"}
