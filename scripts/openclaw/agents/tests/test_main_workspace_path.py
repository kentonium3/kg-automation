"""main/AGENTS.md names the workspace the inventory records for main (#1204).

The prompt once told Felix its workspace was ``~/.openclaw/workspace/`` — the
OpenClaw starter default nothing reads — while the configured workspace is the
one ``service-inventory.json`` records. This cross-checks the prompt against that
source of truth (via agent-prompt-sync's own loader), not against a literal.
The generic "never name the starter path" rule lives in env_assumptions
(``stale_default_workspace``).
"""

from __future__ import annotations

from pathlib import Path

from scripts.openclaw.deploy.deploy_agent_prompts import (
    SERVICE_INVENTORY_RELATIVE,
    iter_agents,
)

MAIN_AGENTS_MD = Path("scripts/openclaw/agents/main/AGENTS.md")


def test_main_agents_md_names_inventory_workspace(repo_root: Path) -> None:
    """Guards: main's prompt naming a workspace other than the configured one."""
    entries = {e.slug: e for e in iter_agents(repo_root / SERVICE_INVENTORY_RELATIVE)}
    assert "main" in entries, "service-inventory.json has no workspace for agent main"
    workspace = str(entries["main"].workspace).rstrip("/")
    text = (repo_root / MAIN_AGENTS_MD).read_text(encoding="utf-8")
    assert f"`{workspace}/`" in text or f"`{workspace}`" in text, (
        f"main/AGENTS.md does not name its configured workspace `{workspace}/` "
        "(service-inventory.json agents.main.workspace)"
    )
