---
id: spec-kitty-implementations
title: Spec Kitty — selecting and testing Python and Go
doc_type: runbook
level: howto
audience: agents_and_humans
status: active
owners: [kent]
last_validated: 2026-12-11
version: v1.0
---

# Select and test Python or Go

> **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa` `docs/runbooks/spec-kitty-implementations.md` at
> commit `0edd8a27` and rewritten for reporting as an outside user of the open-source project
> (kentonium3/kg-automation#1216). The spec-kitty-qa original is unchanged and is not
> maintained from here. **Link rewrites:** none of the relative links changed (`spec-kitty-upgrade.md#…` and
> `spec-kitty-bug-reporting.md#scope` remain sibling links); the link to the company CLI-test guide was
> removed together with the QA test passage it served.

Both implementations remain supported targets. No machine is assigned an implementation by
this runbook. Record each machine's chosen default, and retain explicit executable paths for both
when both are installed. A default is a convenience; every test or report names its actual executable.

| Implementation | Source and defect tracker | Normal update target |
| --- | --- | --- |
| Python | `spec-kitty/spec-kitty` | Current development `main`; after the planned 4.0.0 release and feature freeze, the upstream-designated bug-fix branch or release |
| Go | `spec-kitty/spec-kitty-redesign` | Current `main`, pinned to an exact commit |

The Python 4.0.0 release/freeze is a planned transition, not a claim that it has happened. Confirm
the maintenance ref when upstream designates it; do not invent a branch name. Continue testing
Python after that transition. Go's upstream Python parity pin is a compatibility reference, not
the identity of the Go binary and not an instruction to hold Python at that pin.

## Identify and select a build

Keep this record for each machine and implementation: source repository, full source commit
(9 characters in human-facing reports), installation method, absolute executable path, reported
version, installation date, and chosen default. For Go also record compiler version, binary SHA256,
and the embedded upstream parity pin. Preserve Python's installer receipt and resolved commit.
Never infer implementation or freshness from the displayed version or project metadata.

