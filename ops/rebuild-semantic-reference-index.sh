#!/usr/bin/env bash
# Build and validate a candidate semantic reference database. It never alters
# the running production database; promotion remains an explicit operation.
set -euo pipefail

APP_DIR="${1:-/vol2/projects/guanxiang-bazi/app}"
DEPLOY_ROOT="$(dirname "$APP_DIR")"
CANDIDATE_DIR="${GUANXIANG_CANDIDATE_DATA_DIR:-$DEPLOY_ROOT/runtime-candidate-data}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
EMBEDDER="${GUANXIANG_REFERENCE_EMBEDDER:-local}"
RUNTIME_ENV="${GUANXIANG_RUNTIME_ENV:-$DEPLOY_ROOT/runtime.env}"
EMBEDDING_ENV="${GUANXIANG_EMBEDDING_ENV:-$DEPLOY_ROOT/embedding.env}"
MODEL_CACHE_DIR="${GUANXIANG_MODEL_CACHE_DIR:-$DEPLOY_ROOT/runtime-model-cache}"

if [ "$EMBEDDER" != "local" ] && [ "$EMBEDDER" != "remote" ]; then
  echo "GUANXIANG_REFERENCE_EMBEDDER must be local or remote" >&2
  exit 2
fi
if [ ! -f "$APP_DIR/data/raw/classics/wikisource-classics.jsonl" ]; then
  echo "Classical snapshot missing: $APP_DIR/data/raw/classics/wikisource-classics.jsonl" >&2
  exit 1
fi

load_env_value() {
  local key="$1"
  local file="$2"
  local value
  value="$(grep -m1 -E "^${key}=" "$file" 2>/dev/null | cut -d= -f2- || true)"
  if [ -n "$value" ]; then
    export "$key=$value"
  fi
}

if [ "$EMBEDDER" = "local" ]; then
  if [ ! -f "$EMBEDDING_ENV" ]; then
    echo "Embedding environment file is missing: $EMBEDDING_ENV" >&2
    exit 1
  fi
  load_env_value LOCAL_VECTOR_EMBEDDING_MODEL "$EMBEDDING_ENV"
  load_env_value LOCAL_VECTOR_EMBEDDING_DEVICE "$EMBEDDING_ENV"
  export HF_HOME="$MODEL_CACHE_DIR"
  if [ -z "${LOCAL_VECTOR_EMBEDDING_MODEL:-}" ]; then
    echo "LOCAL_VECTOR_EMBEDDING_MODEL is required in $EMBEDDING_ENV" >&2
    exit 1
  fi
else
  if [ ! -f "$RUNTIME_ENV" ]; then
    echo "Runtime environment file is missing: $RUNTIME_ENV" >&2
    exit 1
  fi
  load_env_value VECTOR_EMBEDDING_BASE_URL "$RUNTIME_ENV"
  load_env_value VECTOR_EMBEDDING_MODEL "$RUNTIME_ENV"
  load_env_value VECTOR_EMBEDDING_API_KEY "$RUNTIME_ENV"
  if [ -z "${VECTOR_EMBEDDING_BASE_URL:-}" ] || [ -z "${VECTOR_EMBEDDING_MODEL:-}" ] || [ -z "${VECTOR_EMBEDDING_API_KEY:-}" ]; then
    echo "Remote indexing requires VECTOR_EMBEDDING_BASE_URL, VECTOR_EMBEDDING_MODEL and VECTOR_EMBEDDING_API_KEY in $RUNTIME_ENV" >&2
    exit 1
  fi
fi

mkdir -p "$CANDIDATE_DIR"
candidate_db="$CANDIDATE_DIR/observatory.db"
if [ -e "$candidate_db" ]; then
  echo "Candidate database already exists: $candidate_db" >&2
  echo "Choose an empty GUANXIANG_CANDIDATE_DATA_DIR or archive it before rebuilding." >&2
  exit 1
fi

cd "$APP_DIR"
"$PYTHON_BIN" scripts/seed_db.py --database "$candidate_db"
"$PYTHON_BIN" scripts/index_references.py --database "$candidate_db" --embedder "$EMBEDDER"

"$PYTHON_BIN" - "$candidate_db" <<'PY'
import sqlite3
import sys

connection = sqlite3.connect(sys.argv[1])
try:
    models = [row[0] for row in connection.execute(
        "SELECT DISTINCT embedding_model FROM reference_chunks ORDER BY embedding_model"
    )]
    documents = connection.execute("SELECT COUNT(*) FROM reference_documents").fetchone()[0]
    chunks = connection.execute("SELECT COUNT(*) FROM reference_chunks").fetchone()[0]
finally:
    connection.close()
if not models or models == ["hash-fallback-384"]:
    raise SystemExit("Candidate index is not semantic. Refusing promotion.")
if documents < 143 or chunks < 2413:
    raise SystemExit(f"Candidate corpus incomplete: {documents} documents, {chunks} chunks")
print(f"Candidate semantic index ready: {documents} documents, {chunks} chunks, model={','.join(models)}")
PY

echo "Candidate database is ready at: $candidate_db"
echo "Verify it on port 8781 before copying it over runtime-data/observatory.db."
