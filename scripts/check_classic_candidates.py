"""Inspect a small set of prospective Wikisource sources before allowlisting.

This is intentionally a review aid, not a crawler.  It requests only the
explicit pages below and reports whether each page has usable source text.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_URL = "https://zh.wikisource.org/w/api.php"
USER_AGENT = "GuanxiangResearch/0.2 (rights-aware-classics-index)"
CANDIDATES = (
    "三命指迷賦 (四庫全書本)/卷上",
    "三命指迷賦 (四庫全書本)/卷下",
    "五行大義/1",
    "五行大義/2",
    "五行大義/3",
    "五行大義/4",
    "五行大義/5",
    "演禽通纂 (四庫全書本)/卷上",
    "演禽通纂 (四庫全書本)/卷下",
    "三命通會 (四庫全書本)/卷01",
    "三命通會 (四庫全書本)/卷12",
    "玉管照神局 (四庫全書本)/卷上",
    "玉管照神局 (四庫全書本)/卷中",
    "玉管照神局 (四庫全書本)/卷下",
    "星學大成 (四庫全書本)/卷01",
    "星學大成 (四庫全書本)/卷22",
    "通書述解 (四庫全書本)/卷上",
    "通書述解 (四庫全書本)/卷下",
    "欽定古今圖書集成/博物彙編/藝術典/第565卷",
    "欽定古今圖書集成/博物彙編/藝術典/第590卷",
    "欽定古今圖書集成/博物彙編/藝術典/第630卷",
)

REJECTED_CANDIDATES = {
    "三命指迷賦 (四庫全書本)/卷上":
        "Wikisource 正文首题为《星命总括卷上》，书名与正文不一致；不得加入正式快照。",
}


def inspect(title: str) -> dict[str, object]:
    params = {
        "action": "query", "prop": "revisions", "rvprop": "content|timestamp",
        "rvslots": "main", "titles": title, "format": "json", "formatversion": "2",
    }
    request = Request(f"{API_URL}?{urlencode(params)}", headers={"User-Agent": USER_AGENT})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=45) as response:  # noqa: S310 - fixed public API
                payload = json.loads(response.read().decode("utf-8"))
            break
        except HTTPError as error:
            if error.code != 429 or attempt == 3:
                return {"title": title, "exists": False, "wikitext_characters": 0, "revision_timestamp": "", "error": f"HTTP {error.code}"}
            time.sleep(8 * (attempt + 1))
    else:  # defensive; loop always returns or breaks
        return {"title": title, "exists": False, "wikitext_characters": 0, "revision_timestamp": "", "error": "unavailable"}
    page = payload["query"]["pages"][0]
    revision = (page.get("revisions") or [{}])[0]
    content = revision.get("slots", {}).get("main", {}).get("content", "")
    return {
        "title": title,
        "exists": "missing" not in page,
        "wikitext_characters": len(content),
        "revision_timestamp": revision.get("timestamp", ""),
        "review_status": "rejected" if title in REJECTED_CANDIDATES else "pending",
        "review_note": REJECTED_CANDIDATES.get(title, ""),
    }


def main() -> int:
    results = []
    for index, title in enumerate(CANDIDATES):
        if index:
            time.sleep(4)
        results.append(inspect(title))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
