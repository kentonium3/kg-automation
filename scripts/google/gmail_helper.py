"""Deterministic Gmail CLI for Felix (personal account only).

Invocation: ``python3 -m scripts.google.gmail_helper [--account personal]
[--json] [--dry-run] <command> [...]`` or top-level ``--self-check``.

Security property: the Gmail helper and the inference seam expose no send,
draft, reply or permanent-delete path; the Gmail token is used only by the
helper; no email content is logged or persisted by the helper.

Design rules (contracts/gmail-helper-cli.md, research.md R12):

- Every Gmail call goes through :func:`gmail_transport.gmail_call`; the client
  object is built in exactly one place, :func:`_build_service`.
- Mutations act on message IDs only. There is no thread mutation command.
- The profile address is verified on every command (cached per process), so a
  token for a foreign mailbox is never used for anything.
- Stdout is an optional sorted-key JSON line followed by one ``SUMMARY:`` line
  of counts and IDs. Stderr carries ``ERROR: <fixed code>`` lines only; an
  exception's text is never printed.
- ``list`` and ``read`` output is caller data: this module never writes it to
  a file or a log.

Exit codes: 0 ok, 1 operational (incl. missing Google libraries, 429, 5xx,
network), 2 usage (incl. forbidden account), 3 auth dead.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from typing import Any, Final, NoReturn

from scripts.google import gmail_auth, gmail_body, gmail_transport
from scripts.google.gmail_transport import ForbiddenGmailCall, GmailApiError

EXIT_OK: Final = 0
EXIT_OPERATIONAL: Final = 1
EXIT_USAGE: Final = 2
EXIT_AUTH: Final = 3

# Every fixed error code the helper can print, with its documented exit code.
# Sources: gmail_auth (typed errors), gmail_transport.ERROR_CODES, and the
# helper's own codes. ``tests/google/test_gmail_helper.py`` asserts that every
# code literal raised in gmail_auth and every transport code is listed here.
EXIT_CODE_MAP: Final[dict[str, int]] = {
    # usage (2)
    "account_not_allowed": EXIT_USAGE,
    "label_not_found": EXIT_USAGE,
    "usage_error": EXIT_USAGE,
    "system_label_forbidden": EXIT_USAGE,
    # auth dead (3)
    "token_missing": EXIT_AUTH,
    "token_unreadable": EXIT_AUTH,
    "scope_mismatch": EXIT_AUTH,
    "token_revoked": EXIT_AUTH,
    "refresh_failed_auth": EXIT_AUTH,
    "address_unconfigured": EXIT_AUTH,
    "account_mismatch": EXIT_AUTH,
    "unauthorized": EXIT_AUTH,
    # operational (1)
    "google_libraries_missing": EXIT_OPERATIONAL,
    "token_write_failed": EXIT_OPERATIONAL,
    "token_lock_failed": EXIT_OPERATIONAL,
    "token_lock_timeout": EXIT_OPERATIONAL,
    "token_lock_release_failed": EXIT_OPERATIONAL,
    "refresh_failed_transient": EXIT_OPERATIONAL,
    "refresh_failed_unknown": EXIT_OPERATIONAL,
    "api_transient": EXIT_OPERATIONAL,
    "api_error": EXIT_OPERATIONAL,
    "forbidden": EXIT_OPERATIONAL,
    "not_found": EXIT_OPERATIONAL,
    "rate_limited": EXIT_OPERATIONAL,
    "server_error": EXIT_OPERATIONAL,
    "bad_request": EXIT_OPERATIONAL,
    "network": EXIT_OPERATIONAL,
    "decode_error": EXIT_OPERATIONAL,
    "refresh_failed": EXIT_OPERATIONAL,  # transient refresh; auth_dead maps to 3
    "other": EXIT_OPERATIONAL,
    "forbidden_call": EXIT_OPERATIONAL,
    "internal_error": EXIT_OPERATIONAL,
}

_ID_RE: Final = re.compile(r"[A-Za-z0-9_-]{1,128}")
_SAFE_VALUE_RE: Final = re.compile(r"[A-Za-z0-9_.-]{1,128}")
_METADATA_HEADERS: Final = ["From", "To", "Subject", "Date", "List-Unsubscribe"]
# `label` may never touch these: TRASH would untrash/trash around the dedicated
# `trash` command, SPAM/DRAFT/SENT are not user-managed.
_FORBIDDEN_SYSTEM_LABELS: Final = frozenset({"TRASH", "SPAM", "DRAFT", "SENT"})
_MAX_IDS: Final = 1000
_MAX_LABEL_NAME: Final = 225

# Error classes are always read off the gmail_auth module (never imported by
# name) so a reloaded gmail_auth, as in its own test-suite, cannot desync them.

# Verified (account -> service) cache: the profile-address check runs once per
# process per account.
_VERIFIED: dict[str, Any] = {}


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #


def _emit_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, sort_keys=True), flush=True)


def _summary_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value)
    return text if _SAFE_VALUE_RE.fullmatch(text) else "invalid"


def _emit_summary(fields: dict[str, Any]) -> None:
    """Last stdout line: ``SUMMARY: k=v ...`` in insertion order, safe values."""
    parts = " ".join(f"{k}={_summary_value(v)}" for k, v in fields.items())
    print(f"SUMMARY: {parts}", flush=True)


def _emit_error(code: str) -> None:
    safe = code if code in EXIT_CODE_MAP else "internal_error"
    print(f"ERROR: {safe}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #


class _UsageParser(argparse.ArgumentParser):
    """argparse that reports a fixed code instead of free-form usage text."""

    def error(self, message: str) -> NoReturn:
        raise gmail_auth.GmailUsageError("usage_error")


def _int_range(lo: int, hi: int) -> Any:
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError("not an integer") from None
        if not lo <= value <= hi:
            raise argparse.ArgumentTypeError("out of range")
        return value

    return parse


def _message_id(text: str) -> str:
    if not _ID_RE.fullmatch(text):
        raise argparse.ArgumentTypeError("invalid id")
    return text


def _add_common(parser: argparse.ArgumentParser, top: bool) -> None:
    # Subparsers use SUPPRESS so a value parsed at the top level is not
    # overwritten by the subparser's default.
    parser.add_argument(
        "--account", default=gmail_auth.DEFAULT_ACCOUNT if top else argparse.SUPPRESS
    )
    parser.add_argument(
        "--json", action="store_true", default=False if top else argparse.SUPPRESS
    )
    parser.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        default=False if top else argparse.SUPPRESS,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = _UsageParser(
        prog="gmail_helper",
        description="Deterministic Gmail CLI (Felix email helper; no send path).",
    )
    parser.add_argument("--self-check", dest="self_check", action="store_true")
    _add_common(parser, top=True)
    sub = parser.add_subparsers(dest="command", parser_class=_UsageParser)

    p_list = sub.add_parser("list", help="List messages (or threads) as references")
    _add_common(p_list, top=False)
    p_list.add_argument("--query", default="in:inbox")
    p_list.add_argument("--max", dest="max_results", type=_int_range(1, 500), default=50)
    p_list.add_argument("--page-token", dest="page_token", default=None)
    p_list.add_argument("--threads", action="store_true")

    p_read = sub.add_parser("read", help="Read one message as bounded plain text")
    _add_common(p_read, top=False)
    p_read.add_argument("--id", dest="message_id", type=_message_id, required=True)
    p_read.add_argument(
        "--max-bytes",
        dest="max_bytes",
        type=_int_range(1, gmail_body.MAX_BYTES_CEILING),
        default=gmail_body.MAX_BYTES_CEILING,
    )

    p_label = sub.add_parser("label", help="Add or remove labels on messages")
    _add_common(p_label, top=False)
    _add_ids(p_label)
    p_label.add_argument("--add", nargs="+", action="extend", default=[])
    p_label.add_argument("--remove", nargs="+", action="extend", default=[])
    p_label.add_argument("--create-missing", dest="create_missing", action="store_true")

    p_archive = sub.add_parser("archive", help="Remove INBOX from messages")
    _add_common(p_archive, top=False)
    _add_ids(p_archive)

    p_trash = sub.add_parser("trash", help="Move messages to Trash (recoverable)")
    _add_common(p_trash, top=False)
    _add_ids(p_trash)
    return parser


def _add_ids(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--id",
        dest="ids",
        nargs="+",
        action="extend",
        type=_message_id,
        required=True,
    )


def _unique_ids(args: argparse.Namespace) -> list[str]:
    ids = list(dict.fromkeys(args.ids))
    if not 1 <= len(ids) <= _MAX_IDS:
        raise gmail_auth.GmailUsageError("usage_error")
    return ids


# --------------------------------------------------------------------------- #
# Service construction and verification
# --------------------------------------------------------------------------- #


def _build_service(creds: Any) -> Any:
    """The one place the Gmail client is constructed."""
    build: Any = None
    try:
        from googleapiclient.discovery import build
    except ImportError:
        pass  # raised below, outside the handler
    if build is None:
        raise gmail_auth.GmailDependencyError("google_libraries_missing")
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _verified_service(account: str) -> Any:
    """Return a service whose profile address matches the configured one.

    Runs on every command. Cached per process so a command that makes several
    calls verifies once.
    """
    cached = _VERIFIED.get(account)
    if cached is not None:
        return cached
    creds = gmail_auth.load_credentials(account)
    expected = gmail_auth.expected_address(account)
    service = _build_service(creds)
    profile = gmail_transport.gmail_call(service, "users", "getProfile")
    actual = profile.get("emailAddress") if isinstance(profile, dict) else None
    if not (isinstance(actual, str) and actual.strip().lower() == expected):
        raise gmail_auth.GmailAuthError("account_mismatch")
    _VERIFIED[account] = service
    return service


def _call(service: Any, resource: str, method: str, **kwargs: Any) -> dict[str, Any]:
    return gmail_transport.gmail_call(service, resource, method, **kwargs)


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #


def _cmd_self_check(args: argparse.Namespace) -> int:
    _verified_service(args.account)
    _emit_summary({"op": "self-check", "status": "ok", "account": args.account})
    return EXIT_OK


def _cmd_list(service: Any, args: argparse.Namespace) -> int:
    kwargs: dict[str, Any] = {"q": args.query, "maxResults": args.max_results}
    if args.page_token:
        kwargs["pageToken"] = args.page_token
    items: list[dict[str, Any]] = []
    if args.threads:
        listing = _call(service, "threads", "list", **kwargs)
        for entry in listing.get("threads") or []:
            thread = _call(
                service,
                "threads",
                "get",
                id=entry["id"],
                format="metadata",
                metadataHeaders=_METADATA_HEADERS,
            )
            messages = thread.get("messages") or []
            if messages:
                # A thread is represented by its newest message.
                items.append(gmail_body.message_ref(messages[-1]))
    else:
        listing = _call(service, "messages", "list", **kwargs)
        for entry in listing.get("messages") or []:
            msg = _call(
                service,
                "messages",
                "get",
                id=entry["id"],
                format="metadata",
                metadataHeaders=_METADATA_HEADERS,
            )
            items.append(gmail_body.message_ref(msg))
    next_token = listing.get("nextPageToken") or None
    if args.json:
        _emit_json({"status": "ok", "items": items, "next_page_token": next_token})
    _emit_summary(
        {
            "op": "list",
            "count": len(items),
            "next_page": "yes" if next_token else "no",
        }
    )
    return EXIT_OK


def _cmd_read(service: Any, args: argparse.Namespace) -> int:
    msg = _call(service, "messages", "get", id=args.message_id, format="full")
    result = gmail_body.read_result(msg, args.max_bytes)
    if args.json:
        _emit_json({"status": "ok", "message": result})
    _emit_summary(
        {
            "op": "read",
            "id": args.message_id,
            "truncated": result["truncated"],
            "full_size_bytes": result["full_size_bytes"],
        }
    )
    return EXIT_OK


def _current_labels(service: Any, message_id: str) -> set[str]:
    msg = _call(service, "messages", "get", id=message_id, format="minimal")
    return {str(x) for x in msg.get("labelIds") or []}


def _resolve_labels(
    service: Any, add: list[str], remove: list[str], create_missing: bool, dry_run: bool
) -> tuple[list[str], list[str], list[str]]:
    """Return (add_ids, remove_ids, created_names); create only when allowed."""
    for name in add + remove:
        if not name or len(name) > _MAX_LABEL_NAME:
            raise gmail_auth.GmailUsageError("usage_error")
    if set(add) & set(remove):
        raise gmail_auth.GmailUsageError("usage_error")
    if any(n.strip().upper() in _FORBIDDEN_SYSTEM_LABELS for n in add + remove):
        raise gmail_auth.GmailUsageError("system_label_forbidden")
    listing = _call(service, "labels", "list")
    by_name = {
        str(lab["name"]): str(lab["id"])
        for lab in listing.get("labels") or []
        if isinstance(lab, dict) and "name" in lab and "id" in lab
    }
    if any(by_name.get(n) in _FORBIDDEN_SYSTEM_LABELS for n in add + remove):
        raise gmail_auth.GmailUsageError("system_label_forbidden")
    if any(name not in by_name for name in remove):
        raise gmail_auth.GmailUsageError("label_not_found")
    missing = [n for n in dict.fromkeys(add) if n not in by_name]
    if missing and not create_missing:
        raise gmail_auth.GmailUsageError("label_not_found")
    created: list[str] = []
    for name in missing:
        if dry_run:
            by_name[name] = f"(new)/{name}"  # placeholder, never sent
        else:
            made = _call(
                service,
                "labels",
                "create",
                body={
                    "name": name,
                    "labelListVisibility": "labelShow",
                    "messageListVisibility": "show",
                },
            )
            by_name[name] = str(made["id"])
        created.append(name)
    return [by_name[n] for n in dict.fromkeys(add)], [by_name[n] for n in remove], created


def _apply_label_plan(
    service: Any,
    ids: list[str],
    add_ids: list[str],
    remove_ids: list[str],
    dry_run: bool,
) -> tuple[list[str], list[str]]:
    """Read current labels for every id, then modify only where a delta exists.

    All reads happen before any write, so a missing message aborts before a
    partial change. Identical deltas share one ``batchModify``.
    """
    changed: list[str] = []
    unchanged: list[str] = []
    groups: dict[tuple[tuple[str, ...], tuple[str, ...]], list[str]] = {}
    for message_id in ids:
        current = _current_labels(service, message_id)
        delta_add = tuple(sorted(x for x in add_ids if x not in current))
        delta_remove = tuple(sorted(x for x in remove_ids if x in current))
        if not delta_add and not delta_remove:
            unchanged.append(message_id)
            continue
        changed.append(message_id)
        groups.setdefault((delta_add, delta_remove), []).append(message_id)
    if dry_run:
        return changed, unchanged
    for (delta_add, delta_remove), members in groups.items():
        body: dict[str, Any] = {
            "addLabelIds": list(delta_add),
            "removeLabelIds": list(delta_remove),
        }
        if len(members) == 1:
            _call(service, "messages", "modify", id=members[0], body=body)
        else:
            _call(service, "messages", "batchModify", body={"ids": members, **body})
    return changed, unchanged


def _emit_modify_result(
    op: str,
    changed: list[str],
    unchanged: list[str],
    dry_run: bool,
    as_json: bool,
    created: list[str] | None = None,
) -> int:
    if as_json:
        payload: dict[str, Any] = {
            "status": "ok",
            "changed": changed,
            "unchanged": unchanged,
            "dry_run": dry_run,
        }
        if created is not None:
            payload["created_labels"] = created
        _emit_json(payload)
    summary: dict[str, Any] = {
        "op": op,
        "changed": len(changed),
        "unchanged": len(unchanged),
    }
    if created is not None:
        summary["created_labels"] = len(created)
    summary["dry_run"] = dry_run
    _emit_summary(summary)
    return EXIT_OK


def _cmd_label(service: Any, args: argparse.Namespace) -> int:
    ids = _unique_ids(args)
    if not args.add and not args.remove:
        raise gmail_auth.GmailUsageError("usage_error")
    add_ids, remove_ids, created = _resolve_labels(
        service, args.add, args.remove, args.create_missing, args.dry_run
    )
    changed, unchanged = _apply_label_plan(service, ids, add_ids, remove_ids, args.dry_run)
    return _emit_modify_result("label", changed, unchanged, args.dry_run, args.json, created)


def _cmd_archive(service: Any, args: argparse.Namespace) -> int:
    ids = _unique_ids(args)
    changed, unchanged = _apply_label_plan(service, ids, [], ["INBOX"], args.dry_run)
    return _emit_modify_result("archive", changed, unchanged, args.dry_run, args.json)


def _cmd_trash(service: Any, args: argparse.Namespace) -> int:
    ids = _unique_ids(args)
    changed: list[str] = []
    unchanged: list[str] = []
    for message_id in ids:
        if "TRASH" in _current_labels(service, message_id):
            unchanged.append(message_id)
        else:
            changed.append(message_id)
    if not args.dry_run:
        for message_id in changed:
            _call(service, "messages", "trash", id=message_id)
    return _emit_modify_result("trash", changed, unchanged, args.dry_run, args.json)


_COMMANDS: Final = {
    "list": _cmd_list,
    "read": _cmd_read,
    "label": _cmd_label,
    "archive": _cmd_archive,
    "trash": _cmd_trash,
}


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def _dispatch(args: argparse.Namespace) -> int:
    # Account guard first: nothing path- or network-related happens before it.
    gmail_auth.check_account(args.account)
    if args.self_check:
        return _cmd_self_check(args)
    handler = _COMMANDS.get(args.command or "")
    if handler is None:
        raise gmail_auth.GmailUsageError("usage_error")
    service = _verified_service(args.account)
    return handler(service, args)


def _api_error_outcome(exc: GmailApiError) -> tuple[str, int]:
    if exc.code == "refresh_failed":
        return exc.code, EXIT_AUTH if exc.classification == "auth_dead" else EXIT_OPERATIONAL
    mapped = gmail_auth.classify_http_status(exc.status)
    return exc.code, mapped.exit_code


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns the process exit code (0/1/2/3)."""
    gmail_body.install_log_guard()
    parser = _build_parser()
    exit_code = EXIT_OK
    error_code: str | None = None
    op = "unknown"
    try:
        args = parser.parse_args(argv)
        op = "self-check" if args.self_check else (args.command or "unknown")
        exit_code = _dispatch(args)
    except (
        gmail_auth.GmailUsageError,
        gmail_auth.GmailAuthError,
        gmail_auth.GmailOperationalError,
        gmail_auth.GmailDependencyError,
    ) as exc:
        error_code = exc.code
        exit_code = EXIT_CODE_MAP.get(exc.code, exc.exit_code)
    except GmailApiError as exc:
        error_code, exit_code = _api_error_outcome(exc)
    except ForbiddenGmailCall:
        error_code, exit_code = "forbidden_call", EXIT_OPERATIONAL
    except Exception:  # noqa: BLE001 - never let exception text reach the output
        error_code, exit_code = "internal_error", EXIT_OPERATIONAL
    if error_code is not None:
        _emit_error(error_code)
        status = {EXIT_AUTH: "auth_failed", EXIT_USAGE: "usage_error"}.get(exit_code, "error")
        _emit_summary({"op": op, "status": status})
    return exit_code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
