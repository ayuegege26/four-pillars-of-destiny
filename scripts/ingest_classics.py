"""Build a bounded, auditable classical-text corpus from Wikisource.

Only sources in CLASSIC_SOURCES are fetched.  Each record retains the exact
page URL, revision timestamp, licence statement and content hash.  This keeps
the retrieval corpus separate from both commercial/reference websites and the
AI analysis request path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.retrieval import clean_wikitext


OUTPUT = ROOT / "data" / "raw" / "classics" / "wikisource-classics.jsonl"
API_URL = "https://zh.wikisource.org/w/api.php"
WIKISOURCE_LICENSE = "原典属公版；Wikisource 转录按页面所示 CC BY-SA 4.0，发布时保留署名、链接和许可"
USER_AGENT = "GuanxiangResearch/0.2 (rights-aware-classics-index)"


@dataclass(frozen=True)
class ClassicSource:
    source_id: str
    title: str
    page: str
    page_prefix: str | None = None
    max_pages: int = 200
    note: str = ""
    system: str = "bazi"
    pages: tuple[str, ...] = ()
    content_mode: str = "wikitext"


class RenderedPageTextParser(HTMLParser):
    """Extract readable text from a Wikisource-rendered proofread page.

    Some pages hold only a `<pages>` transclusion in wikitext.  The rendered
    MediaWiki response is the page's public transcription, while the original
    wikitext and revision timestamp remain retained for audit.
    """

    _SKIP_CLASS_MARKERS = ("noprint", "mw-editsection", "catlinks", "printfooter")

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_stack: list[bool] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = " ".join(value or "" for key, value in attrs if key == "class").lower()
        skip = (self._skip_stack[-1] if self._skip_stack else False) or tag.lower() in {"script", "style", "noscript"}
        skip = skip or any(marker in classes for marker in self._SKIP_CLASS_MARKERS)
        self._skip_stack.append(skip)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._skip_stack:
            self._skip_stack.pop()

    def handle_data(self, data: str) -> None:
        if data.strip() and not (self._skip_stack[-1] if self._skip_stack else False):
            self.parts.append(data.strip())


def clean_rendered_page_html(value: str) -> str:
    """Get text from the public rendered transcription without changing evidence metadata."""
    parser = RenderedPageTextParser()
    parser.feed(value)
    parser.close()
    text = "\n".join(parser.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# This is deliberately an allowlist, not a site-wide crawl.  The first item
# is page-split; the remaining items are complete public pages as verified via
# the MediaWiki API on 2026-08-12.
CLASSIC_SOURCES: tuple[ClassicSource, ...] = (
    ClassicSource("wikisource-di-tian-sui", "滴天髓", "滴天髓", "滴天髓/", 100, "明代命理文本，分 42 个页面。"),
    ClassicSource("wikisource-qiong-tong-bao-jian", "穷通宝鉴", "穷通宝鉴", note="公开单页正文。"),
    ClassicSource("wikisource-shen-feng-tong-kao", "神峰通考", "神峰通考", note="公开单页正文。"),
    ClassicSource("wikisource-ming-li-zheng-zong", "命理正宗", "命理正宗", note="公开单页正文。"),
    ClassicSource("wikisource-san-ming-tong-hui", "三命通会", "三命通會", "三命通會/", 20, "Wikisource 公开分卷，共 9 卷页面。"),
    ClassicSource(
        "wikisource-san-ming-tong-hui-siku", "三命通会（四库全书本）", "三命通會 (四庫全書本)/卷01",
        note="四库全书本公开十二卷；与既有通行本分别保留，供版本对照，纳入八字主检索。",
        system="bazi",
        pages=tuple(f"三命通會 (四庫全書本)/卷{number:02d}" for number in range(1, 13)),
    ),
    ClassicSource("wikisource-yuan-hai-zi-ping", "渊海子平", "淵海子平", note="Wikisource 公开页面；保留原页面标题与修订记录。"),
    ClassicSource("wikisource-wu-xing-jing-ji", "五行精纪", "五行精紀", note="Wikisource 公开页面；保留原页面标题与修订记录。"),
    ClassicSource("wikisource-luo-lu-zi", "珞琭子三命消息赋注", "珞琭子三命消息賦注", note="Wikisource 公开页面；保留原页面标题与修订记录。"),
    ClassicSource(
        "wikisource-luo-lu-zi-fu-zhu-siku", "珞琭子赋注（四库全书本）", "珞琭子賦註 (四庫全書本)/卷上",
        note="四库全书本公开上下卷原文；与三命消息赋注的通行本、四库本分开保存，供版本对照。",
        system="bazi",
        pages=(
            "珞琭子賦註 (四庫全書本)/卷上",
            "珞琭子賦註 (四庫全書本)/卷下",
        ),
        content_mode="rendered",
    ),
    ClassicSource(
        "wikisource-luo-lu-zi-siku", "珞琭子三命消息赋注（四库全书本）", "珞琭子三命消息賦註 (四庫全書本)/卷上",
        note="四库全书本公开上下两卷；与既有单页通行本分开保留，以公共渲染正文建立版本对照。",
        pages=(
            "珞琭子三命消息賦註 (四庫全書本)/卷上",
            "珞琭子三命消息賦註 (四庫全書本)/卷下",
        ),
        content_mode="rendered",
    ),
    ClassicSource("wikisource-wu-xing-da-yi", "五行大义", "五行大義/", "五行大義/", 10, "隋代五行基础文本，公开分五卷；用于补充五行概念的原文参考。"),
    ClassicSource("wikisource-yu-zhao-ding-zhen", "玉照定真经", "玉照定真經 (四庫全書本)", note="命书相书之属；作为扩展星命资料，默认不混入八字主检索。", system="xingming"),
    ClassicSource("wikisource-xing-ming-zong-kuo", "星命总括", "星命總括 (四庫全書本)", note="星命术数文本；作为扩展星命资料，默认不混入八字主检索。", system="xingming"),
    ClassicSource("wikisource-yan-qin-tong-zuan", "演禽通纂", "演禽通纂 (四庫全書本)/", "演禽通纂 (四庫全書本)/", 2, "公开上下卷星命禽星文本；作为扩展星命资料，默认不混入八字主检索。", system="xingming"),
    ClassicSource("wikisource-xing-xue-da-cheng", "星学大成", "星學大成 (四庫全書本)/", "星學大成 (四庫全書本)/", 60, "公开分卷星学文本；白名单上限 60 卷，默认不混入八字主检索。", system="xingming"),
    ClassicSource("wikisource-li-xu-zhong-ming-shu", "李虚中命书", "李虛中命書 (四庫全書本)", "李虛中命書 (四庫全書本)/", 10, "四库全书本公开分卷。"),
    ClassicSource("wikisource-xing-ming-su-yuan", "星命溯源", "星命溯源 (四庫全書本)", "星命溯源 (四庫全書本)/", 10, "四库全书本公开分卷。"),
    ClassicSource(
        "wikisource-yu-guan-zhao-shen-ju", "玉管照神局", "玉管照神局 (四庫全書本)/卷上",
        note="四库全书本公开上、中、下三卷；星命术数资料，默认不混入八字主检索。",
        system="xingming",
        pages=(
            "玉管照神局 (四庫全書本)/卷上",
            "玉管照神局 (四庫全書本)/卷中",
            "玉管照神局 (四庫全書本)/卷下",
        ),
    ),
    ClassicSource("wikisource-xie-ji-bian-fang", "协纪辨方书", "欽定協紀辨方書 (四庫全書本)/", "欽定協紀辨方書 (四庫全書本)/", 36, "清代历法术数文本，公开分三十六卷；用于干支、历法与神煞资料参考，默认不混入八字主检索。", system="calendar"),
    ClassicSource(
        "wikisource-tong-shu-shu-jie", "通书述解", "通書述解 (四庫全書本)/卷上",
        note="四库全书本公开上下卷；作为历法术数材料，默认不混入八字主检索。",
        system="calendar",
        pages=("通書述解 (四庫全書本)/卷上", "通書述解 (四庫全書本)/卷下"),
    ),
    ClassicSource(
        "wikisource-yu-ding-xing-li-kao-yuan", "御定星历考原", "御定星厯考原 (四庫全書本)/卷1",
        note="清代星历与历法参考，公开核验卷1、卷3、卷4、卷5；卷2未见可靠正文页面，不以目录页补齐。默认不混入八字主检索。",
        system="calendar",
        pages=(
            "御定星厯考原 (四庫全書本)/卷1",
            "御定星厯考原 (四庫全書本)/卷3",
            "御定星厯考原 (四庫全書本)/卷4",
            "御定星厯考原 (四庫全書本)/卷5",
        ),
    ),
    ClassicSource(
        "wikisource-gujin-tushu-xingbian", "钦定古今图书集成·历象汇编·庶征典·星变部",
        "欽定古今圖書集成/曆象彙編/庶徵典/星變部",
        note="历法与天象参考，公开渲染正文包含二十八宿、星变、日月五星与占验汇考；默认不混入八字主检索。",
        system="calendar",
        pages=("欽定古今圖書集成/曆象彙編/庶徵典/星變部",),
        content_mode="rendered",
    ),
    ClassicSource(
        "wikisource-gujin-tushu-xingming", "钦定古今图书集成·博物汇编·艺术典·星命部",
        "欽定古今圖書集成/博物彙編/藝術典/第565卷",
        note="目录明确列出的星命部第565至630卷（缺579、614、617、629），页面以 Wikisource <pages> 转录；采集时保留原页源码并使用公开渲染正文。默认不混入八字主检索。",
        system="xingming",
        pages=tuple(
            f"欽定古今圖書集成/博物彙編/藝術典/第{number}卷"
            for number in (*range(565, 579), *range(580, 614), 615, 616, *range(618, 629), 630)
        ),
        content_mode="rendered",
    ),
)

# A page title is not sufficient provenance for a scan-based classical work.
# Keep known mislabelled/unsafe pages out of every future snapshot until a
# human has reconciled the scan and the Wikisource transcription.  The old
# snapshot is retained as a backup, but it must not be indexed as formal data.
REJECTED_CLASSIC_SOURCES: dict[str, str] = {
    "wikisource-san-ming-zhi-mi-fu": (
        "页面标题标为《三命指迷赋》，但正文首题为《星命总括卷上》，"
        "与白名单书名不一致；暂不纳入八字资料域。"
    ),
    "wikisource-bao-ming-ji-siku": (
        "候选页面属于《保命集》医家类文本，不是八字主资料；即使原典公开，也不得按八字资料索引。"
    ),
}


def snapshot_rejection_reason(row: dict) -> str | None:
    """Return a deterministic provenance rejection reason, if any."""
    source_id = str(row.get("source_id", ""))
    if source_id in REJECTED_CLASSIC_SOURCES:
        return REJECTED_CLASSIC_SOURCES[source_id]
    # The collection landing page for 珞琭子賦註 only contains a catalogue/
    # collation note.  Formal indexing is restricted to the two audited卷正文
    # pages, which are represented by external IDs ending in 卷上/卷下.
    if source_id == "wikisource-luo-lu-zi-fu-zhu-siku":
        title = str(row.get("title", ""))
        if "卷上" not in title and "卷下" not in title:
            return "《珞琭子赋注》候选行是总说明/书目页，不是已核验的卷正文页面。"
    title = str(row.get("title", ""))
    text = str(row.get("text", ""))
    # This catches the specific Wikisource scan mismatch even if a future
    # snapshot changes the source_id or page title spelling.
    if "三命指迷" in title and "星命總括卷上" in text[:500]:
        return REJECTED_CLASSIC_SOURCES["wikisource-san-ming-zhi-mi-fu"]
    return None


def request_json(params: dict[str, str], *, attempts: int = 5) -> dict:
    request = Request(
        f"{API_URL}?{urlencode(params)}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=25) as response:  # noqa: S310 - fixed public API
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError) as exc:
            retryable = not isinstance(exc, HTTPError) or exc.code == 429 or exc.code >= 500
            if not retryable or attempt == attempts - 1:
                raise
            delay = min(60.0, 2.0 ** attempt * 3.0)
            print(f"Wikisource request retry {attempt + 1}/{attempts - 1}: {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("unreachable")


def page_titles(source: ClassicSource) -> list[str]:
    if source.pages:
        return list(source.pages)
    if not source.page_prefix:
        return [source.page]
    titles: list[str] = []
    continuation: dict[str, str] = {}
    while True:
        payload = request_json({
            "action": "query", "list": "allpages", "apprefix": source.page_prefix,
            "aplimit": str(min(50, source.max_pages - len(titles))), "format": "json", "formatversion": "2",
            **continuation,
        })
        titles.extend(
            row["title"] for row in payload.get("query", {}).get("allpages", [])
            if not re.search(r"/全[覽览]\d*$", row["title"])
        )
        if len(titles) > source.max_pages or not payload.get("continue"):
            break
        continuation = {key: str(value) for key, value in payload["continue"].items()}
    if len(titles) > source.max_pages:
        raise SystemExit(f"{source.title} 超过白名单页面上限 {source.max_pages}，请人工审阅后再提高上限")
    return titles


def fetch_pages(source: ClassicSource, titles: list[str]) -> list[dict]:
    if not titles:
        return []
    fetched_at = datetime.now(timezone.utc).isoformat()
    rows = []
    # MediaWiki and upstream proxies may reject a large title list. Keep each
    # request small so a single retry does not repeat the entire corpus.
    for offset in range(0, len(titles), 12):
        batch = titles[offset:offset + 12]
        print(
            f"Fetching {source.source_id} pages {offset + 1}-{offset + len(batch)} of {len(titles)}",
            flush=True,
        )
        payload = request_json({
            "action": "query", "prop": "revisions", "rvprop": "content|timestamp",
            "rvslots": "main", "titles": "|".join(batch), "format": "json", "formatversion": "2",
        })
        for page in payload.get("query", {}).get("pages", []):
            revisions = page.get("revisions") or []
            if not revisions:
                continue
            revision = revisions[0]
            wikitext = revision.get("slots", {}).get("main", {}).get("content", "")
            if source.content_mode == "rendered":
                rendered = request_json({
                    "action": "parse", "page": page["title"], "prop": "text",
                    "disablelimitreport": "1", "disableeditsection": "1", "format": "json", "formatversion": "2",
                })
                text = clean_rendered_page_html(str(rendered.get("parse", {}).get("text", "")))
            else:
                text = clean_wikitext(wikitext)
            if not text:
                continue
            title = page["title"]
            rows.append({
                "external_id": f"{source.source_id}:{title}",
                "source_id": source.source_id,
                "work_title": source.title,
                "title": title,
                "source_url": f"https://zh.wikisource.org/wiki/{quote(title.replace(' ', '_'))}",
                "license": WIKISOURCE_LICENSE,
                "fetched_at": fetched_at,
                "revision_timestamp": revision.get("timestamp", ""),
                "wikitext": wikitext,
                "text": text,
                "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "source_note": source.note,
                "system": source.system,
            })
        time.sleep(0.8)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="下载白名单内的公开古籍快照")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--base-snapshot", type=Path, help="将经过审计的新增页面追加到此 JSONL 快照，生成新的候选快照")
    parser.add_argument("--source", action="append", choices=[item.source_id for item in CLASSIC_SOURCES], help="仅下载指定来源，可重复")
    parser.add_argument("--sleep", type=float, default=0.5, help="各来源请求之间的秒数")
    args = parser.parse_args()
    selected = [item for item in CLASSIC_SOURCES if not args.source or item.source_id in args.source]
    rows: list[dict] = []
    existing_ids: set[str] = set()
    if args.base_snapshot:
        if not args.base_snapshot.exists():
            raise SystemExit(f"找不到基础快照：{args.base_snapshot}")
        # Existing exports may include a UTF-8 BOM (for example, files edited
        # by Windows tools); accept it without changing the emitted snapshot.
        rows = [json.loads(line) for line in args.base_snapshot.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        existing_ids = {str(row.get("external_id", "")) for row in rows}
        if len(existing_ids) != len(rows):
            raise SystemExit("基础快照含有重复 external_id，停止生成候选快照")
    summary: dict[str, int] = {}
    for index, source in enumerate(selected):
        if index:
            time.sleep(max(0.0, args.sleep))
        titles = page_titles(source)
        if not titles:
            raise SystemExit(f"Wikisource 未返回 {source.title} 页面，停止写入")
        source_rows = fetch_pages(source, titles)
        if len(source_rows) != len(titles):
            raise SystemExit(f"{source.title} 页面数量不完整：发现 {len(titles)}，取得 {len(source_rows)}")
        overlapping_ids = existing_ids.intersection(row["external_id"] for row in source_rows)
        if overlapping_ids:
            raise SystemExit(f"新增页面已存在于基础快照：{', '.join(sorted(overlapping_ids))}")
        rows.extend(source_rows)
        existing_ids.update(row["external_id"] for row in source_rows)
        summary[source.source_id] = len(source_rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({"output": str(args.output), "documents": len(rows), "sources": summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
