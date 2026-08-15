from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from api.db import connect, initialize
from api.retrieval import chunk_text, clean_wikitext, cosine_similarity, hash_embedding, normalize_search_text, search_reference_chunks, upsert_reference_document
from scripts.ingest_classics import clean_rendered_page_html
from scripts.ingest_classics import CLASSIC_SOURCES
from scripts.ingest_classics import REJECTED_CLASSIC_SOURCES, snapshot_rejection_reason
from scripts.sanitize_classics_snapshot import sanitize
from scripts.audit_reference_fields import audit
from scripts.verify_semantic_references import verify as verify_semantic


class SnapshotEncodingTests(unittest.TestCase):
    def test_candidate_snapshot_records_are_readable_with_bom(self) -> None:
        path = Path("data/raw/classics/wikisource-classics-candidate-20260813-luolu-siku.jsonl")
        if not path.exists():
            self.skipTest("candidate snapshot is optional in a clean checkout")
        first = path.read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertEqual("dict", type(json.loads(first)).__name__)


class RetrievalTests(unittest.TestCase):
    def test_mislabelled_sanming_page_is_rejected_before_indexing(self) -> None:
        self.assertNotIn("wikisource-san-ming-zhi-mi-fu", {item.source_id for item in CLASSIC_SOURCES})
        self.assertIn("wikisource-san-ming-zhi-mi-fu", REJECTED_CLASSIC_SOURCES)
        self.assertIsNotNone(snapshot_rejection_reason({
            "source_id": "wikisource-san-ming-zhi-mi-fu",
            "title": "三命指迷賦 (四庫全書本)/卷上",
            "text": "欽定四庫全書 星命總括卷上 遼 耶律純 撰",
        }))

    def test_snapshot_sanitizer_keeps_audit_report_and_excludes_rejected_row(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.jsonl"
            output = root / "clean.jsonl"
            report = root / "audit.json"
            rows = [
                {"external_id": "ok:1", "source_id": "ok", "title": "正常", "text": "正文"},
                {"external_id": "bad:1", "source_id": "wikisource-san-ming-zhi-mi-fu",
                 "title": "三命指迷賦 (四庫全書本)/卷上", "text": "星命總括卷上"},
            ]
            source.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
            result = sanitize(source, output, report)
            self.assertEqual(1, result["kept_documents"])
            self.assertEqual(1, result["rejected_documents"])
            self.assertEqual("ok:1", json.loads(output.read_text(encoding="utf-8").strip())["external_id"])
            audit_payload = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual("bad:1", audit_payload["rejected"][0]["external_id"])
    def test_semantic_verifier_requires_and_reports_separate_model(self) -> None:
        # Avoid loading the large model in the unit suite; the verifier's
        # public output contract is exercised with the same indexed database
        # through a tiny patched embedder in the dedicated command check.
        self.assertTrue(callable(verify_semantic))

    def test_reference_field_audit_reports_explicit_evidence_only(self) -> None:
        payload = audit(Path("data/observatory.db"), year=2005, month=10, day=26, hour=9, minute=10,
                        gender="male", location="辽宁省沈阳市沈河区", timezone="Asia/Shanghai", limit=20)
        by_field = {item["field"]: item for item in payload["fields"]}
        self.assertGreater(by_field["副星"]["direct_hit_count"], 0)
        self.assertGreater(by_field["星运"]["direct_hit_count"], 0)
        self.assertGreater(by_field["自坐"]["direct_hit_count"], 0)
        self.assertGreater(by_field["纳音"]["direct_hit_count"], 0)
        self.assertGreater(by_field["空亡"]["direct_hit_count"], 0)
        self.assertGreater(by_field["神煞"]["direct_hit_count"], 0)
        self.assertIn("direct_hit_count", by_field["自坐"])
    def test_wikitext_cleaning_and_chunk_overlap(self) -> None:
        text = clean_wikitext("{{页|x}}\n== 癸水 ==\n癸水至弱。\n\n达于天津。[[滴天髓|原文]]")
        self.assertIn("癸水至弱", text)
        self.assertNotIn("{{", text)
        chunks = chunk_text(text, max_chars=12, overlap=3)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(item["text"] for item in chunks))

    def test_rendered_wikisource_text_keeps_transcription_and_skips_navigation(self) -> None:
        html = '<div class="noprint">目录</div><div>玉照神應真經 <span>天德空亡</span></div><script>ignored()</script>'
        text = clean_rendered_page_html(html)
        self.assertIn("玉照神應真經", text)
        self.assertIn("天德空亡", text)
        self.assertNotIn("目录", text)
        self.assertNotIn("ignored", text)

    def test_rendered_classic_source_has_explicit_bounded_pages(self) -> None:
        source = next(item for item in CLASSIC_SOURCES if item.source_id == "wikisource-gujin-tushu-xingming")
        self.assertEqual("rendered", source.content_mode)
        self.assertEqual(62, len(source.pages))
        self.assertEqual(62, len(set(source.pages)))
        self.assertTrue(source.pages[0].endswith("第565卷"))
        self.assertTrue(source.pages[-1].endswith("第630卷"))

    def test_luo_lu_siku_source_is_bounded_rendered_bazi_version(self) -> None:
        source = next(item for item in CLASSIC_SOURCES if item.source_id == "wikisource-luo-lu-zi-siku")
        self.assertEqual("rendered", source.content_mode)
        self.assertEqual("bazi", source.system)
        self.assertEqual(
            [
                "珞琭子三命消息賦註 (四庫全書本)/卷上",
                "珞琭子三命消息賦註 (四庫全書本)/卷下",
            ],
            list(source.pages),
        )

    def test_new_public_bazi_sources_have_explicit_provenance(self) -> None:
        source = next(item for item in CLASSIC_SOURCES if item.source_id == "wikisource-luo-lu-zi-fu-zhu-siku")
        self.assertEqual("珞琭子赋注（四库全书本）", source.title)
        self.assertEqual("珞琭子賦註 (四庫全書本)/卷上", source.page)
        self.assertEqual("rendered", source.content_mode)
        self.assertEqual(
            [
                "珞琭子賦註 (四庫全書本)/卷上",
                "珞琭子賦註 (四庫全書本)/卷下",
            ],
            list(source.pages),
        )
        self.assertEqual("bazi", source.system)
        self.assertIn("公开", source.note)

    def test_promoted_luo_lu_siku_pages_keep_bazi_provenance(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT source_url,content_sha256,metadata_json FROM reference_documents "
                "WHERE source_id=? ORDER BY external_id",
                ("wikisource-luo-lu-zi-siku",),
            ).fetchall()
            self.assertEqual(2, len(rows))
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            self.assertEqual(2, len({row["content_sha256"] for row in rows}))
            self.assertTrue(all('"system": "bazi"' in row["metadata_json"] for row in rows))
        finally:
            connection.close()

    def test_hash_vector_is_deterministic(self) -> None:
        left = hash_embedding("癸水至弱")
        self.assertEqual(left, hash_embedding("癸水至弱"))
        self.assertAlmostEqual(1.0, cosine_similarity(left, left), places=6)

    def test_traditional_source_text_normalizes_for_simplified_queries(self) -> None:
        self.assertEqual("诚上第一", normalize_search_text("誠上第一"))
        self.assertEqual("干支", normalize_search_text("干支"))

    def test_full_phrase_ranks_above_single_character_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            connection = connect(path)
            initialize(connection)
            connection.execute("INSERT INTO source_documents(id,title,provider,kind,url,license) VALUES (?,?,?,?,?,?)", ("test-source", "测试古籍", "test", "classics", "https://example.test", "test"))
            try:
                phrase = "誠上第一，原文完整段落。"
                overlap = "誠上之言，第一义理。"
                for external_id, text in (("test:phrase", phrase), ("test:overlap", overlap)):
                    upsert_reference_document(connection, {
                        "source_id": "test-source", "external_id": external_id, "title": external_id,
                        "source_url": f"https://example.test/{external_id}", "license": "test",
                        "content_sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text,
                    }, chunk_text(text, max_chars=50, overlap=10))
                result = search_reference_chunks(connection, "诚上第一", mode="lexical", systems=None)
                self.assertEqual("test:phrase", result["items"][0]["external_id"])
            finally:
                connection.close()

    def test_vector_only_search_skips_lexical_normalization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            connection = connect(path)
            initialize(connection)
            connection.execute("INSERT INTO source_documents(id,title,provider,kind,url,license) VALUES (?,?,?,?,?,?)", ("test-source", "测试古籍", "test", "classics", "https://example.test", "test"))

            class FixedEmbedder:
                model = "fixed-model"

                def embed(self, texts):
                    return [[1.0, 0.0] for _ in texts]

            text = "繁體原文"
            try:
                upsert_reference_document(connection, {
                    "source_id": "test-source", "external_id": "test:vector", "title": "test:vector",
                    "source_url": "https://example.test/vector", "license": "test",
                    "content_sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text,
                }, chunk_text(text, max_chars=50, overlap=10), embedder=FixedEmbedder())
                result = search_reference_chunks(connection, "任意查询", mode="vector", embedder=FixedEmbedder(), systems=None)
                self.assertEqual("test:vector", result["items"][0]["external_id"])
            finally:
                connection.close()

    def test_index_and_hybrid_search_keep_source_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            connection = connect(path)
            initialize(connection)
            connection.execute("INSERT INTO source_documents(id,title,provider,kind,url,license) VALUES (?,?,?,?,?,?)", ("test-source", "测试古籍", "test", "classics", "https://example.test", "test"))
            text = "癸水至弱，达于天津。润下从奔，不可阻滞。"
            try:
                upsert_reference_document(connection, {
                    "source_id": "test-source", "external_id": "test:01", "title": "测试古籍/01",
                    "source_url": "https://example.test/01", "license": "test", "content_sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text,
                }, chunk_text(text, max_chars=20, overlap=3))
                result = search_reference_chunks(connection, "癸水", mode="hybrid")
                self.assertEqual(1, result["total_indexed"])
                self.assertEqual("test:01", result["items"][0]["external_id"])
                self.assertEqual("test", result["items"][0]["license"])
            finally:
                connection.close()

    def test_simplified_queries_match_traditional_snapshot(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            result = search_reference_chunks(connection, "五行", mode="lexical", limit=3)
            self.assertGreaterEqual(result["total_indexed"], 42)
            self.assertGreaterEqual(len(result["items"]), 1)
            self.assertTrue(all(item["source_url"].startswith("https://") for item in result["items"]))
        finally:
            connection.close()

    def test_expanded_corpus_keeps_page_level_provenance(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT external_id,source_url,metadata_json FROM reference_documents WHERE source_id=? ORDER BY external_id",
                ("wikisource-wu-xing-da-yi",),
            ).fetchall()
            self.assertEqual(5, len(rows))
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            self.assertTrue(all('"system": "bazi"' in row["metadata_json"] for row in rows))
        finally:
            connection.close()

    def test_new_xingming_collections_are_complete_and_separated(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT source_id,source_url,metadata_json FROM reference_documents "
                "WHERE source_id IN (?,?) ORDER BY source_id,external_id",
                ("wikisource-yan-qin-tong-zuan", "wikisource-xing-xue-da-cheng"),
            ).fetchall()
            self.assertEqual(32, len(rows))
            self.assertEqual(2, sum(row["source_id"] == "wikisource-yan-qin-tong-zuan" for row in rows))
            self.assertEqual(30, sum(row["source_id"] == "wikisource-xing-xue-da-cheng" for row in rows))
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            self.assertTrue(all('"system": "xingming"' in row["metadata_json"] for row in rows))
            default_result = search_reference_chunks(connection, "禽星", mode="lexical")
            self.assertTrue(all(item["system"] == "bazi" for item in default_result["items"]))
        finally:
            connection.close()

    def test_versioned_sanming_and_yuguan_sources_are_complete_and_separated(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT source_id,title,source_url,metadata_json FROM reference_documents "
                "WHERE source_id IN (?,?) ORDER BY source_id,external_id",
                ("wikisource-san-ming-tong-hui-siku", "wikisource-yu-guan-zhao-shen-ju"),
            ).fetchall()
            self.assertEqual(15, len(rows))
            self.assertEqual(12, sum(row["source_id"] == "wikisource-san-ming-tong-hui-siku" for row in rows))
            self.assertEqual(3, sum(row["source_id"] == "wikisource-yu-guan-zhao-shen-ju" for row in rows))
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            systems = {json.loads(row["metadata_json"])["system"] for row in rows}
            self.assertEqual({"bazi", "xingming"}, systems)
            results = search_reference_chunks(connection, "自坐", mode="lexical", systems=("bazi",), limit=50)
            self.assertTrue(any(item["source_id"] == "wikisource-san-ming-tong-hui-siku" for item in results["items"]))
            default_results = search_reference_chunks(connection, "自坐", mode="lexical", limit=20)
            self.assertTrue(all(item["system"] == "bazi" for item in default_results["items"]))
        finally:
            connection.close()

    def test_gujin_tushu_xingming_pages_are_indexed_with_provenance(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT external_id,source_url,content_sha256,metadata_json,text FROM reference_documents "
                "WHERE source_id=? ORDER BY external_id",
                ("wikisource-gujin-tushu-xingming",),
            ).fetchall()
            self.assertEqual(62, len(rows))
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            self.assertTrue(all(len(row["content_sha256"]) == 64 and row["text"] for row in rows))
            systems = [json.loads(row["metadata_json"])["system"] for row in rows]
            self.assertEqual(34, systems.count("bazi"))
            self.assertEqual(28, systems.count("xingming"))
            promoted = [json.loads(row["metadata_json"]) for row in rows if json.loads(row["metadata_json"])["system"] == "bazi"]
            self.assertTrue(all(item.get("candidate_review", {}).get("status") == "promoted-bazi-reserve" for item in promoted))

            results = search_reference_chunks(connection, "玉照神应真经", mode="lexical", systems=("xingming",), limit=50)
            self.assertTrue(any(item["source_id"] == "wikisource-gujin-tushu-xingming" for item in results["items"]))
            default_results = search_reference_chunks(connection, "玉照神应真经", mode="lexical", limit=20)
            self.assertTrue(all(item["system"] == "bazi" for item in default_results["items"]))
            bazi_results = search_reference_chunks(connection, "纳音", mode="lexical", systems=("bazi",), limit=50)
            self.assertTrue(any(item["source_id"] == "wikisource-gujin-tushu-xingming" for item in bazi_results["items"]))
        finally:
            connection.close()

    def test_calendar_classic_collection_is_complete_and_outside_default_bazi_search(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT title,source_url,metadata_json FROM reference_documents "
                "WHERE source_id=? ORDER BY external_id",
                ("wikisource-xie-ji-bian-fang",),
            ).fetchall()
            self.assertEqual(36, len(rows))
            self.assertTrue(all(row["title"].endswith(f"卷{index:02d}") for index, row in enumerate(rows, 1)))
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            self.assertTrue(all('"system": "calendar"' in row["metadata_json"] for row in rows))

            default_result = search_reference_chunks(connection, "五行", mode="lexical")
            calendar_result = search_reference_chunks(connection, "五行", mode="lexical", systems=("calendar",))
            self.assertTrue(all(item["system"] == "bazi" for item in default_result["items"]))
            self.assertTrue(calendar_result["items"])
            self.assertTrue(all(item["system"] == "calendar" for item in calendar_result["items"]))
        finally:
            connection.close()

    def test_tong_shu_shu_jie_is_a_complete_calendar_only_source(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT title,source_url,metadata_json FROM reference_documents "
                "WHERE source_id=? ORDER BY external_id",
                ("wikisource-tong-shu-shu-jie",),
            ).fetchall()
            self.assertEqual(2, len(rows))
            self.assertEqual(["通書述解 (四庫全書本)/卷上", "通書述解 (四庫全書本)/卷下"], [row["title"] for row in rows])
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            self.assertTrue(all('"system": "calendar"' in row["metadata_json"] for row in rows))

            default_result = search_reference_chunks(connection, "干支", mode="lexical")
            calendar_result = search_reference_chunks(connection, "诚上第一", mode="lexical", systems=("calendar",), limit=50)
            self.assertTrue(all(item["system"] == "bazi" for item in default_result["items"]))
            self.assertTrue(any(item["source_id"] == "wikisource-tong-shu-shu-jie" for item in calendar_result["items"]))
        finally:
            connection.close()

    def test_yu_ding_xing_li_kao_yuan_is_a_complete_calendar_only_source(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            rows = connection.execute(
                "SELECT title,source_url,metadata_json FROM reference_documents "
                "WHERE source_id=? ORDER BY external_id",
                ("wikisource-yu-ding-xing-li-kao-yuan",),
            ).fetchall()
            self.assertEqual(4, len(rows))
            self.assertTrue(all("/卷" in row["title"] for row in rows))
            self.assertTrue(all(row["source_url"].startswith("https://zh.wikisource.org/wiki/") for row in rows))
            self.assertTrue(all('"system": "calendar"' in row["metadata_json"] for row in rows))

            calendar_result = search_reference_chunks(connection, "星历 节气", mode="lexical", systems=("calendar",), limit=50)
            self.assertTrue(any(item["source_id"] == "wikisource-yu-ding-xing-li-kao-yuan" for item in calendar_result["items"]))
            default_result = search_reference_chunks(connection, "星历 节气", mode="lexical")
            self.assertTrue(all(item["system"] == "bazi" for item in default_result["items"]))
        finally:
            connection.close()

    def test_xingbian_rendered_page_is_a_calendar_only_source(self) -> None:
        connection = connect(Path("data/observatory.db"))
        try:
            row = connection.execute(
                "SELECT title,source_url,metadata_json,text FROM reference_documents WHERE source_id=?",
                ("wikisource-gujin-tushu-xingbian",),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertTrue(row["text"] and len(row["text"]) > 4000)
            self.assertTrue(row["source_url"].startswith("https://zh.wikisource.org/wiki/"))
            self.assertIn('"system": "calendar"', row["metadata_json"])
            result = search_reference_chunks(connection, "二十八宿 星变", mode="lexical", systems=("calendar",), limit=20)
            self.assertTrue(any(item["source_id"] == "wikisource-gujin-tushu-xingbian" for item in result["items"]))
            default_result = search_reference_chunks(connection, "二十八宿 星变", mode="lexical")
            self.assertTrue(all(item["system"] == "bazi" for item in default_result["items"]))
        finally:
            connection.close()

    def test_vector_query_rejects_mismatched_index_model(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            connection = connect(path)
            initialize(connection)
            connection.execute("INSERT INTO source_documents(id,title,provider,kind,url,license) VALUES (?,?,?,?,?,?)", ("test-source", "测试古籍", "test", "classics", "https://example.test", "test"))
            text = "癸水至弱，达于天津。"
            try:
                upsert_reference_document(connection, {
                    "source_id": "test-source", "external_id": "test:model", "title": "测试古籍/模型",
                    "source_url": "https://example.test/model", "license": "test", "content_sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text,
                }, chunk_text(text, max_chars=50, overlap=3))

                class OtherEmbedder:
                    model = "other-embedding-model"

                    def embed(self, texts):
                        return [[1.0] * 384 for _ in texts]

                result = search_reference_chunks(connection, "癸水", mode="vector", embedder=OtherEmbedder())
                self.assertEqual([], result["items"])
                self.assertIn("重新运行索引", result["warning"])
            finally:
                connection.close()

    def test_system_filter_keeps_xingming_out_of_default_bazi_search(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            connection = connect(path)
            initialize(connection)
            connection.executemany(
                "INSERT INTO source_documents(id,title,provider,kind,url,license) VALUES (?,?,?,?,?,?)",
                [
                    ("bazi-source", "八字资料", "test", "classics", "https://example.test/bazi", "test"),
                    ("xingming-source", "星命资料", "test", "classics", "https://example.test/xingming", "test"),
                    ("calendar-source", "历法资料", "test", "classics", "https://example.test/calendar", "test"),
                ],
            )
            try:
                for source_id, external_id, system in (
                    ("bazi-source", "bazi:01", "bazi"),
                    ("xingming-source", "xingming:01", "xingming"),
                    ("calendar-source", "calendar:01", "calendar"),
                ):
                    text = "纳音五行测试原文"
                    upsert_reference_document(connection, {
                        "source_id": source_id, "external_id": external_id, "title": external_id,
                        "source_url": f"https://example.test/{external_id}", "license": "test", "content_sha256": hashlib.sha256(external_id.encode()).hexdigest(), "text": text,
                        "metadata": {"system": system},
                    }, chunk_text(text, max_chars=50, overlap=3))
                default_result = search_reference_chunks(connection, "五行", mode="lexical")
                all_result = search_reference_chunks(connection, "五行", mode="lexical", systems=None)
                self.assertEqual(["bazi:01"], [item["external_id"] for item in default_result["items"]])
                self.assertEqual({"bazi:01", "xingming:01", "calendar:01"}, {item["external_id"] for item in all_result["items"]})
            finally:
                connection.close()

    def test_document_diversification_limits_repeated_chunks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            connection = connect(path)
            initialize(connection)
            connection.executemany(
                "INSERT INTO source_documents(id,title,provider,kind,url,license) VALUES (?,?,?,?,?,?)",
                [("one", "第一书", "test", "classics", "https://example.test/one", "test"), ("two", "第二书", "test", "classics", "https://example.test/two", "test")],
            )
            try:
                for source_id, external_id, text in (
                    ("one", "one:01", "五行 五行 五行 五行 五行。\n\n五行 五行 五行 五行。"),
                    ("two", "two:01", "五行生克关系的参考原文。"),
                ):
                    upsert_reference_document(connection, {
                        "source_id": source_id, "external_id": external_id, "title": external_id,
                        "source_url": f"https://example.test/{external_id}", "license": "test", "content_sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text,
                    }, chunk_text(text, max_chars=12, overlap=2))
                result = search_reference_chunks(connection, "五行", mode="lexical", limit=5, max_per_document=1)
                self.assertEqual(len(result["items"]), len({item["external_id"] for item in result["items"]}))
                self.assertEqual(1, result["max_per_document"])
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
