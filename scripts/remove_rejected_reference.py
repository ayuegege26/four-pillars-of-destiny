"""Remove only rejected reference rows from a copied SQLite database."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

REJECTED_SOURCE_ID = "wikisource-san-ming-zhi-mi-fu"


def remove(database: Path) -> dict[str, int]:
    connection = sqlite3.connect(database)
    try:
        document_ids = [row[0] for row in connection.execute(
            "SELECT id FROM reference_documents WHERE source_id=?", (REJECTED_SOURCE_ID,)
        ).fetchall()]
        chunks = 0
        for document_id in document_ids:
            cursor = connection.execute("DELETE FROM reference_chunks WHERE document_id=?", (document_id,))
            chunks += cursor.rowcount
        documents = connection.execute(
            "DELETE FROM reference_documents WHERE source_id=?", (REJECTED_SOURCE_ID,)
        ).rowcount
        # No terms/rules currently reference this rejected source.  Removing
        # its catalog row keeps the source register truthful as well.
        sources = connection.execute(
            "DELETE FROM source_documents WHERE id=? AND NOT EXISTS (SELECT 1 FROM terms WHERE source_id=?) "
            "AND NOT EXISTS (SELECT 1 FROM knowledge_rules WHERE source_id=?)",
            (REJECTED_SOURCE_ID, REJECTED_SOURCE_ID, REJECTED_SOURCE_ID),
        ).rowcount
        connection.commit()
        return {"documents": documents, "chunks": chunks, "sources": sources}
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="移除已拒收的古籍来源及其片段")
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()
    print(remove(args.database))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
