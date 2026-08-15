"""Deterministic chart adapter.

The adapter keeps the calculation boundary explicit: `lunar-python` computes
the calendar and four pillars; interpretation is intentionally not performed
here. This makes the JSON suitable for later rule retrieval and AI review.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from math import cos, pi, sin
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from lunar_python import Lunar, Solar

from .shensha import calculate_shen_sha


SOLAR_TERM_NAMES = {
    "立春", "雨水", "惊蛰", "春分", "清明", "谷雨", "立夏", "小满",
    "芒种", "夏至", "小暑", "大暑", "立秋", "处暑", "白露", "秋分",
    "寒露", "霜降", "立冬", "小雪", "大雪", "冬至", "小寒", "大寒",
}

ELEMENTS = ("木", "火", "土", "金", "水")
HEAVENLY_STEMS = "甲乙丙丁戊己庚辛壬癸"
EARTHLY_BRANCHES = "子丑寅卯辰巳午未申酉戌亥"

STEM_ELEMENT = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土",
    "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水",
}

STEM_POLARITY = {
    "甲": "阳", "乙": "阴", "丙": "阳", "丁": "阴", "戊": "阳",
    "己": "阴", "庚": "阳", "辛": "阴", "壬": "阳", "癸": "阴",
}

ELEMENT_GENERATED_BY = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
ELEMENT_CONTROLLED_BY = {"木": "土", "火": "金", "土": "水", "金": "木", "水": "火"}

CHANG_SHENG_STAGES = ("长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养")
# 起长生地支；阳干顺行，阴干逆行。用于“自坐”，即每柱天干落在自身地支的阶段。
SELF_SEAT_START = {"甲": "亥", "乙": "午", "丙": "寅", "丁": "酉", "戊": "寅", "己": "酉", "庚": "巳", "辛": "子", "壬": "申", "癸": "卯"}

# A small, explicit catalogue keeps true-solar-time behaviour reproducible in
# the first release.  Users may also send latitude/longitude directly; this is
# not intended to replace a full geocoding or historical timezone service.
LOCATION_PROFILES: tuple[dict[str, Any], ...] = (
    {"id": "hong-kong", "name": "香港", "aliases": ("香港", "九龙", "油尖旺"), "latitude": 22.3193, "longitude": 114.1694, "timezone": "Asia/Hong_Kong"},
    {"id": "beijing", "name": "北京", "aliases": ("北京", "北京市"), "latitude": 39.9042, "longitude": 116.4074, "timezone": "Asia/Shanghai"},
    {"id": "shenyang", "name": "沈阳", "aliases": ("沈阳", "沈阳市", "沈河区", "辽宁"), "latitude": 41.8057, "longitude": 123.4315, "timezone": "Asia/Shanghai"},
    {"id": "shanghai", "name": "上海", "aliases": ("上海", "上海市"), "latitude": 31.2304, "longitude": 121.4737, "timezone": "Asia/Shanghai"},
    {"id": "taipei", "name": "台北", "aliases": ("台北", "台湾"), "latitude": 25.0330, "longitude": 121.5654, "timezone": "Asia/Taipei"},
    {"id": "singapore", "name": "新加坡", "aliases": ("新加坡",), "latitude": 1.3521, "longitude": 103.8198, "timezone": "Asia/Singapore"},
    {"id": "perth", "name": "珀斯", "aliases": ("珀斯", "Perth", "Australia/Perth"), "latitude": -31.9523, "longitude": 115.8613, "timezone": "Australia/Perth"},
    {"id": "london", "name": "伦敦", "aliases": ("伦敦", "London", "Europe/London"), "latitude": 51.5072, "longitude": -0.1276, "timezone": "Europe/London"},
    {"id": "los-angeles", "name": "洛杉矶", "aliases": ("洛杉矶", "Los Angeles", "America/Los_Angeles"), "latitude": 34.0522, "longitude": -118.2437, "timezone": "America/Los_Angeles"},
)

PILLAR_ACCESSORS = (
    ("年柱", "getYear", "getYearHideGan", "getYearDiShi", "getYearXun", "getYearXunKong"),
    ("月柱", "getMonth", "getMonthHideGan", "getMonthDiShi", "getMonthXun", "getMonthXunKong"),
    ("日柱", "getDay", "getDayHideGan", "getDayDiShi", "getDayXun", "getDayXunKong"),
    ("时柱", "getTime", "getTimeHideGan", "getTimeDiShi", "getTimeXun", "getTimeXunKong"),
)

UNKNOWN_TIME_CANDIDATES = (
    ("子", "子时（23:00–次日 00:59）", 0),
    ("丑", "丑时（01:00–02:59）", 2),
    ("寅", "寅时（03:00–04:59）", 4),
    ("卯", "卯时（05:00–06:59）", 6),
    ("辰", "辰时（07:00–08:59）", 8),
    ("巳", "巳时（09:00–10:59）", 10),
    ("午", "午时（11:00–12:59）", 12),
    ("未", "未时（13:00–14:59）", 14),
    ("申", "申时（15:00–16:59）", 16),
    ("酉", "酉时（17:00–18:59）", 18),
    ("戌", "戌时（19:00–20:59）", 20),
    ("亥", "亥时（21:00–22:59）", 22),
)


def _resolve_location(location: str, latitude: float | None, longitude: float | None) -> dict[str, Any] | None:
    if longitude is not None:
        return {
            "id": "custom",
            "name": location or "自定义地点",
            "latitude": latitude,
            "longitude": longitude,
            "matched": False,
        }
    value = (location or "").strip().lower()
    if not value:
        return None
    for profile in LOCATION_PROFILES:
        if any(alias.lower() in value for alias in profile["aliases"]):
            return {**profile, "matched": True}
    return None


def _equation_of_time_minutes(local_date: datetime) -> float:
    """Approximate solar equation of time for a transparent first release."""
    day_of_year = local_date.timetuple().tm_yday
    angle = 2 * pi * (day_of_year - 81) / 364
    return 9.87 * sin(2 * angle) - 7.53 * cos(angle) - 1.5 * sin(angle)


def _apply_true_solar_time(
    local_datetime: datetime,
    timezone: str,
    location: dict[str, Any] | None,
) -> tuple[datetime, float, str | None]:
    if not location or location.get("longitude") is None:
        return local_datetime, 0.0, "缺少可核对的经度"
    try:
        aware = local_datetime.replace(tzinfo=ZoneInfo(timezone))
        utc_offset_hours = (aware.utcoffset() or timedelta(0)).total_seconds() / 3600
    except (ZoneInfoNotFoundError, ValueError):
        return local_datetime, 0.0, f"无法解析时区 {timezone}"
    standard_meridian = utc_offset_hours * 15
    longitude_correction = 4 * (float(location["longitude"]) - standard_meridian)
    equation = _equation_of_time_minutes(local_datetime)
    correction = longitude_correction + equation
    return local_datetime + timedelta(minutes=correction), correction, None


def _ten_god(day_stem: str, other_stem: str) -> str:
    day_element = STEM_ELEMENT[day_stem]
    other_element = STEM_ELEMENT[other_stem]
    same_polarity = STEM_POLARITY[day_stem] == STEM_POLARITY[other_stem]
    if other_element == day_element:
        return "比肩" if same_polarity else "劫财"
    if ELEMENT_GENERATED_BY[day_element] == other_element:
        return "食神" if same_polarity else "伤官"
    if ELEMENT_CONTROLLED_BY[day_element] == other_element:
        return "偏财" if same_polarity else "正财"
    if ELEMENT_CONTROLLED_BY[other_element] == day_element:
        return "七杀" if same_polarity else "正官"
    return "偏印" if same_polarity else "正印"


def _self_seat(stem: str, branch: str) -> str:
    """Return the traditional twelve-stage label for a stem in its own branch."""
    start = EARTHLY_BRANCHES.index(SELF_SEAT_START[stem])
    target = EARTHLY_BRANCHES.index(branch)
    distance = (target - start) % 12
    if STEM_POLARITY[stem] == "阴":
        distance = (start - target) % 12
    return CHANG_SHENG_STAGES[distance]


def _lunar_from_input(
    *,
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    calendar: str,
    leap_month: bool,
) -> tuple[Solar, Solar, dict[str, Any]]:
    if calendar == "gregorian":
        civil_solar = Solar.fromYmdHms(year, month, day, hour, minute, 0)
        return civil_solar, civil_solar, {"calendar": "gregorian"}
    if month < 1 or month > 12:
        raise ValueError("农历月份必须是 1 到 12")
    lunar_month = -month if leap_month else month
    lunar = Lunar.fromYmdHms(year, lunar_month, day, hour, minute, 0)
    civil_solar = lunar.getSolar()
    return civil_solar, civil_solar, {
        "calendar": "lunar",
        "lunar_year": year,
        "lunar_month": month,
        "lunar_day": day,
        "leap_month": leap_month,
    }


def _solar_text(solar: Any) -> str:
    try:
        return solar.toYmdHms()
    except AttributeError:
        return str(solar)


def _nearby_terms(lunar: Any) -> list[dict[str, str]]:
    table = lunar.getJieQiTable()
    terms = []
    for name, solar in table.items():
        if name in SOLAR_TERM_NAMES:
            terms.append({"name": name, "at": _solar_text(solar)})
    terms = sorted(terms, key=lambda item: item["at"])
    target = datetime.strptime(lunar.getSolar().toYmdHms(), "%Y-%m-%d %H:%M:%S")
    before = [item for item in terms if datetime.strptime(item["at"], "%Y-%m-%d %H:%M:%S") <= target]
    after = [item for item in terms if datetime.strptime(item["at"], "%Y-%m-%d %H:%M:%S") > target]
    return before[-2:] + after[:2]


def _yun_year_payload(item: Any, *, fast_calendar_year: bool = False) -> dict[str, Any]:
    year = item.getYear()
    gan_zhi = (
        HEAVENLY_STEMS[(year - 4) % 10] + EARTHLY_BRANCHES[(year - 4) % 12]
        if fast_calendar_year
        else item.getGanZhi()
    )
    payload = {
        "index": item.getIndex(),
        "age": item.getAge(),
        "year": year,
        "gan_zhi": gan_zhi,
    }
    # LiuNian.getXun()/getXunKong() repeatedly constructs full lunar objects
    # and adds several seconds for 120 rows.  The UI does not expose those two
    # optional labels, so keep them only for the inexpensive XiaoYun payload.
    if not fast_calendar_year:
        payload["xun"] = item.getXun()
        payload["xun_kong"] = item.getXunKong()
    return payload


def _dayun(eight_char: Any, gender: str) -> dict[str, Any] | None:
    if gender not in {"male", "female"}:
        return None
    yun = eight_char.getYun(1 if gender == "male" else 0)
    periods = []
    # lunar-python includes an index-0 pre-start segment.  The next twelve
    # objects are the actual ten-year periods exposed by mature chart tools.
    for period in yun.getDaYun(13)[1:]:
        periods.append(
            {
                "index": period.getIndex(),
                "gan_zhi": period.getGanZhi(),
                "start_year": period.getStartYear(),
                "end_year": period.getEndYear(),
                "start_age": period.getStartAge(),
                "end_age": period.getEndAge(),
                "xun": period.getXun(),
                "xun_kong": period.getXunKong(),
                "xiaoyun": [_yun_year_payload(item) for item in period.getXiaoYun()],
                "liunian": [_yun_year_payload(item, fast_calendar_year=True) for item in period.getLiuNian()],
            }
        )
    return {
        "gender_rule": "阳男阴女顺行、阴男阳女逆行（lunar-python 默认规则）",
        "direction": "顺行" if yun.isForward() else "逆行",
        "start_year": yun.getStartYear(),
        "start_month": yun.getStartMonth(),
        "start_day": yun.getStartDay(),
        "start_hour": yun.getStartHour(),
        "start_solar": _solar_text(yun.getStartSolar()),
        "periods": periods,
    }


def build_chart(
    *,
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    gender: str = "unspecified",
    timezone: str = "Asia/Shanghai",
    location: str = "",
    true_solar_time: bool = False,
    calendar: str = "gregorian",
    leap_month: bool = False,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    civil_solar, _, calendar_input = _lunar_from_input(
        year=year,
        month=month,
        day=day,
        hour=hour,
        minute=minute,
        calendar=calendar,
        leap_month=leap_month,
    )
    civil_datetime = datetime.strptime(civil_solar.toYmdHms(), "%Y-%m-%d %H:%M:%S")
    resolved_location = _resolve_location(location, latitude, longitude)
    calculated_datetime = civil_datetime
    correction_minutes = 0.0
    correction_error = None
    if true_solar_time:
        calculated_datetime, correction_minutes, correction_error = _apply_true_solar_time(
            civil_datetime, timezone, resolved_location
        )
    solar = Solar.fromYmdHms(
        calculated_datetime.year,
        calculated_datetime.month,
        calculated_datetime.day,
        calculated_datetime.hour,
        calculated_datetime.minute,
        calculated_datetime.second,
    )
    lunar = solar.getLunar()
    eight = lunar.getEightChar()
    pillars = lunar.getBaZi()
    pillar_names = ("年柱", "月柱", "日柱", "时柱")

    pillar_rows = []
    day_stem = eight.getDayGan()
    for index, (name, pillar) in enumerate(zip(pillar_names, pillars)):
        _, _, hide_method, di_shi_method, xun_method, xun_kong_method = PILLAR_ACCESSORS[index]
        hidden_stems = getattr(eight, hide_method)()
        pillar_rows.append(
            {
                "name": name,
                "value": pillar,
                "stem": pillar[0],
                "branch": pillar[1],
                "wuxing": lunar.getBaZiWuXing()[index],
                "na_yin": lunar.getBaZiNaYin()[index],
                "stem_relation": lunar.getBaZiShiShenGan()[index],
                "branch_relation": lunar.getBaZiShiShenZhi()[index],
                "hidden_stems": hidden_stems,
                "hidden_stem_relations": [_ten_god(day_stem, stem) for stem in hidden_stems],
                "auxiliary_relations": [_ten_god(day_stem, stem) for stem in hidden_stems],
                "di_shi": getattr(eight, di_shi_method)(),
                "xing_yun": getattr(eight, di_shi_method)(),
                "self_seat": _self_seat(pillar[0], pillar[1]),
                "xun": getattr(eight, xun_method)(),
                "xun_kong": getattr(eight, xun_kong_method)(),
            }
        )

    element_counts: Counter[str] = Counter()
    for value in lunar.getBaZiWuXing():
        for element in value:
            if element in ELEMENTS:
                element_counts[element] += 1

    warnings = []
    if true_solar_time and correction_error:
        warnings.append(f"已请求真太阳时，但{correction_error}；本次仍按民用时间计算。")
    elif true_solar_time:
        warnings.append(
            f"已应用地点真太阳时近似校正（{correction_minutes:+.1f} 分钟）；仍需复核历史时区和流派边界。"
        )
    else:
        warnings.append("第一阶段按输入的当地民用时间计算；未应用真太阳时、夏令时和经度修正。")
    if calendar == "lunar":
        warnings.append("农历输入已先转换为对应公历时刻，再按节气规则生成四柱；闰月需单独标记。")
    if timezone != "Asia/Shanghai":
        warnings.insert(0, f"当前时区为 {timezone}；请复核历史时区和节气边界。")
    if hour in (23, 0):
        warnings.insert(0, "出生时间接近子时换日边界；不同流派可能产生不同日柱。")

    extra_pillars = [
        {"key": "tai_yuan", "label": "胎元", "value": eight.getTaiYuan(), "na_yin": eight.getTaiYuanNaYin(), "explanation": "按月柱规则推得的传统辅助柱。"},
        {"key": "tai_xi", "label": "胎息", "value": eight.getTaiXi(), "na_yin": eight.getTaiXiNaYin(), "explanation": "按日柱规则推得的传统辅助柱。"},
        {"key": "ming_gong", "label": "命宫", "value": eight.getMingGong(), "na_yin": eight.getMingGongNaYin(), "explanation": "部分流派使用的辅助宫位，不是四柱本身。"},
        {"key": "shen_gong", "label": "身宫", "value": eight.getShenGong(), "na_yin": eight.getShenGongNaYin(), "explanation": "部分流派使用的辅助宫位，不是四柱本身。"},
    ]
    field_explanations = {
        "pillars": "四柱是出生年、月、日、时各自的一组干支记号；它们是计算结果，不是现实评价。",
        "day_master": "日主是日柱的天干，只是传统关系计算的参照点。",
        "elements": "五行计数只统计四柱显性干支，不能当作吉凶分数或健康判断。",
        "solar_terms": "节气是太阳周年运动的历法节点，也是月柱边界；靠近交界时需要复核精确时刻。",
        "di_shi": "十二长生是传统术语，用于描述干支在时序中的阶段；不同流派可能采用不同解释。",
        "auxiliary_relations": "副星是把地支藏干按日主映射出的十神关系名称；它是传统术语，不是现实身份判断。",
        "self_seat": "自坐是每柱天干落在自身地支时对应的十二长生阶段；它与以日主观察全盘的星运口径不同。",
        "kong_wang": "空亡是按每柱旬序标出的地支区间；不同流派对它的使用方式并不一致。",
        "na_yin": "纳音是干支组合的传统名称，只作为资料字段展示，不单独推出吉凶。",
        "shen_sha": "神煞按当前登记的 common-v3 规则计算；每项会标明以日干、日支、月支、年干或年支取法，只报告命中和规则依据，不代表完整流派神煞表。",
        "dayun": "大运是按规则排列的十年阶段序列；本产品只展示序列，不预测确定事件。",
        "advanced": "胎元、胎息、命宫、身宫和空亡属于进阶字段，先看四柱和输入边界即可。",
    }
    novice_summary = [
        {"key": "input", "label": "先确认输入", "value": civil_solar.toYmdHms(), "explanation": "地点和时区会影响边界校正；不确定时不要强行补全。"},
        {"key": "pillars", "label": "四柱", "value": " ".join(pillars), "explanation": field_explanations["pillars"]},
        {"key": "day_master", "label": "日主", "value": f"{day_stem}{STEM_ELEMENT[day_stem]}", "explanation": field_explanations["day_master"]},
        {"key": "elements", "label": "五行显性计数", "value": "、".join(f"{item['name']}{item['count']}" for item in [{"name": element, "count": element_counts[element]} for element in ELEMENTS]), "explanation": field_explanations["elements"]},
    ]
    return {
        "engine": {"name": "lunar-python", "version": "1.4.8", "policy": "solar-calendar-v1"},
        "input": {
            **calendar_input,
            "calendar": calendar,
            "local_datetime": civil_solar.toYmdHms(),
            "civil_local_datetime": civil_solar.toYmdHms(),
            "calculated_local_datetime": solar.toYmdHms(),
            "timezone": timezone,
            "location": location,
            "location_profile": resolved_location["name"] if resolved_location else None,
            "latitude": resolved_location.get("latitude") if resolved_location else latitude,
            "longitude": resolved_location.get("longitude") if resolved_location else longitude,
            "gender": gender,
            "true_solar_time_requested": true_solar_time,
            "true_solar_time_applied": true_solar_time and correction_error is None,
            "true_solar_correction_minutes": round(correction_minutes, 1),
        },
        "solar": {"date": solar.toYmd(), "time": solar.toYmdHms(), "civil_date": civil_solar.toYmd(), "civil_time": civil_solar.toYmdHms()},
        "lunar": {
            "text": lunar.toString(),
            "year": lunar.getYearInChinese(),
            "month": lunar.getMonthInChinese(),
            "day": lunar.getDayInChinese(),
            "animal": lunar.getYearShengXiao(),
        },
        "pillars": pillar_rows,
        "day_master": {
            "stem": day_stem,
            "wuxing": STEM_ELEMENT[day_stem],
            "yin_yang": STEM_POLARITY[day_stem],
        },
        "elements": [
            {"name": element, "count": element_counts[element]}
            for element in ELEMENTS
        ],
        "nearby_solar_terms": _nearby_terms(lunar),
        "dayun": _dayun(eight, gender),
        "extra_pillars": extra_pillars,
        "kong_wang": {
            "year": eight.getYearXunKong(),
            "month": eight.getMonthXunKong(),
            "day": eight.getDayXunKong(),
            "time": eight.getTimeXunKong(),
        },
        "shen_sha": calculate_shen_sha(pillar_rows),
        "novice_summary": novice_summary,
        "field_explanations": field_explanations,
        "warnings": warnings,
    }


def build_unknown_time_chart(
    *,
    year: int,
    month: int,
    day: int,
    gender: str = "unspecified",
    timezone: str = "Asia/Shanghai",
    location: str = "",
    calendar: str = "gregorian",
    leap_month: bool = False,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    """Build a representative chart plus all 12 possible time-branch candidates.

    The representative chart is retained for backwards-compatible consumers, but
    its input is explicitly marked as unknown and must not be presented as exact.
    """
    candidate_charts = [
        build_chart(
            year=year,
            month=month,
            day=day,
            hour=representative_hour,
            minute=0,
            gender=gender,
            timezone=timezone,
            location=location,
            true_solar_time=False,
            calendar=calendar,
            leap_month=leap_month,
            latitude=latitude,
            longitude=longitude,
        )
        for _, _, representative_hour in UNKNOWN_TIME_CANDIDATES
    ]
    representative = candidate_charts[0]
    representative["input"].update({
        "time_unknown": True,
        "hour": None,
        "minute": None,
        "representative_time": "00:00",
        "true_solar_time_requested": False,
        "true_solar_time_applied": False,
        "true_solar_correction_minutes": 0.0,
    })
    representative["warnings"] = [
        "未提供具体出生时辰；以下仅列出 12 个时辰候选，不将 00:00 视为真实出生时间。",
        "年柱、月柱、日柱通常可先作为共同基础；时柱相关内容需等时辰确认后再解读。",
        "子时横跨 23:00–次日 01:00，23:00 换日还是 00:00 换日存在流派差异，本列表以输入日期的 00:00 作为子时代表。",
    ]
    representative["time_candidates"] = [
        {
            "branch": branch,
            "label": label,
            "representative_time": f"{representative_hour:02d}:00",
            "pillars": [item["value"] for item in chart["pillars"]],
            "day_master": chart["day_master"],
            "dayun_start": chart["dayun"]["start_solar"] if chart["dayun"] else None,
        }
        for (branch, label, representative_hour), chart in zip(UNKNOWN_TIME_CANDIDATES, candidate_charts)
    ]
    return representative
