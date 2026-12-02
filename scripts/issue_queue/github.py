"""Repository-scoped GitHub REST transport with bounded, explicit pagination.

Injected request callable signature: (method, url, headers, payload, timeout)
-> (HTTP status, response headers, response bytes). Public request() returns
JSON; paginate() returns Page(items, complete). No redirects or automatic retries.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .policy import POLICY_PATH, PolicyError, valid_repository, validate_policy

MAX_RESPONSE_BYTES = 2_000_000
MAX_ISSUE_SCAN_PAGES = 10
Transport = Callable[
    [str, str, dict[str, str], bytes | None, float],
    tuple[int, Mapping[str, str], bytes],
]


class GitHubError(RuntimeError):
    """Sanitized GitHub API failure, retaining status but never response content."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Page:
    """Bounded response items and whether all matching pages were observed."""

    items: list[dict[str, Any]]
    complete: bool
    scan: dict[str, int] | None = None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def _transport(
    method: str,
    url: str,
    headers: dict[str, str],
    payload: bytes | None,
    timeout: float,
) -> tuple[int, Mapping[str, str], bytes]:
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with opener.open(req, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            return response.status, dict(response.headers), body
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), b""
    except (OSError, urllib.error.URLError, ValueError):
        raise GitHubError("GitHub transport failed") from None


