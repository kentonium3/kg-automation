"""The issue-creation runbook must show a command office2's gh 2.45 can run.

gh 2.45 has no ``gh issue create --type``; the Felix filers post a JSON body
through ``gh api`` instead, and the runbook shows that form.
"""

from __future__ import annotations

import json
import re

from scripts.repo_labels import taxonomy

RUNBOOK = taxonomy.REPO_ROOT / "docs" / "runbooks" / "github-issues-workflow.md"


def _bash_blocks(text: str) -> list[str]:
    return re.findall(r"```bash\n(.*?)```", text, flags=re.DOTALL)


def test_runbook_commands_do_not_need_gh_issue_create_type() -> None:
    for block in _bash_blocks(RUNBOOK.read_text(encoding="utf-8")):
        command = block.replace("\\\n", " ")
        assert not re.search(r"gh issue create[^\n]*--type", command), block


def test_runbook_shows_the_filers_json_body_form() -> None:
    blocks = _bash_blocks(RUNBOOK.read_text(encoding="utf-8"))
    posts = [b for b in blocks
             if "gh api -X POST repos/kentonium3/kg-automation/issues --input -" in b]
    assert posts, "no gh api JSON-body example"
    body = re.search(r"<<'JSON'\n(.*?)\nJSON\n", posts[0], flags=re.DOTALL)
    assert body is not None
    doc = json.loads(body.group(1))
    assert set(doc) >= {"title", "body", "labels", "type"}
    tax = taxonomy.load()
    assert all(name in tax.labels for name in doc["labels"])
