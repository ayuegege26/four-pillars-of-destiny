"""Verify a real semantic reference query against an indexed SQLite corpus.

This check is deliberately independent from DeepSeek analysis. It loads the
configured local embedding model, queries only the reference chunks, and
prints source provenance plus the model identity used for the query.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.db import connect
from api.retrieval import LocalSentenceTransformerEmbedder, search_reference_chunks


def verify(
    database: Path,
    *,
    query: str,
    model: str,
    model_path: str | None,
    limit: int,
    system: str,
) -> dict[str, object]:
    if not query.strip():
        raise ValueError("query 不能为空")
    if not model.strip():
        raise ValueError("model 不能为空")
    embedder = LocalSentenceTransformerEmbedder(model.strip(), model_path=model_path)
    connection = connect(database)
    try:
        result = search_reference_chunks(
            connection,
            query.strip(),
            limit=limit,
            mode="vector",
            embedder=embedder,
            systems=None if system == "all" else (system,),
        )
    finally:
        connection.close()
    items = result.get("items", [])
    if not items:
        raise RuntimeError("语义检索没有返回结果；请确认数据库索引模型与查询模型一致")
    return {
        "ok": True,
        "database": str(database),
        "query": query.strip(),
        "embedding_model": result.get("embedding_model"),
        "searched_chunks": result.get("searched_chunks"),
        "separate_from_ai_analysis": True,
        "items": [
            {
                "title": item.get("title"),
                "source_url": item.get("source_url"),
                "license": item.get("license"),
                "score": item.get("score"),
                "snippet": item.get("snippet"),
            }
            for item in items
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="验收真实古籍语义向量检索")
    parser.add_argument("--database", type=Path, default=ROOT / "data" / "observatory.db")
    parser.add_argument("--query", default="自坐 十二长生")
    parser.add_argument("--model", default=os.getenv("LOCAL_VECTOR_EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5"))
    parser.add_argument("--model-path", default=os.getenv("LOCAL_VECTOR_EMBEDDING_MODEL_PATH", ""))
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--system", choices=("bazi", "xingming", "calendar", "all"), default="bazi")
    args = parser.parse_args()
    if args.limit < 1 or args.limit > 50:
        raise SystemExit("--limit 必须在 1 到 50 之间")
    print(json.dumps(verify(**vars(args)), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