On the inspected Linux uv installation, the Python executable remains directly callable at
`~/.local/share/uv/tools/spec-kitty-cli/bin/spec-kitty`. Other machines must discover their own
uv/pipx path using [the Python provenance procedure](spec-kitty-upgrade.md#1-establish-what-is-installed--the-only-reliable-identifier).
Keep Go binaries outside that Python-managed entrypoint, for example:

```sh
SK_PYTHON_BIN="$HOME/.local/share/uv/tools/spec-kitty-cli/bin/spec-kitty"
SK_GO_BIN="$HOME/.local/lib/spec-kitty/go/<full-go-commit>/spec-kitty"
"$SK_PYTHON_BIN" --version
"$SK_GO_BIN" --version
command -v spec-kitty
```

Replace placeholders and verify both paths against their provenance records. The version probes
are supplementary checks, not proof of source identity. For an agent-driven mission, set the
selected binary's directory first on that session's PATH so generated commands invoking bare
`spec-kitty` resolve consistently. Verify resolution in the actual assistant shell and hooks;
an interactive shell alias does not select the binary for subprocesses. Keep that selection for
the whole mission. No fleet-wide default or shell configuration change is implied.

Python's installer still owns its published entrypoint (often `~/.local/bin/spec-kitty`). A uv/pipx
install, upgrade or uninstall may replace or delete it even if it currently selects Go. Record
ownership and recheck executable resolution after either implementation's maintenance. Retain the
previous binary/environment and provenance before changing the selected build.

## Updates and release-path tests

Follow [the shared standing rules](spec-kitty-upgrade.md#0-the-standing-rules): install new commits
on the selected development/maintenance ref even if CI is red; do not reinstate a green-CI gate.
Compare installed and target commits within the same implementation's repository. Do not compare
a Go source SHA with a Python source SHA as if they belonged to one history.

Python retains [the uv/pipx and local-wheel instructions](spec-kitty-upgrade.md#3-install--the-build-path-and-the-tag-path-are-different-commands).
After the planned freeze, track upstream's bug-fix updates without treating new Go commits as
Python updates. When either implementation publishes a release, deliberately test its release
installation route as well. Preserve the other implementation while doing so.

### Build Go from the selected commit

Use an authenticated checkout of `spec-kitty/spec-kitty-redesign`, a clean source tree, and Go
1.26 or newer as required by its current `go.mod`. Recheck that requirement at the selected ref.
These POSIX examples install into a separate directory, leaving Python installed:

```sh
SK_GO_SOURCE="$HOME/repos/spec-kitty-redesign"
git -C "$SK_GO_SOURCE" fetch origin
gh api repos/spec-kitty/spec-kitty-redesign/commits/main --jq .sha
# Record that full SHA and check it out in a clean dedicated checkout/worktree.
git -C "$SK_GO_SOURCE" status --porcelain
git -C "$SK_GO_SOURCE" rev-parse HEAD
```

Proceed only when HEAD is the recorded target and the tree is clean; preserve existing work rather
than resetting a working checkout. Build from that checkout:

```sh
cd "$SK_GO_SOURCE"
SK_GO_SHA=$(git rev-parse HEAD)
SK_GO_DEST="$HOME/.local/lib/spec-kitty/go/$SK_GO_SHA"
mkdir -p "$SK_GO_DEST"
go version
CGO_ENABLED=0 go build -buildvcs=true -trimpath -o "$SK_GO_DEST/spec-kitty" ./cmd/spec-kitty
go version -m "$SK_GO_DEST/spec-kitty"
sha256sum "$SK_GO_DEST/spec-kitty"
cat internal/assets/data/UPSTREAM_REVISION
```

Save those outputs with the build record. Confirm the embedded `vcs.revision` matches the target
and `vcs.modified=false`; a later checkout HEAD does not establish an already-built binary's SHA.
On macOS use `shasum -a 256` in place of `sha256sum`. Use the prior directory to select an older
Go binary; never replace Python's managed script with `go install` output accidentally.

### Test a Go release installation

Resolve the chosen tag to its source commit. Use authenticated GitHub downloads for the private
repository; select the archive for the machine's OS/architecture and download `SHA256SUMS` from
the same release. For example, on Linux amd64:

```sh
SK_GO_TAG='<exact-v-prefixed-tag>'
SK_GO_VERSION=${SK_GO_TAG#v}
SK_GO_DOWNLOAD=$(mktemp -d)
gh release download "$SK_GO_TAG" --repo spec-kitty/spec-kitty-redesign \
  --pattern "spec-kitty_${SK_GO_VERSION}_linux_amd64.tar.gz" \
  --pattern SHA256SUMS --dir "$SK_GO_DOWNLOAD"
cd "$SK_GO_DOWNLOAD"
awk -v name="spec-kitty_${SK_GO_VERSION}_linux_amd64.tar.gz" '$2 == name' SHA256SUMS > selected.sha256
test -s selected.sha256 && sha256sum -c selected.sha256
# Only after checksum verification succeeds:
tar -xzf "spec-kitty_${SK_GO_VERSION}_linux_amd64.tar.gz"
```

Install the extracted binary into its own versioned directory and record its source commit and
checksum. The upstream shell installer currently defaults to `Ivan-Melck/spec-kitty-go`; using it
for this target requires `SPEC_KITTY_REPO=spec-kitty/spec-kitty-redesign` plus explicit version and
destination. An installer fetching the latest release does not track new `main` commits.
Release labels can differ from migration versions: the observed `v4.0.0rc7.5` testing release
reports that label while using RC8 semantics. Identify the source commit, not the number.

## Project state, generated surfaces and rollback

Installing/selecting a binary and upgrading a project are separate actions. Use the selected
binary explicitly for project commands. Before upgrading an existing project, retain the
[upgrade runbook's state-preservation gates](spec-kitty-upgrade.md#4-per-repo-project-state--gates-first-and-they-are-hard-stops)
and inspect the selected build's help and migration plan. Do not copy historical Python repairs
into Go merely because the command names match.

For Go, the upstream documented routes are `upgrade --dry-run`, followed by the gated application
of `upgrade --yes`; missing generated commands/skills use
`agent config sync --create-missing --keep-orphaned`, then `verify-setup`. Review customizations
and verify the resulting files; do not infer successful repair from a count or version stamp.

Both implementations can update shared runtime assets and global assistant skills/commands during
ordinary startup. Separate `SPEC_KITTY_HOME` values alone do not isolate global agent directories:
Go still derives those from the user's home. Back up shared assets and customizations before
switching a real mission. For comparison runs use independent disposable project copies and a
dedicated test account/container with its own home and agent directories. Do not run concurrent
writers from different implementations against the same mission or event logs.

Compatibility must be checked for the exact pair of builds and their migration levels. Neither
CLI reverses migrations. Selecting an older binary does not restore project state; rollback may
also require restoring project snapshots and shared assets. A comparison must start from equivalent
pre-upgrade snapshots, not let the second implementation consume the first one's mutations.

## Reporting

Use [the reporting runbook](spec-kitty-bug-reporting.md#scope) to select the tracker and record
implementation-specific evidence. Python workarounds and closed issues are historical context for
Go, not proof that a Go symptom has the same cause or that its fix is present. A test of Go does not
establish Python parity unless both builds and equivalent starting fixtures were actually tested.

## Source references and verification boundary

The Go command/build instructions were checked against its
[README](https://github.com/spec-kitty/spec-kitty-redesign/blob/e621f7d4e46e7d874493f17ee4c6dfff6418ef87/README.md),
[go.mod](https://github.com/spec-kitty/spec-kitty-redesign/blob/e621f7d4e46e7d874493f17ee4c6dfff6418ef87/go.mod),
[home resolution](https://github.com/spec-kitty/spec-kitty-redesign/blob/e621f7d4e46e7d874493f17ee4c6dfff6418ef87/internal/project/home.go),
and [global agent paths](https://github.com/spec-kitty/spec-kitty-redesign/blob/e621f7d4e46e7d874493f17ee4c6dfff6418ef87/internal/agents/paths.go)
on 2026-11-03. This documentation update did not execute installs, project upgrades or a Go mission.
Consult the selected build's parity record for its known differences; current parity main and the
unmerged native-runtime work are distinct targets.
