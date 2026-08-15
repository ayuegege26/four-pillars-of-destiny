"""Independent classical-text retrieval for the research workspace.

This module never decides a chart interpretation. It only cleans licensed source
snapshots, creates auditable chunks/embeddings, and returns ranked references.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Iterable, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


HASH_EMBEDDING_DIMENSIONS = 384
DEFAULT_CHUNK_SIZE = 700
DEFAULT_CHUNK_OVERLAP = 100


class Embedder(Protocol):
    model: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


@lru_cache(maxsize=1)
def _traditional_to_simplified_converter():
    """Load OpenCC once; evidence text itself is never transformed or stored."""
    try:
        from opencc import OpenCC
    except ImportError as exc:  # pragma: no cover - image requirements guarantee this dependency
        raise RuntimeError("繁简检索需要 opencc-python-reimplemented；请安装 api/requirements.txt") from exc
    return OpenCC("t2s")


@lru_cache(maxsize=8192)
def normalize_search_text(value: str) -> str:
    """Normalize only comparison text so simplified queries match original traditional sources."""
    return _traditional_to_simplified_converter().convert(value)


def clean_wikitext(value: str) -> str:
    """Turn common MediaWiki markup into readable text without executing it."""
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"__\w+__", "", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"<ref(?:\s[^>]*)?>.*?</ref>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    # Remove simple nested templates repeatedly; templates are metadata, not text.
    for _ in range(4):
        next_text = re.sub(r"\{\{[^{}]*\}\}", "", text)
        if next_text == text:
            break
        text = next_text
    text = re.sub(r"\[\[([^\]|]+\|)?([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[https?://[^\s\]]+\s+([^\]]+)\]", r"\1", text)
    text = re.sub(r"'{2,}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"^\s*[|!]\s*.*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*=+\s*(.*?)\s*=+\s*$", r"\1", text, flags=re.MULTILINE)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, max_chars: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_CHUNK_OVERLAP) -> list[dict[str, Any]]:
    """Split text at paragraph boundaries while keeping a small context overlap."""
    if max_chars <= 0 or overlap < 0 or overlap >= max_chars:
        raise ValueError("max_chars 必须大于 overlap，且都应为非负数")
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if not paragraphs and text.strip():
        paragraphs = [text.strip()]
    chunks: list[dict[str, Any]] = []
    current = ""
    for paragraph in paragraphs:
        pieces = [paragraph[index:index + max_chars] for index in range(0, len(paragraph), max_chars)]
        for piece in pieces:
            candidate = f"{current}\n\n{piece}" if current else piece
            if current and len(candidate) > max_chars:
                chunks.append({"ordinal": len(chunks), "heading": "", "text": current.strip()})
                tail = current[-overlap:].strip() if overlap else ""
                current = f"{tail}\n{piece}" if tail else piece
            else:
                current = candidate
    if current.strip():
        chunks.append({"ordinal": len(chunks), "heading": "", "text": current.strip()})
    return chunks


def _tokens(value: str) -> list[str]:
    # Single Chinese characters plus Latin/number words make a useful offline
    # baseline and avoid pretending that a hash vector is a language model.
    return re.findall(r"[\u3400-\u9fff]|[A-Za-z0-9_]+", value.lower())


def hash_embedding(text: str, dimensions: int = HASH_EMBEDDING_DIMENSIONS) -> list[float]:
    if dimensions <= 0:
        raise ValueError("embedding dimensions must be positive")
    tokens = _tokens(text)
    vector = [0.0] * dimensions
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % dimensions
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    denominator = math.sqrt(sum(value * value for value in left)) * math.sqrt(sum(value * value for value in right))
    return sum(a * b for a, b in zip(left, right)) / denominator if denominator else 0.0


class RemoteEmbedder:
    """OpenAI-compatible embedding provider, configured independently of DeepSeek."""

    def __init__(self, base_url: str, model: str, api_key: str, timeout: int = 60) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    @classmethod
    def from_environment(cls) -> "RemoteEmbedder | None":
        base_url = os.getenv("VECTOR_EMBEDDING_BASE_URL", "").strip()
        model = os.getenv("VECTOR_EMBEDDING_MODEL", "").strip()
        api_key = os.getenv("VECTOR_EMBEDDING_API_KEY", "").strip()
        return cls(base_url, model, api_key) if base_url and model and api_key else None

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        request = Request(
            f"{self.base_url}/embeddings",
            data=json.dumps({"model": self.model, "input": list(texts)}, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"向量服务失败（HTTP {exc.code}）：{detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"无法连接向量服务：{exc.reason}") from exc
        rows = sorted(payload.get("data", []), key=lambda item: item.get("index", 0))
        vectors = [row.get("embedding") for row in rows]
        if len(vectors) != len(texts) or any(not isinstance(vector, list) for vector in vectors):
            raise RuntimeError("向量服务返回数量或格式不正确")
        return vectors


class LocalSentenceTransformerEmbedder:
    """Optional local semantic embedding model for air-gapped NAS indexing.

    The dependency is intentionally optional: the API can continue serving
    deterministic charts if the model package or model files are unavailable.
    Install it only on the machine used to build the reference index.
    """

    def __init__(self, model: str, device: str | None = None, model_path: str | None = None) -> None:
        self.model = model
        self.device = device
        # An indexing machine may keep a verified model checkout at a local
        # path when it cannot reach Hugging Face directly.  Keep `model` as
        # the public/index identity, rather than writing an incidental local
        # filesystem path into SQLite.  This lets a candidate index be
        # compared safely with the same model served on NAS.
        self.model_path = (model_path or "").strip() or model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "本地语义向量需要 sentence-transformers；请安装 api/requirements-embeddings.txt"
            ) from exc
        self._encoder = (
            SentenceTransformer(self.model_path, device=device)
            if device else SentenceTransformer(self.model_path)
        )

    @classmethod
    def from_environment(cls) -> "LocalSentenceTransformerEmbedder | None":
        model = os.getenv("LOCAL_VECTOR_EMBEDDING_MODEL", "").strip()
        if not model:
            return None
        return _local_embedder(
            model,
            os.getenv("LOCAL_VECTOR_EMBEDDING_DEVICE", "").strip(),
            os.getenv("LOCAL_VECTOR_EMBEDDING_MODEL_PATH", "").strip(),
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        batch_size = int(os.getenv("LOCAL_VECTOR_EMBEDDING_BATCH_SIZE", "128"))
        if batch_size < 1:
            raise ValueError("LOCAL_VECTOR_EMBEDDING_BATCH_SIZE must be positive")
        vectors = self._encoder.encode(
            list(texts), batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False,
        )
        return [list(map(float, vector)) for vector in vectors]


@lru_cache(maxsize=4)
def _local_embedder(model: str, device: str, model_path: str = "") -> LocalSentenceTransformerEmbedder:
    """Cache the model per process; loading it for every search is prohibitive."""
    return LocalSentenceTransformerEmbedder(model, device or None, model_path or None)


def configured_embedding_model() -> str:
    """Return the intended query model without loading an optional local model."""
    remote = RemoteEmbedder.from_environment()
    if remote:
        return remote.model
    return os.getenv("LOCAL_VECTOR_EMBEDDING_MODEL", "").strip() or "hash-fallback-384"


def embedding_provider() -> tuple[Any, str]:
    remote = RemoteEmbedder.from_environment()
    if remote:
        return remote, remote.model
    local = LocalSentenceTransformerEmbedder.from_environment()
    return (local, local.model) if local else (None, "hash-fallback-384")


def _lexical_score(query: str, text: str) -> float:
    normalized_query = normalize_search_text(query)
    normalized_text = normalize_search_text(text)
    query_tokens = _tokens(normalized_query)
    if not query_tokens:
        return 0.0
    haystack = _tokens(normalized_text)
    if not haystack:
        return 0.0
    counts = {token: haystack.count(token) for token in set(query_tokens)}
    matched = sum(min(counts[token], 3) for token in set(query_tokens))
    phrase_bonus = 0.25 if normalized_query.strip() and normalized_query.strip() in normalized_text else 0.0
    # Keep an exact phrase above a coincidental full single-character overlap.
    # The score is a ranking signal, not a normalized probability.
    return matched / len(set(query_tokens)) + phrase_bonus


def search_reference_chunks(
    connection,
    query: str,
    limit: int = 8,
    mode: str = "hybrid",
    embedder: Embedder | None = None,
    systems: Sequence[str] | None = ("bazi",),
    max_per_document: int | None = None,
) -> dict[str, Any]:
    """Rank indexed chunks without mixing them into deterministic chart fields."""
    if mode not in {"lexical", "vector", "hybrid"}:
        raise ValueError("mode 必须是 lexical、vector 或 hybrid")
    provider_name = "hash-fallback-384"
    if mode in {"vector", "hybrid"} and embedder:
        provider_name = embedder.model
    rows = connection.execute(
        """SELECT c.id,c.ordinal,c.heading,c.text,c.embedding_json,c.embedding_model,
                  d.external_id,d.title,d.source_id,d.source_url,d.license,d.metadata_json AS document_metadata
           FROM reference_chunks c JOIN reference_documents d ON d.id=c.document_id"""
    ).fetchall()
    query_vector: list[float] | None = None
    if mode in {"vector", "hybrid"}:
        if embedder:
            query_vector = embedder.embed([query])[0]
            provider_name = embedder.model
        else:
            query_vector = hash_embedding(query)
    scored: list[dict[str, Any]] = []
    allowed_systems = set(systems) if systems else None
    def included(row: Any) -> bool:
        try:
            system = json.loads(row["document_metadata"] or "{}").get("system", "bazi")
        except (TypeError, ValueError, json.JSONDecodeError):
            system = "bazi"
        return allowed_systems is None or system in allowed_systems

    filtered_rows = [row for row in rows if included(row)]
    compatible_rows = [row for row in filtered_rows if not query_vector or (row["embedding_model"] or "hash-fallback-384") == provider_name]
    if query_vector is not None and not compatible_rows:
        return {
            "query": query,
            "mode": mode,
            "embedding_model": provider_name,
            "total_indexed": len(rows),
            "systems": sorted(allowed_systems) if allowed_systems else ["all"],
            "items": [],
            "warning": f"索引使用的嵌入模型与当前查询模型不一致；请使用 {provider_name} 重新运行索引。",
        }
    needs_lexical = mode in {"lexical", "hybrid"}
    for row in compatible_rows:
        # Vector-only searches do not need character normalization. Hybrid and
        # lexical searches reuse the cached conversion of each source chunk.
        lexical = _lexical_score(query, row["text"]) if needs_lexical else 0.0
        vector = 0.0
        if query_vector is not None:
            try:
                stored = json.loads(row["embedding_json"] or "[]")
                vector = cosine_similarity(query_vector, stored)
            except (TypeError, ValueError, json.JSONDecodeError):
                vector = 0.0
        score = lexical if mode == "lexical" else vector if mode == "vector" else lexical * 0.35 + vector * 0.65
        if score <= 0:
            continue
        item = {
            "chunk_id": row["id"], "external_id": row["external_id"], "title": row["title"],
            "source_id": row["source_id"], "source_url": row["source_url"], "license": row["license"],
            "ordinal": row["ordinal"], "heading": row["heading"], "snippet": row["text"][:500],
            "score": round(float(score), 6), "lexical_score": round(float(lexical), 6),
            "vector_score": round(float(vector), 6), "embedding_model": row["embedding_model"] or provider_name,
            "system": json.loads(row["document_metadata"] or "{}").get("system", "bazi"),
        }
        scored.append(item)
    scored.sort(key=lambda item: (item["score"], item["chunk_id"]), reverse=True)
    if max_per_document is not None:
        if max_per_document < 1:
            raise ValueError("max_per_document must be at least 1")
        document_counts: dict[str, int] = {}
        diversified: list[dict[str, Any]] = []
        for item in scored:
            key = item["external_id"]
            if document_counts.get(key, 0) >= max_per_document:
                continue
            document_counts[key] = document_counts.get(key, 0) + 1
            diversified.append(item)
        scored = diversified
    return {
        "query": query,
        "mode": mode,
        "embedding_model": provider_name,
        "total_indexed": len(rows),
        "searched_chunks": len(compatible_rows),
        "systems": sorted(allowed_systems) if allowed_systems else ["all"],
        "max_per_document": max_per_document,
        "items": scored[:max(1, min(limit, 50))],
    }


def upsert_reference_document(
    connection,
    document: dict[str, Any],
    chunks: Iterable[dict[str, Any]],
    embedder: Embedder | None = None,
) -> int:
    """Replace one document's chunks atomically, preserving source provenance."""
    chunk_rows = list(chunks)
    texts = [row["text"] for row in chunk_rows]
    if embedder:
        vectors = embedder.embed(texts)
        embedding_model = embedder.model
    else:
        vectors = [hash_embedding(text) for text in texts]
        embedding_model = "hash-fallback-384"
    connection.execute(
        """INSERT INTO reference_documents(source_id,external_id,title,source_url,license,content_sha256,fetched_at,text,metadata_json)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(external_id) DO UPDATE SET source_id=excluded.source_id,title=excluded.title,
             source_url=excluded.source_url,license=excluded.license,content_sha256=excluded.content_sha256,
             fetched_at=excluded.fetched_at,text=excluded.text,metadata_json=excluded.metadata_json""",
        (
            document["source_id"], document["external_id"], document["title"], document["source_url"],
            document["license"], document["content_sha256"], document.get("fetched_at") or datetime.now(timezone.utc).isoformat(),
            document["text"], json.dumps(document.get("metadata", {}), ensure_ascii=False),
        ),
    )
    document_id = connection.execute("SELECT id FROM reference_documents WHERE external_id=?", (document["external_id"],)).fetchone()[0]
    connection.execute("DELETE FROM reference_chunks WHERE document_id=?", (document_id,))
    connection.executemany(
        """INSERT INTO reference_chunks(document_id,ordinal,heading,text,embedding_json,embedding_model,metadata_json)
           VALUES (?,?,?,?,?,?,?)""",
        [
            (document_id, row.get("ordinal", index), row.get("heading", ""), row["text"], json.dumps(vector), embedding_model, json.dumps(row.get("metadata", {}), ensure_ascii=False))
            for index, (row, vector) in enumerate(zip(chunk_rows, vectors))
        ],
    )
    connection.commit()
    return document_id
