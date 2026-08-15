import unittest

from scripts.build_bazi_reserve_snapshot import build, score_row


class BaziReserveSnapshotTests(unittest.TestCase):
    def test_four_pillars_page_beats_star_chart_page(self) -> None:
        bazi = {"system": "xingming", "source_id": "wikisource-gujin-tushu-xingming", "external_id": "b", "title": "钦定古今图书集成/第602卷", "text": "三命通会 日干为主，月支取格，十神格局，身强身弱，论用神。"}
        star = {"system": "xingming", "source_id": "wikisource-xing-xue-da-cheng", "external_id": "s", "title": "星盘", "text": "十二宫五星七政二十八宿太阴太阳。"}
        self.assertGreater(score_row(bazi)["score"], score_row(star)["score"])
        reserve, audit = build([bazi, star], threshold=8)
        self.assertEqual([r["external_id"] for r in reserve], ["b"])
        self.assertEqual(len(audit), 2)

    def test_shared_terms_do_not_promote_star_chart_chapter(self) -> None:
        shared_words = {
            "system": "xingming", "source_id": "wikisource-gujin-tushu-xingming", "external_id": "star:575",
            "title": "钦定古今图书集成/第575卷", "text": "天元纳音日干，十二宫五星太阴太阳。",
        }
        reserve, audit = build([shared_words], threshold=1)
        self.assertEqual(reserve, [])
        self.assertFalse(audit[0]["selected"])

    def test_explicit_sanming_specialist_chapter_is_kept_even_without_generic_terms(self) -> None:
        specialist = {
            "system": "xingming", "source_id": "wikisource-gujin-tushu-xingming", "external_id": "nayin:594",
            "title": "钦定古今图书集成/第594卷", "text": "三命通会 四卷 纳音。",
        }
        reserve, audit = build([specialist], threshold=99)
        self.assertEqual([row["external_id"] for row in reserve], ["nayin:594"])
        self.assertTrue(audit[0]["selected"])


if __name__ == "__main__":
    unittest.main()
