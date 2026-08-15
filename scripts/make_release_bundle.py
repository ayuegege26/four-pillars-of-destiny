"""Create a safe, hashed release bundle for NAS operators."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tarfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUDE_DIRS = ("api", "ops", "scripts", "web/dist", "data/raw", "docs")
INCLUDE_FILES = (".dockerignore", "Dockerfile", "Dockerfile.embedding", "docker-compose.yml", "embedding.env.example", ".env.example", "README.md")
DATABASE = ROOT / "data" / "observatory.db"
SNAPSHOT = ROOT / "data" / "raw" / "classics" / "wikisource-classics.jsonl"
EXCLUDED_DIR_NAMES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git", ".venv", "node_modules"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".tsbuildinfo"}


def ignore_release_files(directory: str, names: list[str]) -> set[str]:
    """Skip caches while copying, avoiding locked-cache cleanup on Windows."""
    ignored: set[str] = set()
    for name in names:
        path = Path(directory) / name
        if name in EXCLUDED_DIR_NAMES or path.suffix in EXCLUDED_SUFFIXES:
            ignored.add(name)
    return ignored


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_bundle(destination: Path, version: str) -> dict:
    if not DATABASE.is_file() or not SNAPSHOT.is_file():
        raise SystemExit("正式数据库或净化后的古籍快照不存在")
    staging = destination / f"guanxiang-bazi-{version}"
    if staging.exists():
        raise SystemExit(f"发布目录已存在，拒绝覆盖：{staging}")
    staging.mkdir(parents=True)
    for relative in INCLUDE_DIRS:
        source = ROOT / relative
        if not source.exists():
            raise SystemExit(f"发布文件缺失：{source}")
        shutil.copytree(source, staging / relative, ignore=ignore_release_files)
    for relative in INCLUDE_FILES:
        source = ROOT / relative
        target = staging / relative
        if not source.is_file():
            raise SystemExit(f"发布文件缺失：{source}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    (staging / "release-data").mkdir()
    shutil.copy2(DATABASE, staging / "release-data" / "observatory.db")
    shutil.copy2(SNAPSHOT, staging / "release-data" / "wikisource-classics.jsonl")
    manifest = {"version": version, "created_at": datetime.now(timezone.utc).isoformat(), "reference_policy": "AI analysis and classical retrieval remain separate", "files": [], "excluded": ["runtime.env", "runtime-data", "embedding.env", "runtime-model-cache", ".git", "data/model-cache", "wheels/torch-*.whl"]}
    for path in sorted(staging.rglob("*")):
        if path.is_file() and path.suffix not in EXCLUDED_SUFFIXES:
            manifest["files"].append({"path": path.relative_to(staging).as_posix(), "bytes": path.stat().st_size, "sha256": sha256(path)})
    (staging / "RELEASE-MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    archive = destination / f"guanxiang-bazi-{version}.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        handle.add(staging, arcname=staging.name)
    return {"directory": str(staging), "archive": str(archive), "version": version, "files": len(manifest["files"]), "database_sha256": sha256(staging / "release-data" / "observatory.db"), "snapshot_sha256": sha256(staging / "release-data" / "wikisource-classics.jsonl")}


def main() -> int:
    parser = argparse.ArgumentParser(description="生成不含密钥和运行时数据的 NAS 发布包")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "releases")
    parser.add_argument("--version", default=datetime.now(timezone.utc).strftime("%Y%m%d-clean-semantic"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    print(json.dumps(build_bundle(args.output, args.version), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
