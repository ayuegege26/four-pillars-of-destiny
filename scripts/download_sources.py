"""Download the small, auditable source snapshots used by the first seed.

The script deliberately keeps upstream source code out of the application tree.
We store only the public data snapshots and the README/LICENSE files needed for
provenance review; the executable libraries remain normal package dependencies.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

DOWNLOADS = [
    {
        "id": "calendar-derived-1901-2100",
        "url": "https://raw.githubusercontent.com/hungtcs/traditional-chinese-calendar-database/master/database/all.json.zip",
        "path": "hko-derived/calendar-1901-2100.json.gz",
        "kind": "derived_calendar_dataset",
        "provider": "hungtcs/traditional-chinese-calendar-database",
        "license": "MIT repository; underlying HKO open data terms",
    },
    {
        "id": "calendar-derived-license",
        "url": "https://raw.githubusercontent.com/hungtcs/traditional-chinese-calendar-database/master/LICENSE",
        "path": "licenses/traditional-calendar-database-LICENSE",
        "kind": "license",
        "provider": "hungtcs/traditional-chinese-calendar-database",
        "license": "MIT",
    },
    {
        "id": "calendar-derived-readme",
        "url": "https://raw.githubusercontent.com/hungtcs/traditional-chinese-calendar-database/master/README.md",
        "path": "licenses/traditional-calendar-database-README.md",
        "kind": "dependency_metadata",
        "provider": "hungtcs/traditional-chinese-calendar-database",
        "license": "MIT repository; underlying HKO open data terms",
    },
    {
        "id": "hko-calendar-2024",
        "url": "https://data.weather.gov.hk/weatherAPI/hko_data/calendar/nongli_calendar_2024.csv",
        "path": "hko/nongli_calendar_2024.csv",
        "kind": "calendar_snapshot",
        "provider": "Hong Kong Observatory",
        "license": "Government of the Hong Kong SAR open data terms",
    },
    {
        "id": "hko-calendar-2025",
        "url": "https://data.weather.gov.hk/weatherAPI/hko_data/calendar/nongli_calendar_2025.csv",
        "path": "hko/nongli_calendar_2025.csv",
        "kind": "calendar_snapshot",
        "provider": "Hong Kong Observatory",
        "license": "Government of the Hong Kong SAR open data terms",
    },
    {
        "id": "hko-calendar-2026",
        "url": "https://data.weather.gov.hk/weatherAPI/hko_data/calendar/nongli_calendar_2026.csv",
        "path": "hko/nongli_calendar_2026.csv",
        "kind": "calendar_snapshot",
        "provider": "Hong Kong Observatory",
        "license": "Government of the Hong Kong SAR open data terms",
    },
    {
        "id": "lunar-python-readme",
        "url": "https://raw.githubusercontent.com/6tail/lunar-python/master/README.md",
        "path": "licenses/lunar-python-README.md",
        "kind": "dependency_metadata",
        "provider": "6tail/lunar-python",
        "license": "MIT",
    },
    {
        "id": "lunar-python-license",
        "url": "https://raw.githubusercontent.com/6tail/lunar-python/master/LICENSE",
        "path": "licenses/lunar-python-LICENSE",
        "kind": "license",
        "provider": "6tail/lunar-python",
        "license": "MIT",
    },
    {
        "id": "iztro-readme",
        "url": "https://raw.githubusercontent.com/SylarLong/iztro/master/README.md",
        "path": "licenses/iztro-README.md",
        "kind": "dependency_metadata",
        "provider": "SylarLong/iztro",
        "license": "MIT",
    },
    {
        "id": "iztro-license",
        "url": "https://raw.githubusercontent.com/SylarLong/iztro/master/LICENSE",
        "path": "licenses/iztro-LICENSE",
        "kind": "license",
        "provider": "SylarLong/iztro",
        "license": "MIT",
    },
    {
        "id": "ziwei-doushu-readme",
        "url": "https://raw.githubusercontent.com/Renhuai123/ziwei-doushu/main/README.md",
        "path": "licenses/ziwei-doushu-README.md",
        "kind": "dependency_metadata",
        "provider": "Renhuai123/ziwei-doushu",
        "license": "MIT",
    },
    {
        "id": "ziwei-doushu-license",
        "url": "https://raw.githubusercontent.com/Renhuai123/ziwei-doushu/main/LICENSE",
        "path": "licenses/ziwei-doushu-LICENSE",
        "kind": "license",
        "provider": "Renhuai123/ziwei-doushu",
        "license": "MIT",
    },
]


def download(item: dict) -> dict:
    destination = RAW / item["path"]
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = Request(item["url"], headers={"User-Agent": "GuanxiangResearch/0.1"})
    with urlopen(request, timeout=45) as response:  # noqa: S310 - fixed public URLs
        payload = response.read()
        content_type = response.headers.get("Content-Type", "")
    destination.write_bytes(payload)
    return {
        **item,
        "path": destination.relative_to(ROOT).as_posix(),
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "content_type": content_type,
    }


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    results = []
    for item in DOWNLOADS:
        try:
            result = download(item)
        except Exception as exc:  # keep the failing URL visible and stop safely
            print(f"下载失败: {item['url']} -> {exc}", file=sys.stderr)
            return 1
        results.append(result)
        print(f"已下载 {result['path']} ({result['bytes']} bytes)")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "由 scripts/download_sources.py 生成；重新下载后请人工复核许可证和内容变更。",
        "items": results,
    }
    (RAW / "source-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"已写入 {RAW / 'source-manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
