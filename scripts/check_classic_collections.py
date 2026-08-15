"""List bounded Wikisource collection pages before adding them to the allowlist."""

from __future__ import annotations

import json
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_URL = "https://zh.wikisource.org/w/api.php"
USER_AGENT = "GuanxiangResearch/0.2 (rights-aware-classics-index)"
COLLECTIONS = (
    ("演禽通纂 (四庫全書本)/", 10),
    ("星學大成 (四庫全書本)/", 60),
)


def pages(prefix: str, limit: int) -> dict[str, object]:
    request = Request(
        f"{API_URL}?{urlencode({'action': 'query', 'list': 'allpages', 'apprefix': prefix, 'aplimit': str(limit), 'format': 'json', 'formatversion': '2'})}",
        headers={"User-Agent": USER_AGENT},
    )
    for attempt in range(4):
        try:
            with urlopen(request, timeout=60) as response:  # noqa: S310 - fixed public API
                payload = json.loads(response.read().decode("utf-8"))
            return {
                "prefix": prefix,
                "titles": [row["title"] for row in payload.get("query", {}).get("allpages", [])],
                "has_more": bool(payload.get("continue")),
            }
        except HTTPError as error:
            if error.code != 429 or attempt == 3:
                return {"prefix": prefix, "titles": [], "has_more": False, "error": f"HTTP {error.code}"}
            time.sleep(10 * (attempt + 1))
    return {"prefix": prefix, "titles": [], "has_more": False, "error": "unavailable"}


def main() -> int:
    rows = []
    for index, (prefix, limit) in enumerate(COLLECTIONS):
        if index:
            time.sleep(8)
        rows.append(pages(prefix, limit))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