class GitHub:
    """Only permits HTTPS API requests rooted in one exact enrolled repository."""

    def __init__(
        self, token: str, repository: str, request: Transport | None = None
    ) -> None:
        if not valid_repository(repository):
            raise GitHubError("Invalid repository")
        if not isinstance(token, str) or not token or any(c in token for c in "\r\n"):
            raise GitHubError("Missing GitHub credential")
        self.repository = repository
        self.prefix = f"/repos/{repository}"
        self._token = token
        self._transport = request or _transport
        self._repository_id: int | None = None

    def _path(self, path: str) -> str:
        parsed = urllib.parse.urlsplit(path)
        decoded = urllib.parse.unquote(parsed.path)
        if (
            parsed.scheme
            or parsed.netloc
            or parsed.fragment
            or not (
                parsed.path == self.prefix or parsed.path.startswith(self.prefix + "/")
            )
            or "\\" in decoded
            or any(segment in {".", ".."} for segment in decoded.split("/"))
            or not (decoded == self.prefix or decoded.startswith(self.prefix + "/"))
            or any(ord(c) < 32 for c in path)
        ):
            raise GitHubError("API path outside enrolled repository")
        return "https://api.github.com" + path

    def _response(
        self, method: str, path: str, data: Any = None
    ) -> tuple[Any, Mapping[str, str]]:
        if method not in {"GET", "POST", "PATCH", "DELETE", "PUT"}:
            raise GitHubError("Unsupported HTTP method")
        url = self._path(path)
        payload = (
            None if data is None else json.dumps(data, separators=(",", ":")).encode()
        )
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "issue-queue-administration/1",
        }
        try:
            status, response_headers, body = self._transport(
                method, url, headers, payload, 30.0
            )
        except GitHubError:
            raise
        except Exception:
            raise GitHubError("GitHub transport failed") from None
        if not 200 <= status < 300:
            raise GitHubError(f"GitHub API HTTP {status}", status)
        if len(body) > MAX_RESPONSE_BYTES:
            raise GitHubError("GitHub response exceeds size budget")
        if not body:
            return None, response_headers
        try:
            return json.loads(body), response_headers
        except (UnicodeError, json.JSONDecodeError):
            raise GitHubError("Invalid GitHub JSON response") from None

    def request(self, method: str, path: str, data: Any = None) -> Any:
        """Execute a repository-scoped request and return parsed JSON."""
        return self._response(method, path, data)[0]

    def _verified_repository_id(self) -> int:
        if self._repository_id is None:
            metadata = self.request("GET", self.prefix)
            if (
                not isinstance(metadata, dict)
                or type(metadata.get("id")) is not int
                or metadata["id"] <= 0
                or not isinstance(metadata.get("full_name"), str)
                or metadata["full_name"].casefold() != self.repository.casefold()
            ):
                raise GitHubError("Repository identity unavailable for pagination")
            self._repository_id = metadata["id"]
        return self._repository_id

    def _pagination_path(self, url: str, endpoint: str, error: str) -> str:
        parsed = urllib.parse.urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.netloc != "api.github.com"
            or parsed.fragment
        ):
            raise GitHubError(error)
        if parsed.path != endpoint:
            if not parsed.path.startswith("/repositories/"):
                raise GitHubError(error)
            alias = (
                f"/repositories/{self._verified_repository_id()}"
                + endpoint.removeprefix(self.prefix)
            )
            if parsed.path != alias:
                raise GitHubError(error)
        path = endpoint + ("?" + parsed.query if parsed.query else "")
        self._path(path)
        return path

    def paginate(self, path: str, limit: int) -> Page:
        """Read at most limit objects, validating every next-page URL."""
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise GitHubError("Invalid pagination budget")
        separator = "&" if "?" in path else "?"
        current = f"{path}{separator}per_page=100&page=1"
        initial = urllib.parse.urlsplit(current).path
        seen: set[str] = set()
        result: list[dict[str, Any]] = []
        while True:
            if current in seen:
                raise GitHubError("Pagination cycle")
            seen.add(current)
            items, headers = self._response("GET", current)
            if not isinstance(items, list) or any(
                not isinstance(x, dict) for x in items
            ):
                raise GitHubError("Invalid GitHub collection response")
            remaining = limit - len(result)
            result.extend(items[:remaining])
            link = next((v for k, v in headers.items() if k.lower() == "link"), "")
            match = re.search(r'<([^>]+)>;\s*rel="next"', link)
            next_path: str | None = None
            if match:
                next_path = self._pagination_path(
                    match[1], initial, "Untrusted pagination link"
                )
            if len(items) > remaining:
                return Page(result, False)
            if next_path is None:
                return Page(result, True)
            if len(result) >= limit:
                return Page(result, False)
            current = next_path

    def issue_window(
        self, state: str, limit: int, rotation: int = 0, *, stride: int | None = None
    ) -> Page:
        """Return an issue-only window, bounded to ten REST page reads.

        The /issues endpoint also returns PRs, which never consume the issue
        limit. For known page totals, rotate the scanned page window by day;
        each repetition advances the issue selection without a writable cursor.
        Cursor-only collections scan a bounded prefix and rotate within it.
        Coverage remains incomplete whenever pages or real issues were omitted.
        """
        if (
            state not in {"open", "closed"}
            or type(limit) is not int
            or not 1 <= limit <= 200
        ):
            raise GitHubError("Invalid issue window")
        if stride is None:
            stride = limit
        if type(stride) is not int or not 1 <= stride <= limit:
            raise GitHubError("Invalid issue window stride")
        if type(rotation) is not int or rotation < 0:
            raise GitHubError("Invalid issue window rotation")
        ordering = (
            "sort=created&direction=asc"
            if state == "open"
            else "sort=updated&direction=desc"
        )
        base = f"{self.prefix}/issues?state={state}&{ordering}&per_page=100&page="
        first, headers = self._response("GET", base + "1")
        links = self._issue_links(headers, urllib.parse.urlsplit(base).path)
        if "next" in links and "last" not in links:
            return self._cursor_issue_window(
                first,
                base + "1",
                links["next"][1],
                limit=limit,
                rotation=rotation,
                stride=stride,
            )
        total_pages = links.get("last", (1, ""))[0]
        # Reserve one request for page-1 metadata when rotating elsewhere.
        count = min(
            total_pages, MAX_ISSUE_SCAN_PAGES - (total_pages > MAX_ISSUE_SCAN_PAGES)
        )
        start = rotation % total_pages + 1 if total_pages > MAX_ISSUE_SCAN_PAGES else 1
        pages = [(start - 1 + offset) % total_pages + 1 for offset in range(count)]
        issues: list[dict[str, Any]] = []
        for page in pages:
            if page == 1:
                items = first
            else:
                items, response_headers = self._response("GET", base + str(page))
                self._issue_links(response_headers, urllib.parse.urlsplit(base).path)
            issues.extend(self._issue_items(items))
        # Same page window returns every total_pages days. Advance within it
        # on that repetition so a full early page cannot starve later issues.
        turn = (
            rotation // total_pages if total_pages > MAX_ISSUE_SCAN_PAGES else rotation
        )
        offset = (turn * stride) % len(issues) if issues else 0
        selected = (issues[offset:] + issues[:offset])[:limit]
        complete = len(pages) == total_pages and len(issues) <= limit
        scan = {
            "pages_scanned": len(set(pages) | {1}),
            "total_pages": total_pages,
            "start_page": start,
            "next_start_page": (start % total_pages) + 1,
        }
        return Page(selected, complete, scan)

    @staticmethod
    def _issue_items(items: Any) -> list[dict[str, Any]]:
        if (
            not isinstance(items, list)
            or len(items) > 100
            or any(not isinstance(x, dict) for x in items)
        ):
            raise GitHubError("Invalid GitHub issue collection response")
        return [x for x in items if "pull_request" not in x]

    def _cursor_issue_window(
        self,
        first: Any,
        first_path: str,
        next_path: str,
        *,
        limit: int,
        rotation: int,
        stride: int,
    ) -> Page:
        endpoint = urllib.parse.urlsplit(first_path).path
        issues = self._issue_items(first)
        seen = {first_path}
        current: str | None = next_path
        while current is not None and len(seen) < MAX_ISSUE_SCAN_PAGES:
            if current in seen:
                raise GitHubError("Pagination cycle")
            seen.add(current)
            items, headers = self._response("GET", current)
            issues.extend(self._issue_items(items))
            links = self._issue_links(headers, endpoint)
            current = links["next"][1] if "next" in links else None
        if current in seen:
            raise GitHubError("Pagination cycle")
        offset = (rotation * stride) % len(issues) if issues else 0
        selected = (issues[offset:] + issues[:offset])[:limit]
        return Page(
            selected,
            current is None and len(issues) <= limit,
            {
                "pages_scanned": len(seen),
                "total_pages": len(seen) if current is None else 0,
                "start_page": 1,
                "next_start_page": 1,
            },
        )

    def _issue_links(
        self, headers: Mapping[str, str], endpoint: str
    ) -> dict[str, tuple[int, str]]:
        """Validate pagination metadata before trusting total-page arithmetic."""
        raw = next((v for k, v in headers.items() if k.lower() == "link"), "")
        result: dict[str, tuple[int, str]] = {}
        for url, relation in re.findall(r'<([^>]+)>;\s*rel="(next|last)"', raw):
            path = self._pagination_path(
                url, endpoint, "Untrusted issue pagination link"
            )
            parsed = urllib.parse.urlsplit(path)
            query = urllib.parse.parse_qs(parsed.query)
            page = query.get("page", [])
            if (
                len(page) != 1
                or not page[0].isdigit()
                or not 1 <= int(page[0]) <= 1_000_000
            ):
                raise GitHubError("Invalid issue pagination metadata")
            result[relation] = (int(page[0]), path)
        return result

    def get_issue(self, number: int) -> dict[str, Any]:
        """Read an issue, rejecting invalid identifiers and malformed responses."""
        if type(number) is not int or number <= 0:
            raise GitHubError("Invalid issue number")
        value = self.request("GET", f"{self.prefix}/issues/{number}")
        if not isinstance(value, dict) or value.get("number") != number:
            raise GitHubError("Invalid issue response")
        return value

    def comments(self, number: int, limit: int = 100) -> Page:
        """Read bounded issue comments with completeness metadata."""
        self._number(number)
        return self.paginate(f"{self.prefix}/issues/{number}/comments", limit)

    def events(self, number: int, limit: int = 100) -> Page:
        """Read actor-attributed issue events, including label removals."""
        self._number(number)
        return self.paginate(f"{self.prefix}/issues/{number}/events", limit)

    @staticmethod
    def _number(number: int) -> None:
        if type(number) is not int or number <= 0:
            raise GitHubError("Invalid issue number")

    def load_default_policy(self) -> tuple[dict[str, Any], str]:
        """Fetch fixed policy path from a resolved default-branch commit SHA."""
        metadata = self.request("GET", self.prefix)
        branch = metadata.get("default_branch") if isinstance(metadata, dict) else None
        if not isinstance(branch, str) or not branch or len(branch) > 255:
            raise GitHubError("Missing default branch")
        commit = self.request(
            "GET", f"{self.prefix}/commits/{urllib.parse.quote(branch, safe='')}"
        )
        sha = commit.get("sha") if isinstance(commit, dict) else None
        if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha):
            raise GitHubError("Invalid default-branch revision")
        content = self.request("GET", f"{self.prefix}/contents/{POLICY_PATH}?ref={sha}")
        if (
            not isinstance(content, dict)
            or content.get("encoding") != "base64"
            or content.get("type") != "file"
        ):
            raise GitHubError("Invalid trusted policy file")
        try:
            raw = base64.b64decode(content["content"].replace("\n", ""), validate=True)
            if len(raw) > 65536:
                raise ValueError
            policy = validate_policy(json.loads(raw))
        except (KeyError, TypeError, ValueError, UnicodeError, PolicyError):
            raise GitHubError("Invalid trusted policy JSON") from None
        if policy["repository"] != self.repository:
            raise GitHubError("Policy repository mismatch")
        return policy, sha
