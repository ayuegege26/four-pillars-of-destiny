from __future__ import annotations

import unittest

from api.charting import build_chart, build_unknown_time_chart


class ChartingTests(unittest.TestCase):
    def test_known_sample_is_deterministic(self) -> None:
        chart = build_chart(
            year=1994, month=8, day=16, hour=14, minute=30,
            gender="male", timezone="Asia/Shanghai", location="香港",
        )
        self.assertEqual("甲戌 壬申 甲戌 辛未", " ".join(item["value"] for item in chart["pillars"]))
        self.assertEqual({"stem": "甲", "wuxing": "木", "yin_yang": "阳"}, chart["day_master"])
        self.assertEqual(12, len(chart["dayun"]["periods"]))
        first_period = chart["dayun"]["periods"][0]
        self.assertEqual(10, len(first_period["liunian"]))
        self.assertEqual({"year": 2002, "gan_zhi": "壬午", "age": 9}, {
            key: first_period["liunian"][0][key] for key in ("year", "gan_zhi", "age")
        })

    def test_lunar_input_matches_equivalent_gregorian_pillars(self) -> None:
        gregorian = build_chart(
            year=1994, month=8, day=16, hour=14, minute=30,
            gender="unspecified", timezone="Asia/Shanghai",
        )
        lunar = build_chart(
            year=1994, month=7, day=10, hour=14, minute=30,
            gender="unspecified", timezone="Asia/Shanghai", calendar="lunar",
        )
        self.assertEqual(
            [item["value"] for item in gregorian["pillars"]],
            [item["value"] for item in lunar["pillars"]],
        )
        self.assertEqual("1994-08-16 14:30:00", lunar["input"]["civil_local_datetime"])

    def test_leap_lunar_month_input_is_converted(self) -> None:
        chart = build_chart(
            year=2023, month=2, day=1, hour=12, minute=0,
            calendar="lunar", leap_month=True,
        )
        self.assertTrue(chart["input"]["leap_month"])
        self.assertEqual("2023-03-22 12:00:00", chart["input"]["civil_local_datetime"])

    def test_hong_kong_true_solar_time_is_applied_without_changing_pillars(self) -> None:
        civil = build_chart(
            year=1994, month=8, day=16, hour=14, minute=30,
            timezone="Asia/Hong_Kong", location="\u9999\u6e2f",
        )
        corrected = build_chart(
            year=1994, month=8, day=16, hour=14, minute=30,
            timezone="Asia/Hong_Kong", location="\u9999\u6e2f", true_solar_time=True,
        )
        self.assertTrue(corrected["input"]["true_solar_time_applied"])
        self.assertAlmostEqual(-27.2, corrected["input"]["true_solar_correction_minutes"], delta=0.2)
        self.assertEqual(
            [item["value"] for item in civil["pillars"]],
            [item["value"] for item in corrected["pillars"]],
        )

    def test_shenyang_profile_applies_reproducible_solar_correction(self) -> None:
        chart = build_chart(
            year=2005, month=10, day=26, hour=9, minute=10,
            gender="male", timezone="Asia/Shanghai", location="辽宁省沈阳市沈河区",
            true_solar_time=True,
        )
        self.assertEqual("沈阳", chart["input"]["location_profile"])
        self.assertTrue(chart["input"]["true_solar_time_applied"])
        self.assertAlmostEqual(30.1, chart["input"]["true_solar_correction_minutes"], delta=0.2)
        self.assertEqual(["乙酉", "丙戌", "癸未", "丁巳"], [item["value"] for item in chart["pillars"]])

    def test_boundary_input_is_not_silently_normalized(self) -> None:
        chart = build_chart(
            year=2024, month=2, day=10, hour=23, minute=30,
            gender="unspecified", timezone="Australia/Perth", location="珀斯",
            true_solar_time=True,
        )
        warning_text = " ".join(chart["warnings"])
        self.assertIn("子时", warning_text)
        self.assertIn("真太阳时", warning_text)
        self.assertIn("Australia/Perth", warning_text)
        self.assertIsNone(chart["dayun"])

    def test_unknown_time_returns_all_candidates_without_fake_exact_time(self) -> None:
        chart = build_unknown_time_chart(
            year=1994, month=8, day=16, gender="male", timezone="Asia/Shanghai",
        )
        self.assertTrue(chart["input"]["time_unknown"])
        self.assertIsNone(chart["input"]["hour"])
        self.assertEqual(12, len(chart["time_candidates"]))
        self.assertEqual(
            chart["time_candidates"][0]["pillars"][:3],
            chart["time_candidates"][-1]["pillars"][:3],
        )
        self.assertGreater(len({item["pillars"][3] for item in chart["time_candidates"]}), 1)
        self.assertIn("子时", " ".join(chart["warnings"]))

    def test_nearby_terms_surround_birth_time(self) -> None:
        chart = build_chart(
            year=1994, month=8, day=16, hour=14, minute=30,
            gender="unspecified",
        )
        names = [item["name"] for item in chart["nearby_solar_terms"]]
        self.assertIn("立秋", names)
        self.assertIn("处暑", names)
        self.assertEqual(4, len(names))

    def test_common_shen_sha_are_computed_with_explicit_rule_set(self) -> None:
        chart = build_chart(
            year=1994, month=8, day=16, hour=14, minute=30,
            gender="unspecified", timezone="Asia/Shanghai",
        )
        self.assertEqual("computed", chart["shen_sha"]["status"])
        self.assertEqual("common-v3", chart["shen_sha"]["rule_set"])
        hits = {(item["id"], tuple(item["matched_pillars"])) for item in chart["shen_sha"]["items"]}
        self.assertIn(("tian_yi_gui_ren", ("时柱",)), hits)
        self.assertIn(("yi_ma", ("月柱",)), hits)
        self.assertIn(("hua_gai", ("年柱", "日柱")), hits)

    def test_extended_shen_sha_preserves_its_basis(self) -> None:
        chart = build_chart(year=2005, month=10, day=26, hour=9, minute=10, gender="male")
        self.assertEqual("common-v3", chart["shen_sha"]["rule_set"])
        hits = {(item["id"], item["basis"], tuple(item["matched_pillars"])) for item in chart["shen_sha"]["items"]}
        self.assertIn(("tian_yi_medical", "month_branch", ("年柱",)), hits)
        self.assertIn(("tai_ji_gui_ren", "day_stem", ("时柱",)), hits)
        self.assertIn(("de_xiu_gui_ren", "month_branch", ("月柱", "时柱")), hits)
        self.assertIn(("jin_yu", "year_stem", ("时柱",)), hits)
        self.assertIn(("gua_su", "year_branch", ("日柱",)), hits)
        self.assertIn(("shi_ling_day", "day_pillar", ("日柱",)), hits)
        self.assertIn(("diao_ke", "year_branch", ("日柱",)), hits)
        self.assertIn(("fei_ren", "day_stem", ("日柱",)), hits)
        self.assertIn(("xue_ren", "month_branch", ("年柱",)), hits)


if __name__ == "__main__":
    unittest.main()
