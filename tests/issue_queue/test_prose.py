"""Original writer prose behavior and stricter, unchanged model-prose contract."""

from __future__ import annotations

from typing import Any

import pytest

from scripts.issue_queue.proposals import ProposalError, _text
from scripts.issue_queue.prose import ProseError, render_prose
from scripts.issue_queue.writer import WriterError, _plain


@pytest.mark.parametrize(
    ("value", "rendered"),
    [
        (" Plain symptom. ", " Plain symptom. "),
        (
            "Reported symptom: the control is absent.",
            "Reported symptom: the control is absent.",
        ),
        ("www.example.com", "www.example.com"),
        ("Issue #59 and ##60", "Issue 59 and #60"),
        ("`name` **bold** and *single*", "name bold and single"),
        ("a__b _ c", "a  b   c"),
        ("  `*_#12_*`  ", "   12   "),
        ("root  cause", "root  cause"),
        ("caused-by wording", "caused-by wording"),
        ("structural-fix wording", "structural-fix wording"),
    ],
)
def test_writer_exact_historical_rendering(value: str, rendered: str) -> None:
    assert _plain(value) == rendered
    assert render_prose(value) == rendered


@pytest.mark.parametrize(
    "value",
    [
        None,
        1,
        "",
        "  ",
        "line\nbreak",
        "tab\ttext",
        "@person",
        "<tag>",
        "[symptom]",
        "back\\slash",
        "a//b",
        "ratio 1:2",
        "No ROOT cause is asserted.",
        "No root-cause is asserted.",
        "No rootcause is asserted.",
        "No root.cause is asserted.",
        "No caused by claim is made.",
        "No structural fix is proposed.",
    ],
)
def test_writer_rejects_original_forbidden_syntax_and_literal_phrases(
    value: Any,
) -> None:
    with pytest.raises(WriterError, match="Unsafe administrative rationale"):
        _plain(value)
    with pytest.raises(ProseError):
        render_prose(value)


@pytest.mark.parametrize("maximum", [120, 500])
def test_writer_and_proposal_keep_exact_hard_bounds(maximum: int) -> None:
    text = "x" * maximum
    assert _plain(text, maximum) == _text(text, maximum) == text
    with pytest.raises(WriterError):
        _plain(text + "x", maximum)
    with pytest.raises(ProposalError):
        _text(text + "x", maximum)


@pytest.mark.parametrize(
    "value",
    [
        "Reports share symptoms without asserting a common root cause.",
        "No ROOT-cause conclusion is stated.",
        "No caused by claim is made.",
        "No structural fix is proposed.",
        "A [bounded] symptom.",
        "A back\\slash in prose.",
        "Ratio 1:2 observed.",
        "**Reported** symptom.",
        "A `code` name.",
        "_emphasis_ differs.",
        "Issue #59 describes a symptom.",
        "www.example.com",
    ],
)
def test_model_prose_rejects_writer_refusal_or_rewrite_and_stricter_links(
    value: str,
) -> None:
    with pytest.raises(ProposalError) as rejected:
        _text(value)
    assert rejected.value.diagnostic_code == "proposal_text_invalid"


@pytest.mark.parametrize(
    "value",
    [
        "Reports share the observed symptom.",
        " Issue 59 describes an absent control. ",
        "Reported symptom: Save is absent.",
        "report_name differs.",
        "The for_review transition violates the documented contract.",
    ],
)
def test_model_accepted_prose_is_returned_original_and_writer_unchanged(
    value: str,
) -> None:
    assert _text(value) is value
    assert _plain(_text(value)) == value


def test_december_10_identifier_rationale_is_preserved_exactly() -> None:
    value = (
        "Issue 710 reports that move-task to for_review fails with an illegal transition "
        "in consumer repositories, even though the pre-review gate is documented as "
        "warn-only and non-blocking. The plain transition is blocked from lane worktrees, "
        "which contradicts the documented contract."
    )
    assert len(value) == 278
    assert _text(value) == _plain(value) == value
