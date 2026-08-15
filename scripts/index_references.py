"""Index downloaded classical-text snapshots into SQLite."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.db import DEFAULT_DB_PATH, connect, initialize
from api.retrieval import LocalSentenceTransformerEmbedder, RemoteEmbedder, chunk_text, upsert_reference_document
from scripts.ingest_classics import snapshot_rejection_reason


DEFAULT_INPUT = ROOT / "data" / "raw" / "classics" / "wikisource-classics.jsonl"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="由 ingest_classics.py 生成的聚合 JSONL 快照")
    parser.add_argument("--database", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--embedder", choices=("hash", "remote", "local"), default="hash")
    parser.add_argument("--chunk-size", type=int, default=700)
    parser.add_argument("--start", type=int, default=0, help="Start at this zero-based snapshot row; supports resumable indexing.")
    parser.add_argument("--limit", type=int, help="Maximum snapshot rows to index in this invocation.")
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f"找不到输入快照：{args.input}；请先运行 scripts/ingest_classics.py")
    embedder = (
        RemoteEmbedder.from_environment() if args.embedder == "remote"
        else LocalSentenceTransformerEmbedder.from_environment() if args.embedder == "local"
        else None
    )
    if args.embedder == "remote" and embedder is None:
        raise SystemExit("--embedder remote 需要 VECTOR_EMBEDDING_BASE_URL、VECTOR_EMBEDDING_MODEL、VECTOR_EMBEDDING_API_KEY")
    if args.embedder == "local" and embedder is None:
        raise SystemExit("--embedder local 需要 LOCAL_VECTOR_EMBEDDING_MODEL；并安装 api/requirements-embeddings.txt")
    connection = connect(args.database)
    initialize(connection)
    documents = 0
    chunks = 0
    try:
        # Register every snapshot source before inserting chunks.  The
        # reference tables intentionally enforce this foreign key so a typo
        # cannot create an untraceable corpus row.
        # Accept a BOM-bearing snapshot produced by common Windows editors.
        # The ingestion script emits plain UTF-8, but index rebuilds must also
        # be reproducible from an audited snapshot that was preserved with BOM.
        all_rows = [json.loads(line) for line in args.input.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        if args.start < 0:
            raise SystemExit("--start must be zero or greater")
        rows = all_rows[args.start:args.start + args.limit] if args.limit is not None else all_rows[args.start:]
        if not rows:
            raise SystemExit("No snapshot rows selected; check --start and --limit")
        rejected = [
            {"external_id": row.get("external_id", ""), "reason": snapshot_rejection_reason(row)}
            for row in rows
            if snapshot_rejection_reason(row)
        ]
        if rejected:
            print(json.dumps({"rejected_rows": rejected}, ensure_ascii=False), file=sys.stderr)
            rows = [row for row in rows if not snapshot_rejection_reason(row)]
        if not rows:
            raise SystemExit("所选快照行全部因来源边界问题被拒收；未写入索引")
        source_ids = {row["source_id"] for row in rows}
        for source_id in source_ids:
            sample = next(row for row in rows if row["source_id"] == source_id)
            connection.execute(
                """INSERT INTO source_documents
                   (id,title,provider,kind,url,license,accessed_at,notes)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET title=excluded.title,
                     provider=excluded.provider,kind=excluded.kind,url=excluded.url,
                     license=excluded.license,accessed_at=excluded.accessed_at,
                     notes=excluded.notes""",
                (
                    source_id, sample.get("work_title", sample["title"]), "Wikisource",
                    "classics", "https://zh.wikisource.org/", sample["license"],
                    sample.get("fetched_at") or datetime.now(timezone.utc).isoformat(),
                    "白名单古籍快照；页面级来源、修订时间和正文哈希保存在 reference_documents。",
                ),
            )
        connection.commit()
        for row in rows:
            parts = chunk_text(row["text"], max_chars=args.chunk_size)
            metadata = {"revision_timestamp": row.get("revision_timestamp", ""), "system": row.get("system", "bazi")}
            # A promoted reserve page keeps its selection basis in the
            # snapshot. Preserve that audit metadata in SQLite as well so a
            # later operator can distinguish an original Bazi source from a
            # verified Bazi version embedded in a mixed compilation.
            if isinstance(row.get("candidate_review"), dict):
                metadata["candidate_review"] = row["candidate_review"]
            upsert_reference_document(
                connection,
                {
                    "source_id": row["source_id"], "external_id": row["external_id"], "title": row["title"],
                    "source_url": row["source_url"], "license": row["license"],
                    "content_sha256": row["content_sha256"], "fetched_at": row.get("fetched_at"),
                    "text": row["text"], "metadata": metadata,
                },
                parts,
                embedder=embedder,
            )
            documents += 1
            chunks += len(parts)
            # Keep a completed batch durable if a later batch is interrupted.
            connection.commit()
        connection.commit()
    finally:
        connection.close()
    print(json.dumps({"database": str(args.database), "documents": documents, "chunks": chunks, "embedding_model": embedder.model if embedder else "hash-fallback-384", "start": args.start, "selected_rows": len(rows), "total_snapshot_rows": len(all_rows), "rejected_rows": len(rejected)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
