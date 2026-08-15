"""Internal OpenAI-compatible embedding service for the reference corpus.

This service is intentionally separate from the chart API and DeepSeek.  It
loads a local Chinese embedding model once, serves only the Docker network,
and exposes the small `/v1/embeddings` contract used by `RemoteEmbedder`.
"""

from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .retrieval import LocalSentenceTransformerEmbedder


class EmbeddingRequest(BaseModel):
    model: str = Field(min_length=1, max_length=200)
    input: str | list[str]


def configured_model() -> str:
    return os.getenv("LOCAL_VECTOR_EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5").strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    model = configured_model()
    if not model:
        raise RuntimeError("LOCAL_VECTOR_EMBEDDING_MODEL is required")
    app.state.embedder = LocalSentenceTransformerEmbedder(
        model,
        os.getenv("LOCAL_VECTOR_EMBEDDING_DEVICE", "").strip() or None,
        os.getenv("LOCAL_VECTOR_EMBEDDING_MODEL_PATH", "").strip() or None,
    )
    app.state.model = model
    yield


app = FastAPI(title="Guanxiang Reference Embeddings", version="1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"ok": "true", "model": app.state.model}


@app.post("/v1/embeddings")
def embeddings(request: EmbeddingRequest) -> dict[str, Any]:
    if request.model != app.state.model:
        raise HTTPException(status_code=400, detail=f"configured model is {app.state.model}")
    inputs = [request.input] if isinstance(request.input, str) else request.input
    if not inputs or any(not item.strip() for item in inputs):
        raise HTTPException(status_code=422, detail="input must contain non-empty text")
    vectors = app.state.embedder.embed(inputs)
    return {
        "object": "list",
        "model": app.state.model,
        "data": [{"object": "embedding", "index": index, "embedding": vector} for index, vector in enumerate(vectors)],
        "usage": {"prompt_tokens": 0, "total_tokens": 0},
        "created": int(time.time()),
    }
