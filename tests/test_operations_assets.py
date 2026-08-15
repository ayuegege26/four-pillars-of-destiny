"""Guard the NAS recovery contract without requiring Docker in local tests."""

from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class OperationsAssetsTests(unittest.TestCase):
    def test_watchdog_recovers_the_optional_embedding_service(self) -> None:
        script = (ROOT / "ops" / "container-watchdog.sh").read_text(encoding="utf-8")
        self.assertIn("GUANXIANG_EMBEDDING_CONTAINER_NAME", script)
        self.assertIn('profiles=(--profile semantic)', script)
        self.assertIn('required_containers+=("$EMBEDDING_CONTAINER_NAME")', script)
        self.assertIn('"${profiles[@]}" up -d --no-build', script)

    def test_recovery_assets_cover_boot_and_recurring_checks(self) -> None:
        bootstrap = (ROOT / "ops" / "systemd" / "guanxiang-bazi-bootstrap.service").read_text(encoding="utf-8")
        timer = (ROOT / "ops" / "systemd" / "guanxiang-bazi-watchdog.timer").read_text(encoding="utf-8")
        verifier = (ROOT / "ops" / "verify-recovery.sh").read_text(encoding="utf-8")
        self.assertIn("After=docker.service network-online.target local-fs.target", bootstrap)
        self.assertIn("OnUnitActiveSec=60s", timer)
        self.assertIn("Persistent=true", timer)
        self.assertIn("semantic embedding health is healthy", verifier)
        self.assertIn("restart policy is unless-stopped", verifier)

    def test_operations_manual_documents_agent_runbook_and_data_boundaries(self) -> None:
        manual = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
        handoff = (ROOT / "docs" / "OPERATIONS_AGENT_HANDOFF.md").read_text(encoding="utf-8")
        self.assertIn("项目修改定位", manual)
        self.assertIn("开机恢复演练", manual)
        self.assertIn("OPERATIONS_AGENT_HANDOFF.md", manual)
        self.assertIn("runtime-data/", manual)
        self.assertIn("runtime.env", manual)
        self.assertIn("不要在演练中删除", manual)
        self.assertIn("运维 Agent 交接清单", handoff)
        self.assertIn("unless-stopped", handoff)
        self.assertIn("每分钟", handoff)
        self.assertIn("runtime-data/observatory.db", handoff)

    def test_release_bundle_excludes_runtime_secrets_and_keeps_frontend_context(self) -> None:
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
        self.assertNotIn("web/dist", dockerignore)
        release_script = (ROOT / "scripts" / "make_release_bundle.py").read_text(encoding="utf-8")
        self.assertIn('"runtime.env"', release_script)
        self.assertIn('"runtime-data"', release_script)
        self.assertIn("RELEASE-MANIFEST.json", release_script)
        self.assertIn("__pycache__", release_script)
        self.assertIn('"data/raw"', release_script)
        self.assertIn('"docs"', release_script)


if __name__ == "__main__":
    unittest.main()
