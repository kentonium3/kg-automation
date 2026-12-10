"""Pure historical writer prose guard/renderer, independent of queue authority."""

from __future__ import annotations

import re
from typing import Any


class ProseError(ValueError):
    """Text violates the established administrative writer contract."""


def render_prose(value: Any, limit: int = 500) -> str:
    """Preserve exact writer acceptance/rendering; callers choose exception type.

    Proposal callers must separately require identity with the original text;
    this renderer never grants permission to repair generated model output.
    """
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or any(ord(c) < 32 for c in value)
        or re.search(r"[@<>\[\]\\]|//|\b[\w+.-]+:(?=\S)", value)
        or re.search(r"root.?cause|caused by|structural fix", value, re.IGNORECASE)
    ):
        raise ProseError("Unsafe administrative rationale")
    rendered = re.sub(r"#(?=\d)", "", value).replace("`", "").replace("*", "")
    # An intraword underscore is an identifier character, not Markdown.
    # Boundary/doubled underscores still require rendering and are rejected
    # by the unchanged-prose proposal contract.
    return re.sub(r"(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", " ", rendered)
