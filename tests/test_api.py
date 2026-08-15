from __future__ import annotations

import unittest

from fastapi import HTTPException

from api.app import ChartReferenceRequest, ChartRequest, _reference_field_matches, _select_diverse_chart_references, chart_reference_query, chart_references, create_chart, locations, reference_status, terms


class ApiBoundaryTests(unittest.TestCase):
    def test_invalid_calendar_date_returns_422(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            create_chart(ChartRequest(year=2024, month=2, day=30, hour=12, minute=0))
        self.assertEqual(422, raised.exception.status_code)

    def test_timezone_requires_iana_shape(self) -> None:
        with self.assertRaises(ValueError):
            ChartRequest(year=2024, month=2, day=29, hour=12, minute=0, timezone='UTC+8')
        with self.assertRaises(ValueError):
            ChartRequest(year=2024, month=2, day=29, hour=12, minute=0, timezone='Asia/NotAPlace')

    def test_invalid_calendar_combinations_return_422(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            create_chart(ChartRequest(
                year=2024, month=1, day=1, hour=12, minute=0,
                calendar="gregorian", leap_month=True,
            ))
        self.assertEqual(422, raised.exception.status_code)

        with self.assertRaises(HTTPException) as raised:
            create_chart(ChartRequest(
                year=2023, month=4, day=1, hour=12, minute=0,
                calendar="lunar", leap_month=True,
            ))
        self.assertEqual(422, raised.exception.status_code)

    def test_unknown_time_requires_explicit_flag_and_disables_true_solar_time(self) -> None:
        with self.assertRaises(ValueError):
            ChartRequest(year=2024, month=2, day=29)
        with self.assertRaises(ValueError):
            ChartRequest(year=2024, month=2, day=29, hour=12, minute=0, time_unknown=True)
        with self.assertRaises(ValueError):
            ChartRequest(year=2024, month=2, day=29, time_unknown=True, true_solar_time=True)

        result = create_chart(ChartRequest(year=2024, month=2, day=29, time_unknown=True))
        self.assertTrue(result["chart"]["input"]["time_unknown"])
        self.assertEqual(12, len(result["chart"]["time_candidates"]))

    def test_locations_endpoint_exposes_hong_kong_profile(self) -> None:
        payload = locations()
        hong_kong = next(item for item in payload["items"] if item["id"] == "hong-kong")
        self.assertEqual("Asia/Hong_Kong", hong_kong["timezone"])
        self.assertAlmostEqual(114.1694, hong_kong["longitude"])
        shenyang = next(item for item in payload["items"] if item["id"] == "shenyang")
        self.assertEqual("Asia/Shanghai", shenyang["timezone"])
        self.assertAlmostEqual(123.4315, shenyang["longitude"])

    def test_terms_endpoint_returns_complete_seeded_set(self) -> None:
        payload = terms(q=None, category=None, system=None, limit=200)
        self.assertEqual(62, payload["total"])
        self.assertEqual(62, len(payload["items"]))

    def test_reference_status_keeps_retrieval_separate_from_ai(self) -> None:
        payload = reference_status()
        self.assertGreaterEqual(payload["documents"], 225)
        self.assertGreaterEqual(payload["chunks"], 4449)
        self.assertGreaterEqual(payload["systems"]["bazi"]["documents"], 120)
        self.assertGreaterEqual(payload["systems"]["xingming"]["documents"], 65)
        self.assertGreaterEqual(payload["systems"]["calendar"]["documents"], 43)
        self.assertTrue(payload["separate_from_ai_analysis"])
        self.assertIsInstance(payload["semantic_search_ready"], bool)
        self.assertIn("BAAI/bge-small-zh-v1.5", payload["indexed_embedding_models"])

    def test_chart_reference_query_is_deterministic_and_not_an_interpretation(self) -> None:
        chart = create_chart(ChartRequest(year=2005, month=10, day=26, hour=9, minute=10, gender="male"))["chart"]
        query, terms_found = chart_reference_query(chart)
        self.assertIn("癸水", query)
        self.assertIn("丙戌月", query)
        self.assertIn("四柱乙酉 丙戌 癸未 丁巳", query)
        self.assertIn("副星", query)
        self.assertIn("星运", query)
        self.assertIn("自坐", query)
        self.assertIn("纳音", query)
        self.assertIn("神煞", query)
        self.assertTrue(any(item.startswith("神煞") for item in terms_found))

    def test_shenyang_reference_chart_matches_pillars_and_exposes_advanced_fields(self) -> None:
        payload = create_chart(ChartRequest(
            year=2005, month=10, day=26, hour=9, minute=10, gender="male",
            timezone="Asia/Shanghai", location="辽宁省沈阳市沈河区", true_solar_time=True,
        ))
        chart = payload["chart"]
        self.assertEqual(["乙酉", "丙戌", "癸未", "丁巳"], [item["value"] for item in chart["pillars"]])
        self.assertEqual("沈阳", chart["input"]["location_profile"])
        self.assertTrue(chart["input"]["true_solar_time_applied"])
        self.assertAlmostEqual(30.1, chart["input"]["true_solar_correction_minutes"], delta=0.2)
        self.assertTrue(all(item["auxiliary_relations"] for item in chart["pillars"]))
        self.assertTrue(all(item["xing_yun"] and item["self_seat"] and item["xun_kong"] and item["na_yin"] for item in chart["pillars"]))
        self.assertEqual("computed", chart["shen_sha"]["status"])
        self.assertTrue(chart["shen_sha"]["items"])

    def test_chart_reference_endpoint_returns_cited_passages_only(self) -> None:
        chart = create_chart(ChartRequest(year=2005, month=10, day=26, hour=9, minute=10, gender="male"))["chart"]
        payload = chart_references(ChartReferenceRequest(chart=chart, limit=3, system="bazi"))
        self.assertTrue(payload["separate_from_ai_analysis"])
        self.assertEqual("deterministic_chart_fields", payload["source"])
        self.assertIn("不构成", payload["notice"])
        self.assertTrue(all(item["system"] == "bazi" for item in payload["items"]))
        self.assertTrue(all(item["source_url"].startswith("https://") for item in payload["items"]))
        self.assertTrue(all(item["matched_fields"] for item in payload["items"]))
        self.assertIn("副星", payload["field_searches"])
        self.assertIn("空亡", payload["field_searches"])

    def test_shenyang_chart_has_direct_references_for_displayed_advanced_fields(self) -> None:
        chart = create_chart(ChartRequest(
            year=2005, month=10, day=26, hour=9, minute=10, gender="male",
            timezone="Asia/Shanghai", location="辽宁省沈阳市沈河区", true_solar_time=True,
        ))["chart"]
        # The visible chart panel requests eight references. Keep the test at
        # that real UI limit so a future rank change cannot hide a displayed
        # field behind extra results.
        payload = chart_references(ChartReferenceRequest(chart=chart, limit=8, system="bazi"))
        for field in ("副星", "星运", "自坐", "空亡", "纳音", "神煞"):
            self.assertGreater(payload["field_searches"].get(field, 0), 0, field)
        matched = {field for item in payload["items"] for field in item["matched_fields"]}
        self.assertTrue({"副星", "星运", "自坐", "空亡", "纳音", "神煞"}.issubset(matched))
        self.assertGreaterEqual(payload["reference_summary"]["source_count"], 4)
        self.assertEqual(len(payload["items"]), payload["reference_summary"]["passage_count"])

    def test_reference_field_labels_require_direct_terms_not_vector_similarity(self) -> None:
        fields = [
            ("四柱", "四柱乙酉 丙戌 癸未 丁巳"),
            ("纳音", "纳音 泉中水 屋上土 杨柳木 沙中土"),
            ("副星", "副星 七杀 偏印 偏财 正印 正官 正财 食神"),
            ("星运", "星运 十二长生 墓 病 胎 衰"),
            ("自坐", "自坐 乙酉绝 丙戌墓 癸未墓 丁巳帝旺"),
            ("空亡", "空亡 午未 申酉 子丑"),
            ("神煞", "神煞 天乙贵人 太极贵人 飞刃"),
        ]
        self.assertEqual(
            {"纳音", "副星", "空亡", "神煞"},
            set(_reference_field_matches("纳音杨柳木；十神见七杀、偏财；空亡申酉；神煞见天乙贵人、飞刃。", fields)),
        )
        self.assertEqual(
            {"自坐"},
            set(_reference_field_matches("癸未自坐墓，须另观月令。", fields)),
        )
        self.assertEqual(
            ["综合盘面字段"],
            _reference_field_matches("命造癸未日，另有甲子、丙寅两柱作为其他例证。", fields),
        )
        self.assertEqual(
            ["四柱"],
            _reference_field_matches("命造乙酉、丙戌、癸未、丁巳四柱已列。", fields),
        )
        self.assertEqual(
            ["星运"],
            _reference_field_matches("五行寄生十二宫：长生、沐浴、冠带、临官、帝旺、衰、病、死、墓、绝、胎、养。", fields),
        )
        self.assertEqual(["综合盘面字段"], _reference_field_matches("此段仅与整体结构相近。", fields))

    def test_chart_reference_selection_prefers_directly_uncovered_fields(self) -> None:
        items = [
            {"chunk_id": 1, "score": 0.90, "matched_fields": ["四柱"]},
            {"chunk_id": 2, "score": 0.80, "matched_fields": ["纳音"]},
            {"chunk_id": 3, "score": 0.95, "matched_fields": ["四柱"]},
            {"chunk_id": 4, "score": 0.70, "matched_fields": ["综合盘面字段"]},
        ]
        selected = _select_diverse_chart_references(items, 2)
        self.assertEqual({"四柱", "纳音"}, {label for item in selected for label in item["matched_fields"]})

    def test_chart_reference_selection_keeps_one_passage_per_source_page(self) -> None:
        items = [
            {"chunk_id": 1, "external_id": "book:one", "score": 0.90, "matched_fields": ["四柱"]},
            {"chunk_id": 2, "external_id": "book:one", "score": 0.99, "matched_fields": ["纳音"]},
            {"chunk_id": 3, "external_id": "book:two", "score": 0.80, "matched_fields": ["空亡"]},
        ]
        selected = _select_diverse_chart_references(items, 3)
        self.assertEqual(2, len(selected))
        self.assertEqual({"book:one", "book:two"}, {item["external_id"] for item in selected})

    def test_chart_reference_selection_prefers_a_new_source_after_field_coverage(self) -> None:
        items = [
            {"chunk_id": 1, "external_id": "edition-a:one", "source_id": "edition-a", "score": 0.95, "matched_fields": ["四柱", "副星"]},
            {"chunk_id": 2, "external_id": "edition-a:two", "source_id": "edition-a", "score": 0.94, "matched_fields": ["四柱"]},
            {"chunk_id": 3, "external_id": "edition-b:one", "source_id": "edition-b", "score": 0.80, "matched_fields": ["空亡"]},
            {"chunk_id": 4, "external_id": "edition-c:one", "source_id": "edition-c", "score": 0.70, "matched_fields": ["综合盘面字段"]},
            {"chunk_id": 5, "external_id": "edition-a:three", "source_id": "edition-a", "score": 0.99, "matched_fields": ["综合盘面字段"]},
        ]
        selected = _select_diverse_chart_references(items, 4)
        self.assertEqual({"edition-a", "edition-b", "edition-c"}, {item["source_id"] for item in selected[:3]})


if __name__ == '__main__':
    unittest.main()
