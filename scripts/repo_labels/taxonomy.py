"""Load and validate ``label-taxonomy.json``, the label scheme's single source of truth.

Standard library only, so office2 filers and CI can import it without new
dependencies. :func:`load` raises :class:`TaxonomyError` with a precise message
for any rule in ``kitty-specs/repo-label-scheme-01M9K4R4/data-model.md`` § Rules.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = REPO_ROOT / "docs" / "design" / "architecture" / "data" / "label-taxonomy.json"

ISSUE_TYPES = frozenset({"Task", "Bug", "Feature", "Documentation", "Research", "RFC", "Debt"})
PRIORITY_LABELS = ("P0", "P1", "P2", "P3")
MAX_DESCRIPTION = 100
_COLOR = re.compile(r"[0-9a-fA-F]{6}")
_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


class TaxonomyError(ValueError):
    """The taxonomy file is missing, malformed, or breaks a data-model rule."""


@dataclass(frozen=True)
class Label:
    name: str
    axis: str
    description: str
    color: str


@dataclass(frozen=True)
class RetiredLabel:
    name: str
    to: tuple[str, ...]
    type: str | None
    rename: bool


@dataclass(frozen=True)
class Taxonomy:
    schema_version: str
    repository: str
    axes: Mapping[str, str]
    labels: Mapping[str, Label]
    retired: Mapping[str, RetiredLabel]
    historical_paths: tuple[str, ...]
    guard_exempt_paths: tuple[str, ...]
    digest: str

    def retired_names(self) -> frozenset[str]:
        return frozenset(self.retired)

    def priority_labels(self) -> tuple[str, ...]:
        return tuple(sorted(n for n, lab in self.labels.items() if lab.axis == "priority"))

    def rename_pairs(self) -> list[tuple[str, str]]:
        """One-to-one in-place renames ``(old, new)``, sorted by old name."""
        return sorted((r.name, r.to[0]) for r in self.retired.values() if r.rename)

    def map_labels(self, labels: Iterable[str]) -> tuple[set[str], set[str], set[str]]:
        """Map an item's labels: ``(added, removed, implied_types)``.

        ``removed`` is every retired label present; ``added`` is every mapped
        target not already present; ``implied_types`` is the issue types the
        removed labels imply. Unrelated labels are untouched.
        """
        current = set(labels)
        removed = {name for name in current if name in self.retired}
        mapped: set[str] = set()
        implied: set[str] = set()
        for name in removed:
            entry = self.retired[name]
            mapped.update(entry.to)
            if entry.type is not None:
                implied.add(entry.type)
        return mapped - current, removed, implied

    def is_historical(self, path: str | Path) -> bool:
        return _matches_any(path, self.historical_paths)

    def is_guard_exempt(self, path: str | Path) -> bool:
        return _matches_any(path, self.guard_exempt_paths)


def load(path: Path | None = None) -> Taxonomy:
    """Load and validate the taxonomy (default: the repo file, not CWD-relative)."""
    target = Path(path) if path is not None else DEFAULT_PATH
    try:
        raw = target.read_bytes()
    except OSError as exc:
        raise TaxonomyError(f"cannot read taxonomy {target}: {exc.strerror}") from None
    try:
        doc = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TaxonomyError(f"taxonomy {target} is not valid JSON: {exc}") from None
    return parse(doc, digest=hashlib.sha256(raw).hexdigest())


def parse(doc: Any, *, digest: str = "") -> Taxonomy:
    """Validate a decoded taxonomy document and build a :class:`Taxonomy`."""
    if not isinstance(doc, dict):
        raise TaxonomyError("taxonomy must be a JSON object")
    for key in ("schema_version", "repository", "axes", "labels", "retired",
                "historical_paths", "guard_exempt_paths"):
        if key not in doc:
            raise TaxonomyError(f"taxonomy is missing required field {key!r}")
    repository = doc["repository"]
    if not isinstance(repository, str) or not _REPOSITORY.fullmatch(repository):
        raise TaxonomyError(f"repository {repository!r} is not OWNER/NAME")
    axes = doc["axes"]
    if not isinstance(axes, dict) or not axes or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in axes.items()
    ):
        raise TaxonomyError("axes must be a non-empty object of axis name to description")

    labels = {name: _label(name, spec, axes) for name, spec in _object(doc, "labels").items()}
    priority = {n for n, lab in labels.items() if lab.axis == "priority"}
    if priority != set(PRIORITY_LABELS):
        raise TaxonomyError(
            f"priority axis must be exactly {list(PRIORITY_LABELS)}, got {sorted(priority)}"
        )

    retired = {name: _retired(name, spec, labels) for name, spec in _object(doc, "retired").items()}
    for entry in retired.values():
        if not entry.rename:
            continue
        if len(entry.to) != 1:
            raise TaxonomyError(f"retired label {entry.name!r}: rename requires exactly one target")
        sharing = sorted(
            other.name for other in retired.values()
            if other.name != entry.name and entry.to[0] in other.to
        )
        if sharing:
            raise TaxonomyError(
                f"retired label {entry.name!r}: rename target {entry.to[0]!r} is also "
                f"the target of {sharing}; cannot rename in place"
            )

    return Taxonomy(
        schema_version=str(doc["schema_version"]),
        repository=repository,
        axes=MappingProxyType(dict(axes)),
        labels=MappingProxyType(labels),
        retired=MappingProxyType(retired),
        historical_paths=_globs(doc, "historical_paths"),
        guard_exempt_paths=_globs(doc, "guard_exempt_paths"),
        digest=digest,
    )


def _object(doc: dict[str, Any], key: str) -> dict[str, Any]:
    value = doc[key]
    if not isinstance(value, dict) or not value:
        raise TaxonomyError(f"{key} must be a non-empty object")
    return value


def _label(name: Any, spec: Any, axes: Mapping[str, str]) -> Label:
    if not isinstance(name, str) or not name.strip():
        raise TaxonomyError(f"label name {name!r} must be a non-empty string")
    if not isinstance(spec, dict):
        raise TaxonomyError(f"label {name!r} must be an object")
    axis = spec.get("axis")
    if not isinstance(axis, str) or axis not in axes:
        raise TaxonomyError(f"label {name!r}: axis {axis!r} is not one of {sorted(axes)}")
    description = spec.get("description")
    if not isinstance(description, str) or not description.strip():
        raise TaxonomyError(f"label {name!r}: description must be non-empty")
    if len(description) > MAX_DESCRIPTION:
        raise TaxonomyError(
            f"label {name!r}: description is {len(description)} chars, limit {MAX_DESCRIPTION}"
        )
    color = spec.get("color")
    if not isinstance(color, str) or not _COLOR.fullmatch(color):
        raise TaxonomyError(f"label {name!r}: color {color!r} is not 6 hex digits")
    return Label(name=name, axis=axis, description=description, color=color.lower())


def _retired(name: Any, spec: Any, labels: Mapping[str, Label]) -> RetiredLabel:
    if not isinstance(name, str) or not name.strip():
        raise TaxonomyError(f"retired name {name!r} must be a non-empty string")
    if name in labels:
        raise TaxonomyError(f"retired label {name!r} is also a live label")
    if not isinstance(spec, dict):
        raise TaxonomyError(f"retired label {name!r} must be an object")
    to = spec.get("to")
    if not isinstance(to, list) or not to or not all(isinstance(t, str) for t in to):
        raise TaxonomyError(f"retired label {name!r}: to must be a non-empty list of names")
    missing = [t for t in to if t not in labels]
    if missing:
        raise TaxonomyError(f"retired label {name!r}: targets {missing} are not live labels")
    issue_type = spec.get("type")
    if issue_type is not None and issue_type not in ISSUE_TYPES:
        raise TaxonomyError(
            f"retired label {name!r}: type {issue_type!r} is not null or one of {sorted(ISSUE_TYPES)}"
        )
    rename = spec.get("rename")
    if not isinstance(rename, bool):
        raise TaxonomyError(f"retired label {name!r}: rename must be true or false")
    return RetiredLabel(name=name, to=tuple(to), type=issue_type, rename=rename)


def _globs(doc: dict[str, Any], key: str) -> tuple[str, ...]:
    value = doc[key]
    if not isinstance(value, list) or not all(isinstance(g, str) and g for g in value):
        raise TaxonomyError(f"{key} must be a list of non-empty glob strings")
    return tuple(value)


@lru_cache(maxsize=256)
def _glob_regex(pattern: str) -> re.Pattern[str]:
    """Translate a path glob: ``**`` spans directories, ``*``/``?`` stay in one segment."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


def _relative(path: str | Path) -> str:
    candidate = Path(path)
    if candidate.is_absolute():
        try:
            candidate = candidate.resolve().relative_to(REPO_ROOT)
        except ValueError:
            return candidate.as_posix()
    text = PurePosixPath(candidate.as_posix()).as_posix()
    return text.removeprefix("./")


def _matches_any(path: str | Path, patterns: Iterable[str]) -> bool:
    rel = _relative(path)
    return any(_glob_regex(p).fullmatch(rel) for p in patterns)
