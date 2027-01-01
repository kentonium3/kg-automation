---
id: spec-kitty-upgrade
title: Spec-Kitty Upgrade — standing procedure
doc_type: runbook
level: howto
audience: agents_and_humans
status: active
owners: [kent]
last_validated: 2026-12-17
version: v1.14
---

# Spec-Kitty upgrade — the standing procedure

> **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa` `docs/runbooks/spec-kitty-upgrade.md` at
> commit `0edd8a27` and rewritten for reporting as an outside user of the open-source project
> (kentonium3/kg-automation#1216). The spec-kitty-qa original is unchanged and is not
> maintained from here. **Link rewrites:** `../spec-kitty-issues.md#defects` → `../diagnostics/spec-kitty-issues.md#defects`
> (three occurrences, including one link label); sibling links to `spec-kitty-implementations.md` unchanged. Other changes: the
> generated-surface passage no longer requires copy approval before filing (it points at the bug-reporting
> runbook), a sentence was added to the two-account passage saying the company accounts are being shut
> down, and the §7 pointer to kg-automation was reworded because this copy now lives there.
>
> **2026-12-12:** fixed the force-regenerate recipe (§3a): it selected stale files by comparing the
> marker to the installed version, which selects nothing between two builds reporting the same
> version. It now classifies marker-bearing files before the upgrade with the old CLI (regenerate
> and compare), deletes only unmodified ones afterwards, and patches hand-edited ones; it also names
> the explicit regenerating command (`doctor skills --fix`), because the `doctor command-files` handler is
> a read-only check, though any other command's startup sync may regenerate first; the recipe also
> restores mode-0444 files with a verified forced copy and starts from an empty backup directory
> (post-merge review, five rounds). The source runbook carried this defect.

**Read this before every spec-kitty upgrade, and before making any statement about which build or
which repository line is installed.** It is deliberately version-agnostic: no release name appears in
a heading, so it never becomes a historical artifact the way a per-version plan does.

## Choose the implementation first

Retain both Python (`open-kitty/spec-kitty`) and Go (`spec-kitty/spec-kitty-redesign`). Follow
[Select and test Python or Go](spec-kitty-implementations.md) for executable selection, Go source
builds/releases, separate provenance and safe comparison/rollback. No machine default has been
chosen by this procedure. The uv/pipx, wheel and Python-source repair instructions below remain
the Python path; shared evidence and state-preservation requirements apply to either implementation.

Python is planned to release as 4.0.0 and then freeze features while continuing bug fixes. Until
that happens follow its development ref; afterwards follow upstream's designated maintenance ref
or release. Continue tracking Go independently. Do not retire the Python installation instructions
or move its historical issues to the Go tracker.

> **v1.3 (2026-09-02).** The rule in §0 was already correct and was still being broken, because the
> *mechanism* had rotted: every provenance path was pipx-only on a machine that uses `uv`, the
> decision tree had no branch for a locally built wheel (our most common case, and the one whose
> artifact carries no commit id), and the whole procedure assumed a single repository line at a moment
> when two lines with disjoint history were publishing overlapping version numbers. An agent following
> the old §1 literally would find nothing and fall back to `--version` — breaking rule 2 *by obeying
> the runbook*. Fixed in §1a/§1b/§1c and §2a. Added rule 3 (we are always ahead of the last release)
> and rule 4 (numbers do not identify a line).
>
> **Revised 2026-09-07, before landing.** Convergence ran and the second line was archived, so §2a
> collapsed to a short statement of fact per its own deletion trigger, and rule 4 lost the two-line
> argument it no longer needs. §1c now names its fields after the contract upstream is standardizing
> (`spec-kitty/spec-kitty#2771`). Every repository reference is `spec-kitty/spec-kitty`: the
> `Priivacy-ai` path is a redirect to the same repo and no longer identifies anything.

> **v1.4 (2026-09-13).** Measured on the `3.2.6.1` → `4.0.0rc1` release-path upgrade. Two mechanisms
> had rotted, both in the same direction — reporting success while leaving the most important files
> stale. **(a)** The "deleting ONE file rewrites all 15" recipe no longer holds; it rewrote only the
> deleted file, and the four left behind were precisely the prompt-driven runbooks (`analyze`, `plan`,
> `specify`, `tasks`) that carry the step instructions, while every CLI shim updated cleanly. Delete
> every file whose marker is stale. **(b)** `doctor tool-surfaces --fix` printed a warning naming four
> stale commands and then reported `Repaired: 4 surface(s)` — for four *different* surfaces. The
> matching count reads as confirmation and is not. Both now say so in place.
>
> Also recorded for the release path: PyPI carries `4.1.5` and `4.2.0a1` from the **retired
> `Priivacy-ai` line**, uploaded five months *before* `4.0.0rc1`. An unpinned install resolves to the
> dead line's higher number. The exact `==` pin is not a formality here — see §3.

> **v1.5 (2026-09-23).** Fixes a **silent** defect in the post-check that verifies an upgrade moved.
> The `commit_id` / `url` greps in §3 and §6 spelled the JSON as `": "`, but `direct_url.json` has no
> space after the colon, so they matched nothing. An empty result there does not look like a broken
> pattern; it looks like "no `commit_id`, so this came from the package index" — §1b's third case, and
> the wrong provenance for a git install. All four occurrences now use `[[:space:]]*`. Found by
> executing this runbook to put `1ee5f2d32` on the Mac.
>
> Also recorded there: this machine has **both** installers present, which §1a says should not happen.
> `pipx` owns `~/.local/bin/spec-kitty`; a `uv tool` install of `3.2.7` sits shadowed behind it.

> **v1.6 (2026-09-29).** Closes the contradiction the previous commit opened. That commit corrected
> §4 — `--yes` opts *into* the mission-state repair and `< /dev/null` no longer declines it — but left
> §5's section, the one actually **titled** for this hazard, still carrying a ✅ FIXED verdict, a
> "Current safe form" block publishing both of the unsafe commands, and a ⛔ **"it is not a fault to
> file."** A reader who went looking for the hazard by name found the retired recipe. §5 is now the
> reversal, with the old finding kept as history.
>
> Also measured here, on `4f74543de`: **§4's prescribed substitute is inert.** `spec-kitty upgrade
> --project < /dev/null` prints `Apply 2 migration(s)? [Y/n]:` and exits `Upgrade cancelled.` — safe
> because it applies nothing. The hash-gated `--yes` path is the only working non-interactive form,
> and §5 now spells it out end to end. §3a's `--yes` is flagged in place rather than silently edited.
>
> Frontmatter had also not been bumped for the §4 correction; v1.6 covers both changes.

> **v1.7 (2026-10-02).** Measured on the `4.0.0rc5` release-path upgrade (tag `cc58393e0`). Three
> changes: **(a)** §4 gains gate 5. Fetch, and do not upgrade a branch that is behind its remote. A
> project clone upgraded while one commit behind conflicted on push in exactly the tracked manifests
> the upgrade rewrites, and the upgrade had to be redone on top of the remote. **(b)** §1a: a
> shadowed second installer is a hazard, and **removing it with `uv tool uninstall` deleted the
> active pipx entry point**, because both receipts claim the same path. **(c)** §6: the bundled
> dashboard was removed upstream (#5530), so the global command set is 14 files, not 15.

> **v1.8 (2026-10-02).** Adds §5's *`Unresolved tool-surface drift` after the migrations applied*,
> measured on the same `4.0.0rc5` upgrade across two more repos. The drift was generated output that
> another checkout's manifest commit had re-hashed, and the right first move is
> `doctor tool-surfaces --fix`, not deletion. Deleting is reserved for managed skills proven
> generated, because those have no consent route in rc5. Filed as `spec-kitty/spec-kitty#5574` and
> `#5575`.

> **v1.9 (2026-10-20).** Measured on `17f02e260` → `5068301dd` (reports `4.0.0rc8`) in
> `kg-automation`. Upstream retired **version-window migration selection** (ADR 2026-10-17-1 §3,
> `ef23380b7`, design spike `spec-kitty/spec-kitty#5230`). Selection is now a diff against an explicit
> **migration ledger**, gated by each migration's `detect()`. Everything in this file that reasons from
> `from_v < target <= to_v` is history from this build on, including the "stranded repo" re-stamp
> waiver in §4. New **§4b** covers the first upgrade onto a ledger build: on a long-lived repo it
> re-selects every migration never recorded as applied, back to `0.2.0`. The mission-state catch-up
> it runs is **correct**. The legacy surface migrations it also re-runs are where the damage is.
> Smaller corrections: the dry-run now errs in *both* directions (§5); `doctor tool-surfaces --fix`
> no longer recreates `dist/spec-kitty-plugins/` (§3a); and not every fleet repo is
> `auto_commit: true` (§5).

> **v1.10 (2026-11-17).** The workaround register is now the only place workarounds live. §3a's
> spec-kitty/spec-kitty#6273 paragraph is now a pointer to its register row. §3a's status table for
> #3651–#3654, and its rule to edit this runbook and the register together, are removed. The
> upgrade procedure itself is unchanged.

> **v1.12 (2026-11-27).** Add concurrent Python/Go use and independent update policies (Kent,
> 2026-11-03; ported onto v1.11). Historical Python measurements below retain their original
> source, date and limits; they are not Go probes.

> **v1.13 (2026-12-04).** Two fixes from the `7d4680135` → `538f41cfc` upgrade on Office3 and the
> MacBook. **(a)** §3a's stale-marker loop compared each file to the whole `--version` line with spaces
> stripped (`spec-kitty-cliversion4.0.0rc9`), which never matches a marker, so it listed every file as
> stale. It now takes the version token alone. That was harmless only because the procedure
> regenerates every file anyway. **(b)** §1a now gives the Windows uv paths.

> **v1.14 (2026-12-17).** Two findings from the `4.0.0rc9` release-path upgrade (tag `5876f31f`) on
> Office4, Office3 and the MacBook. **(a)** §3: releases are now published on the open-kitty index, not
> PyPI, and pipx with the **uv backend** ranks `--extra-index-url` above `--index-url`, so the obvious
> pipx form fails; the working form is given. **(b)** §3: `pipx install --force` reuses the venv, so a
> stale `python3.X` dist-info from an earlier interpreter survives it.

> **Why it exists.** We upgrade to **builds**, not releases. A build-pinned upgrade cannot follow the
> semver path, and the semver path **fails silently** rather than loudly — it reports us current and
> does nothing. The knowledge lived only inside an executed one-off plan
> ([the 2026-08-13 record, preserved at its last git revision](https://github.com/spec-kitty/spec-kitty-qa/blob/33139ed64e3595481e429b4fb87abbadfb0a9da3/docs/evidence/spec-kitty-upgrade-2026-08-13.md))
> and in an operator's head, so it had to be re-explained each
> time. This is the permanent home.

## 0. The standing rules

1. **Upgrade on new upstream commits on the selected development/maintenance ref, even when upstream CI is RED.** Red is the CLI maintainer's
   deliberate urgency signal, not a quality verdict. **The old "wait for green CI" gate is retired and
   must not be reinstated.**
2. **The version string identifies nothing. Cite the commit.** Two installs reporting the same
   `3.2.6rc2` were **323 commits apart**. Every report, issue, and status line names the SHA.
3. **We are always ahead of the last official release — that is the steady state, not an exception.**
   The installed build matches a published release only on release day. So "the installed version is
   X, therefore the build is Y" is wrong on every other day.

   **Track the selected implementation's development or maintenance commits.** Go follows its
   `main`; Python follows development `main` until the planned 4.0.0 feature freeze, then upstream's
   designated bug-fix ref/releases. Do not wait for a tag while that ref has newer commits.
   On release day deliberately test that implementation's release installation path too, preserving
   the other installation. A displayed version never establishes which commit is installed.
4. **Version numbers do not establish which repository line a build came from.** Python and Go
   have separate repositories and can display overlapping numbers. Establish the implementation,
   repository and installed artifact's source SHA, never infer them from the number.

> ⚠ **This rule has been broken repeatedly, by humans and agents alike, and it is always the same
> shape:** read `--version` (or a version key in `.kittify/metadata.yaml`, or a `pyproject.toml`),
> match it against a number seen somewhere else, and conclude something about the build or the line.
> The match is meaningless. **If you are about to state which build or which line is installed and
> your evidence is a version number, stop and go to §1.**

## 1. Establish what is installed — the only reliable identifier

The installer paths in this section identify **Python**. For Go use the binary/source/checksum
record in [the implementation guide](spec-kitty-implementations.md#identify-and-select-a-build).

`spec-kitty --version` prints an ASCII banner and a version string that does not pin a build. **It is
not evidence of anything and must never appear as the basis of a claim about the install.**

### 1a. First find the installer — the paths differ, and a machine may carry more than one

```bash
which -a spec-kitty && readlink -f "$(command -v spec-kitty)"
uv tool list 2>/dev/null | grep -i spec-kitty     # uv  — Office4 (Linux) uses this
pipx list --short 2>/dev/null | grep -i spec-kitty # pipx — the older Mac setup used this
```

⚠ **Do not assume one installer, and do not assume which one wins.** A machine can carry **both** a
`pipx` install and a shadowed `uv tool` install of a different version; one did until 2026-10-02
(`3.2.7` behind `4.0.0rc5`). `uv tool list` and `pipx list` each answer only for themselves, and
neither tells you which binary actually runs. **`readlink -f "$(command -v spec-kitty)"` is the one
that settles it**, because the realpath names the owning venv. Reading the wrong installer's receipt
yields a confident, wrong provenance.

A shadowed install is not harmless. Its receipt claims the **same** entry point, so any
`uv tool install --force` or `uv tool upgrade` can silently swap the active CLI back to its version.
An unpinned upgrade would pick PyPI's top non-prerelease version, which is a *downgrade* from a
prerelease build. Remove the one you are not using, but know what removal does:

⛔ **`uv tool uninstall spec-kitty-cli` deletes `~/.local/bin/spec-kitty` even when that path is
pipx's symlink.** Measured 2026-10-02: `Uninstalled 1 executable: spec-kitty`, after which the
symlink into the pipx venv was gone. Restore it with the same pinned command that installed the
current build (§3), for example `pipx install --force spec-kitty-cli==<version>`, then re-run the
`readlink` check above. The reverse is presumably also true (`pipx uninstall` with a uv install
behind it), but that is not measured.

⚠ **Do not assume pipx either.** This runbook was originally written on a pipx machine and every pipx
path in it is absent on a uv-only machine. An agent that cats a nonexistent pipx path, gets nothing, and falls back
to `--version` has just broken rule 2 *while following the runbook*. That is a documented cause of the
repeat failure, not a hypothetical.

| Installer | Provenance record |
|---|---|
| **uv** | `~/.local/share/uv/tools/spec-kitty-cli/uv-receipt.toml` **and** `~/.local/share/uv/tools/spec-kitty-cli/lib/python3.*/site-packages/spec_kitty_cli-*.dist-info/direct_url.json` |
| **pipx** | `~/.local/pipx/venvs/spec-kitty-cli/lib/python3.*/site-packages/spec_kitty_cli-*.dist-info/direct_url.json` |
| **uv on Windows** | `%APPDATA%\uv\tools\spec-kitty-cli\uv-receipt.toml` **and** `%APPDATA%\uv\tools\spec-kitty-cli\Lib\site-packages\spec_kitty_cli-*.dist-info\direct_url.json` |

⚠ **The uv paths above are Linux and macOS only.** On Windows the tool directory is
`%APPDATA%\uv\tools`, and the venv uses `Lib\site-packages`, with no `python3.*` level. Measured on
Office3, 2026-12-04. Every later `~/.local/share/uv/tools/...` path in this runbook maps the same way.

⚠ **On Windows, `readlink -f` on `spec-kitty.exe` names no venv.** The uv entry point there is a copy,
not a symlink, so the realpath is the `.exe` itself and does not settle which install runs. Read the
`install-path` of the entry point in `uv-receipt.toml` instead. Measured on Office3, 2026-12-15.

The uv receipt is the more useful of the two because it records the *requested* form verbatim:

```bash
cat ~/.local/share/uv/tools/spec-kitty-cli/uv-receipt.toml
```

### 1b. Three provenance cases, not two

The original two-case tree misclassified the case we actually use most. Read `direct_url.json`:

- **`vcs_info.commit_id` present** → installed **from git at that commit**. The commit id *is* the
  answer; cite it per §1c.
- **`url` is a `file://` path to a `.whl`** → installed from a **locally built wheel**. `direct_url.json`
  carries *no commit id at all*. This is the normal case when we build from a checkout, and it is the
  case with no signal in the artifact:
  ```json
  {"url":"file:///home/kgale/repos/EXPERIMENTAL-spec-kitty/dist/spec_kitty_cli-3.2.6-py3-none-any.whl","archive_info":{}}
  ```
  **Recover the SHA from the source checkout named in that path**, then confirm the wheel is not
  older than the checkout:
  ```bash
  CHECKOUT=/home/kgale/repos/EXPERIMENTAL-spec-kitty      # from the url above
  git -C "$CHECKOUT" rev-parse HEAD
  git -C "$CHECKOUT" log -1 --format='%ad %s' --date=iso
  git -C "$CHECKOUT" status --porcelain | head            # dirty tree => the SHA is a lower bound
  ls -l --time-style=full-iso "$CHECKOUT"/dist/*.whl      # wheel mtime vs the commit date
  ```
  ⚠ **A locally built wheel is a snapshot.** Pulling the checkout does **not** move the installed CLI;
  the two diverge silently. The checkout SHA is only the installed SHA if nothing was committed after
  the wheel was built — check the timestamps, and say so when you cite it.
- **No `direct_url.json` at all** → installed from the package index, i.e. a tagged artifact. Note
  which, because the upgrade command differs (§3). Per rule 3 this should only be true on release day.

### 1c. State it in the form that survives review

Never "we are on 3.2.6". Always the tuple — **line, SHA, how it got here**. Name the parts the way
upstream's Build Identity contract does — `open-kitty/spec-kitty#2771` proposes `version`,
`commit_sha` and `build_date` as its three MUST fields — so our citations and theirs stay comparable
rather than drifting into two vocabularies for one fact.

A locally built wheel, the case §1b covers:

> `spec-kitty-cli` from `spec-kitty/spec-kitty` @ `72c8a56d` (2026-09-02 17:08Z), locally built wheel
> installed via `uv tool` 2026-09-02 15:20; reports `3.2.6`.

An index install, which is what Office4 has carried since 2026-09-06:

> `spec-kitty-cli` `version` 3.2.6, `commit_sha` **unresolved**, installed from the package index via
> `uv tool` 2026-09-06 (`uv-receipt.toml` pins `==3.2.6`; no `direct_url.json`).

⚠ **Write "unresolved" — never omit the field, and never substitute a guess.** An index artifact
carries no commit id (§1b), so the SHA is genuinely unrecoverable from the install; that is a fact
about the artifact, not a gap in your work. Upstream calls this sentinel honesty. `--version` will
carry the revision itself once `open-kitty/spec-kitty#3907` merges, at which point §1 gets much
shorter — it is open and unmerged as of 2026-09-07, so it does not help yet.

When an unreleased build's number collides with a pending release, stamp the tuple somewhere durable
so the next session is not left guessing — on Office4 that is
`~/.local/share/spec-kitty-build-provenance.txt`.

## 2a. Resolve Python and Go separately

Use `open-kitty/spec-kitty` for Python and `spec-kitty/spec-kitty-redesign` for Go. The older
Python `Priivacy-ai`/`EXPERIMENTAL` names redirect; that historical convergence does not make
Go the same repository. Confirm the source SHA in the selected repository and distinguish a
missing commit from authentication/network errors. Compare commits only within that repository.
SaaS and planning retain their own trackers. See [the selection guide](spec-kitty-implementations.md).

## 2. Establish the target, and whether an upgrade is due

```bash
LINE=open-kitty/spec-kitty                  # Python; use spec-kitty/spec-kitty-redesign for Go
SK_TARGET_REF=main                        # use the upstream-designated Python maintenance ref after freeze

gh api "repos/$LINE/commits/$SK_TARGET_REF" \
  --jq '"\(.sha[0:9])  \(.commit.committer.date[0:16])  \(.commit.message | split("\n")[0])"'

gh api "repos/$LINE/compare/<installed-commit>...$SK_TARGET_REF" \
  --jq '"ahead_by=\(.ahead_by) status=\(.status)"'
```

`ahead_by > 0` → an upgrade is due, per rule 1. No further deliberation is needed.

Worth two minutes before proceeding: scan the delta for commits touching anything we have filed or are
holding, because a landed fix changes what we should re-verify afterwards.

```bash
gh api "repos/$LINE/compare/<installed-commit>...$SK_TARGET_REF" \
  --jq '.commits[] | "\(.sha[0:8]) \(.commit.message | split("\n")[0])"'
```

## 3. Install — the build path and the tag path are different commands

**Python commands below.** For Go retain the same commit-based policy but use
[the Go build and release instructions](spec-kitty-implementations.md#updates-and-release-path-tests).
For Python maintenance builds after the planned feature freeze, pin the selected maintenance
commit/release here instead of assuming `main` remains the maintenance branch.

**Build (a commit) — our normal case.** A plain `pipx upgrade` / `uv tool upgrade` here is the trap:
under PEP 440 a released `3.2.6` sorts **above** a `3.2.6rc2` build, so the tool reports us current and
exits successfully having done nothing. The pin plus `--force` is mandatory:

```bash
# uv (Office4):
uv tool install --force "spec-kitty-cli @ git+https://github.com/$LINE@<commit>"

# pipx (older Mac setup):
pipx install --force "spec-kitty-cli @ git+https://github.com/$LINE@<commit>"
```

**Local build from a checkout — also normal, and the case that loses its provenance.** Preferred when
the line moves hourly or the git install path is unavailable:

```bash
cd ~/repos/<checkout> && git pull && git rev-parse HEAD    # RECORD THIS — the wheel will not carry it
uv build --wheel
uv tool install --force --find-links dist "spec-kitty-cli==<version-from-pyproject>"
```

⚠ The resulting install records only a `file://` wheel path (§1b). **Write the SHA down at build time**
— afterwards it is recoverable only by inference from the checkout, and only if nothing has been
committed since.

**Tagged pre-release or release — only when a release is deliberately the target,** which per rule 3
means release day and the deliberate test of the release path:

```bash
uv tool install --force "spec-kitty-cli==<version>"     # exact == pin; pip honours a prerelease
pipx install --force spec-kitty-cli==<version>
```

⚠ **From `4.0.0rc9` the releases are on the open-kitty index, not PyPI.** The wheel is published on
GitHub Releases and on `https://open-kitty.github.io/spec-kitty/simple/`; PyPI does not carry
`4.0.0rc9` (it still lists the retired line's `4.1.5` and `4.2.0a1`). Point the installer at that index:

```bash
IDX=https://open-kitty.github.io/spec-kitty/simple/
uv tool install --force --index open-kitty=$IDX "spec-kitty-cli==<version>"     # uv (Office4, Office3)
pipx install --force --pip-args="--extra-index-url $IDX" "spec-kitty-cli==<version>"   # pipx (Mac)
```

⚠ **Do not use `pipx install --index-url $IDX --pip-args="--extra-index-url https://pypi.org/simple"`.**
On the Mac pipx resolves through its **uv backend** (`pipx environment` shows
`PIPX_RESOLVED_BACKEND=uv`), and uv ranks `--extra-index-url` *above* `--index-url`. It took the package
from PyPI first and failed with *"`spec-kitty-cli` was found on https://pypi.org/simple, but not at the
requested version"*. The failure was clean, and nothing changed. Putting the open-kitty index in the
extra-index slot works under both uv and pip, because PyPI has no candidate at that version. The CLI's
dependencies (`spec-kitty-events`, `spec-kitty-tracker`) still come from PyPI. Measured 2026-12-17.

**Provenance for an index wheel** (§1b's third case: no `direct_url.json`). Check that the uv receipt or
pipx metadata names `==<version>` and the open-kitty index. Then download the release wheel, check its
sha256 against the index href, the GitHub asset digest and `SHA256SUMS.txt`, and confirm that every
file hash in the wheel's `RECORD` matches the installed file. Comparing the installed `RECORD` itself
does not work, because the installer rewrites it. Cite the tag commit, which is the only commit id there is.

⚠ **There is no `--pre` flag on pipx** (1.16.6 parses it as an abbreviation of `--preinstall`). An exact
`==` pin is the working form. ⚠ And a *tag* is usually the wrong target: tags sort **below** the bare
version main builds report, so project metadata refuses the tag as a **downgrade** — and the tag can be
tens of commits behind main. Prefer the build path.

**Rollback** is the same build command with the previous commit. Record that commit *before* upgrading;
it is the only way back.

Then confirm the install actually moved, from the provenance record and **never** from `--version`:

```bash
# uv:
cat ~/.local/share/uv/tools/spec-kitty-cli/uv-receipt.toml
grep -o '"url":[[:space:]]*"[^"]*"\|"commit_id":[[:space:]]*"[^"]*"' ~/.local/share/uv/tools/spec-kitty-cli/lib/python3.*/site-packages/spec_kitty_cli-*.dist-info/direct_url.json

# pipx:
grep -o '"commit_id":[[:space:]]*"[^"]*"' ~/.local/pipx/venvs/spec-kitty-cli/lib/python3.*/site-packages/spec_kitty_cli-*.dist-info/direct_url.json
```

⚠ **A successful-looking `pipx`/`uv` run is not evidence the build changed.** Diff the commit id (or,
for a local wheel, the recorded SHA and the wheel mtime) before and after. This is the specific failure
the semver path produces.

⚠ **Keep `[[:space:]]*` in those patterns.** `direct_url.json` is written with no space after the
colon (`"commit_id":"1ee5f2d3…"`), so a pattern spelling it `": "` matches nothing and prints an empty
result. Empty output here does not read as a broken grep — it reads as *"no `commit_id`, therefore
installed from the package index"*, which is §1b's third case and the wrong answer for a git install.
Measured 2026-09-23 upgrading this Mac to `1ee5f2d32`.

⚠ **A pipx reinstall onto a newer Python leaves the old `python3.X` dist-info behind,** so the pipx
grep above matches two `direct_url.json` files and prints two `commit_id` values. The live one is under
the venv's own interpreter: `readlink ~/.local/pipx/venvs/spec-kitty-cli/bin/python` names the
`python3.X`, and only that `lib/python3.X/site-packages` counts. Measured on the Mac, 2026-12-15.

⚠ **`pipx install --force` does not clear it.** It reinstalls into the existing venv (`Installing to
existing venv 'spec-kitty-cli'`), so the stale `lib/python3.X/site-packages/spec_kitty_cli-*.dist-info`,
with its old `direct_url.json`, survives the upgrade. Any check that globs `python3.*` can read the stale
copy. Resolve the live interpreter first, then check only its `site-packages`. A wheel-file check pointed
at the stale directory reported 159 mismatches on a good install. Measured on the Mac, 2026-12-17.

⚠ **A source `.venv` shadows the tool install on `PATH`** when activated — in `~/repos/spec-kitty` and
`~/repos/EXPERIMENTAL-spec-kitty` alike, so a bare `spec-kitty` there may be a dev build off the
current branch. All of them report the same version string. On Office4 the `~/repos/spec-kitty/.venv`
editable install reports `3.2.6` from install-time metadata while its tree says something else — a
worked example of why the number is not evidence.

## 3a. After the build lands, `spec-kitty upgrade` alone is not enough

Measured on a 323-commit build-to-build upgrade where both builds self-reported the same version.

**Why.** `upgrade/registry.py` gates migrations on `from_v < target <= to_v`, and `target_version`
defaults to `__version__`. On a static prerelease pin **`from_v == to_v`, so the predicate is
unsatisfiable** — every version-ranged migration is skipped and the run truthfully reports "already up
to date". A migration stamped to the current version *with* a `detect()` still fires, so the real
behaviour is: **a migration survives only if its author remembered both.** Separately,
`repair_drift` defaults to `False` (`tool_surface/repair.py:498`; the `upgrade.py:470` hardcode cited below no longer exists on `f8fee580b`) — missing surfaces get created, drifted
ones are only reported, so on a moving pin every build-updated surface presents as a "local edit"
nobody made. (Still true on `d060cff9a`; `tool_surface/repair.py:285` states the rule explicitly —
"``interactive=True`` does NOT imply ``repair_drift=True``".)

⚠ **v1.9: the first half of that "Why" is history from `ef23380b7` on.** `registry.py:87`
`get_applicable()` now says *"The version window (`from_v < target <= to_v`) is RETIRED as the applied
authority"*. A migration is selected when the ledger does not record it as `success`, and it then
runs only if its own `detect()` agrees. A static prerelease pin therefore no longer hides migrations;
the opposite problem replaces it (§4b). The `repair_drift=False` half was not re-verified.

**So the sequence is two commands, not one:**

```bash
spec-kitty upgrade --yes                    # detect()-gated migrations + MISSING surfaces
spec-kitty doctor tool-surfaces --fix       # DRIFTED surfaces (i.e. the previous build's output)
```

⚠ **Step 2 is known-incomplete.** It reports `Repaired: N` while leaving managed doctrine skills
drifted. **Verify after running; do not trust the "Repaired" line.**

⚠ **v1.4 (2026-09-13): the "Repaired" line can be actively inverted.** On `3.2.6.1` → `4.0.0rc1` the
command printed a stale-file warning naming four user-global slash commands, then reported
`Repaired: 4 surface(s)` — and **those same four were still stale afterwards**. It repaired four
*other* surfaces. So the count is not merely optimistic; it can coincide numerically with the files it
did not fix, which reads as confirmation. **Re-list the version markers after running** (recipe in
"The command runbooks are NOT refreshed by an upgrade") and treat any correspondence between the
warning count and the repaired count as coincidence until proven otherwise.

⛔⛔ **`dist/spec-kitty-plugins/` is NOT stray output — do not delete it.** Three managed tool
surfaces live there:

```
dist/spec-kitty-plugins/claude_code_plugin/.claude-plugin/plugin.json
dist/spec-kitty-plugins/copilot_skill_package/plugin.json
dist/spec-kitty-plugins/vscode_extension/plugin.json
```

Deleting the directory moves `doctor tool-surfaces` from `missing: 0` to `missing: 3`; `--fix`
recreates them. **#2527 calls it a nuisance emission and earlier revisions of this runbook repeated
that framing** — acting on it broke those surfaces twice. Re-confirmed on build `d060cff9a`: the
audit reported `missing: 3` naming exactly those three paths, and `--fix` restored `missing: 0`.

⚠ **`--fix` does not always restore them.** With Claude and Codex both configured, it can exit 0
without recreating them (open-kitty/spec-kitty#6273). The fix holds on Linux and macOS, but not on
Windows as of 2026-11-17. The current symptom and workaround are in the
[register's defect row for open-kitty/spec-kitty#6273](../diagnostics/spec-kitty-issues.md#defects). Do not read
"`--fix` brings them back" as a guarantee.

⚠ **The audit's own count is only visible under `--json`.** The human output prints
`Tool Surfaces - issue(s) found` followed by two benign `info` notes, sets `ok: true`, and exits **0**
— while `summary.missing` is non-zero and the missing paths are never named. **Read the audit with
`--json`;** the terminal rendering will tell you nothing is wrong.

⚠ **`--fix` can repair MORE than `missing` reports** — 58 against 47, then 18 against 14, on two
earlier runs. The surplus is drifted-but-unreported surfaces, so **`drifted: 0` is not evidence a
surface is current.** (Not reproduced on `d060cff9a`, where `Repaired: 3` matched exactly 3 files by
git ground truth — but `drifted` was 0 there, so the conditions differed.)

⚠ **`--fix` also writes three zero-byte files literally named `<unsupported>`**, one per plugin
directory. The sentinel from the `claude.native_config.<unsupported>` finding becomes a filename.
Harmless but confusing; not yet filed.

⛔ **Run neither command with `$HOME` as the working directory — run them from inside a repo.**
`~/.kittify` is the CLI's *user-global state root* **and** `.kittify` is the project-root marker, so
`$HOME` self-qualifies as a project for anyone who has ever run the CLI. From there `upgrade` reports
`Current version: unknown`, plans all 55 migrations **from `0.2.0`**, writes `~/.gitignore` and
replaces `SKILL.md` files under `~/.claude/skills/`. Filed **#3652**. Use a repo that is already
current — the project-level action is then a no-op and only the global surfaces are written.

### ✅ The 444 write-bit deadlock is FIXED — the chmod pre-step is retired

`upgrade` used to write the generated agent command files mode `444` and then rewrite them without
restoring the write bit, deadlocking on its own previous output (`Errno 13`, ~30 files, exit 1).

**Filed #3651, fixed and landed** — commits `60869c1f` ("canonical read-only-safe generated-file
writer") and `29deb962` ("route the remaining 5 migrations through write_generated_file").

⚠ **"No deadlock occurred" is not by itself evidence** — on the first `d060cff9a` run all 182 files
were already `644`, so the read-only overwrite path was never entered. It was tested deliberately
afterwards: with 14 of the 15 files at mode `444`, deleting one forced a full resync that **rewrote
all 15** (verified by a shared mtime, not by the doctor's "healthy" line) with no `Errno 13` and
exit 0. **That** is the evidence the fix overwrites its own read-only output.

⛔ **Do not reinstate the `chmod u+w` pre-step.** It is no longer needed.

⚠ **But the CLI still EMITS `444`.** After a forced regeneration all 15 files in
`~/.claude-work/commands` were `-r--r--r--`. The writer became read-only-*safe* — able to overwrite
its own read-only output — it did not stop producing read-only files. Anything else that edits those
files in place still has to cope with the mode.

⚠ The explicit regenerating commands (`doctor skills --fix`, `doctor tool-surfaces --fix`; the `doctor command-files` handler is a read-only check, though startup sync may regenerate first, see §3a) cover only **9 of the 12** surfaces. `.codex/prompts`,
`.opencode/command` and `.roo/commands` are written *only* by the failing migration; measured
months-stale (April/April/June) with a retired naming scheme (`tasks_finalize` underscores, a
`checklist` command that no longer exists). **Back them up before deleting anything** — they will not
come back from those commands.

⚠ And `doctor command-files` printed **`Command Files: all files healthy` with ZERO files on disk.**
Verify by count and mtime; the "healthy" line establishes nothing.

### ⛔ The generated surfaces teach the wrong identification method — upstream, not fixable here

Verified 2026-09-02. Three spec-kitty-managed surfaces actively re-seed the failure §0 forbids, and
**none may be hand-edited** — they are regenerated from the CLI:

- **`~/.claude/commands/spec-kitty.{plan,specify,tasks,tasks-outline,tasks-packages,analyze,charter,research}.md`**
  carry a mandatory Startup Upgrade Check at L9/L14 that runs `spec-kitty upgrade --agent-check --json`
  — a **PyPI semver comparison**. It fires at the top of every mission command. On an off-line local
  wheel it will report current, or offer an "upgrade" onto a different repository line.
- **`spk-admin-upgrade/SKILL.md` L13** — the canonical upgrade skill's whole identification step reads
  *"Identify installed version and project version."* Version, never SHA, never line.
- **`spec-kitty-setup-doctor/SKILL.md` L36/L68** — uses `spec-kitty --version` as the orientation
  check and prescribes `pipx install spec-kitty-cli`, which would install the public PyPI line over a
  deliberately-pinned build.

Also generated, and a worked example of why the number is not evidence: on one box today
`<!-- spec-kitty-command-version: 3.2.6 -->` in the command files, `3.2.6rc3` in
`.kittify/metadata.yaml`, and `**Spec Kitty v3.2.6rc4**` in the generated `.claude/CLAUDE.md`
orientation block — **three disagreeing strings, none identifying.** The orientation staleness is
already Kent's upstream **#2265**.

⚠ **Note `~/.claude-work/commands` and `~/.claude-work/skills` are symlinks into `~/.claude/` on
Office4** — the two config trees are one tree here, so any "regenerate in both trees" guidance is a
no-op. Check with `readlink -f` rather than assuming.

**Until upstream changes these, the rule is: when a generated surface tells you to establish the
build from a version, ignore it and follow §1.** Worth an upstream issue; file it through
[the bug-reporting runbook](spec-kitty-bug-reporting.md) (dedup, intent check, then park the draft
for Kent's review; #1285).

#### Why the upgrade check is *correct for customers* and wrong for us — measured

⚠ **This is the reason to ignore it, not merely an assertion.** Salvaged 2026-09-02 from
`kg-automation/docs/runbooks/spec-kitty-init-in-existing-repo.md` §3.2a before that file was retired.

A `main` build's staleness is **invisible** to `spec-kitty upgrade`, because the check compares
version strings and `main` carries the *next* release's string long before that tag is cut — so the
checker sees `installed >= latest` and reports healthy. Observed 2026-08-21 on a build **51 commits
behind the `v3.2.6rc2` tag and 91 behind `main` HEAD**:

```json
"cli": { "installed_version": "3.2.6rc2", "latest_version": "3.2.5",
         "latest_source": "pypi", "is_outdated": false },
"pending_migrations": []
```

Two things make it structurally unusable for us. `latest_version` is PyPI's **stable** channel, which
never lists RCs — so the standard path would not have offered the RC even if it had noticed. And on a
git install `latest_version` can come back `null` with `latest_source: "none"`, i.e. no comparison was
attempted at all.

**Never trust `is_outdated`. Compare commits** (§2/§2a). The behaviour is right for a customer on a
released line and wrong for us precisely because we deliberately run ahead of the release (§0 rule 3).

#### The live payload — the whole failure in one JSON object

Measured 2026-09-02 on Office4, on a wheel built from `spec-kitty/spec-kitty` main
@ `72c8a56d`:

```json
{
  "action": "none",
  "installed_version": "3.2.6",
  "latest_version": "3.2.5",
  "latest_source": "pypi",
  "install_method": "uv-tool",
  "upgrade_command": "uv tool install --force spec-kitty-cli==3.2.5",
  "reason": "up_to_date"
}
```

Read it carefully — three separate things are wrong for us at once:

1. **`reason: up_to_date` on an unreleased build.** §0 rule 3, demonstrated rather than asserted.
2. ⛔ **`upgrade_command` is a downgrade onto the other line.** Acting on that prompt replaces the
   pinned EXPERIMENTAL build with the public PyPI `3.2.5` release — backwards *and* across lineages,
   silently. This is why muting the notice is **protective, not merely tidy**, and why
   `SPEC_KITTY_UPGRADE_AUTO` must never be set on our machines: it would act on this unattended.
3. `install_method: "uv-tool"` — **the CLI correctly detects uv.** Worth noting that the tool knew
   this while this runbook was still sending agents to pipx paths (fixed in §1a).

None of it is a bug for a customer on a released line. All of it is wrong for us.

**To silence the noise rather than fight it:**

```bash
export SPEC_KITTY_NO_UPGRADE_CHECK=1     # documented in `spec-kitty --help`
```

⚠ **Verified 2026-09-02 that this blocks nothing.** `spec-kitty upgrade --agent-check --json`
returns **byte-identical output** with and without it, and the variable appears in the source only in
`upgrade_notifier.maybe_emit_upgrade_notice` and `session_start` — never in the upgrade action path.
It suppresses the passive banner and nothing else, so the **release-day upgrade test (rule 3) is
unaffected.** It is set in `~/.bashrc` on Office4.

⛔ **Do not confuse it with three sibling knobs that do bite:** `SPEC_KITTY_UPGRADE_DISABLED`
(short-circuits at `cli/commands/upgrade.py:213` → `reason: "upgrade_disabled"`, and
`readiness/upgrade_ux.py:717` → `_inactive_outcome()`), `SPEC_KITTY_UPGRADE_AUTO` (would auto-run the
downgrade above), and `SPEC_KITTY_UPGRADE_NEVER_ASK`.

The generated command runbooks also accept a durable answer to their Startup Upgrade Check:
`spec-kitty upgrade --agent-choice never_ask --json`. Prefer these over editing generated surfaces,
which are overwritten on every regeneration.

### The command runbooks are NOT refreshed by an upgrade

Freshness is a **version-string compare** (`<!-- spec-kitty-command-version: X -->`), so between two
builds reporting the same version, drift is invisible **by construction** and
`ensure_global_agent_commands()` no-ops. `doctor command-files` will report "all files healthy" while
every file is from the old build. **Do not trust `doctor command-files` as a freshness gate.**

Confirmed in the installed source (`runtime/agent_commands.py`): `_VERSION_MARKER_PREFIX` at `:38`,
`_file_has_current_version_marker()` comparing the marker to `_get_cli_version()` at `:205`, and the
fast-path return at `:385`. Same version string in, no-op out.

⚑ **This is not a cosmetic staleness.** On the `8a03733e7` → `d060cff9a` upgrade (179 commits, both
self-reporting `3.2.6rc3`), forcing regeneration changed exactly one file — and changed it a lot:

| file | before | after | diff lines |
|---|---|---|---|
| `spec-kitty.specify.md` | 725 | 862 | 283 |
| the other 14 | — | — | **byte-identical** |

A 137-line rewrite of the specify runbook would have sat undelivered indefinitely. Measure the delta;
do not assume "probably unchanged".

**Force-regenerate after every CLI upgrade, in two phases. Classify BEFORE the upgrade.**

Do not select files by comparing the marker to the installed version: between two builds that report
the same version string that selects nothing (the case above). The marker also does not prove a file
is unmodified, since a hand-edited generated file keeps it. And after the upgrade the new CLI's render
differs from every stale file, so a post-upgrade comparison would call all of them hand-edited. Only
the **old** build, still installed, can tell "unmodified generated" from "hand-edited". A file with no
marker is user-authored: never touch it.

⚠ **Which command regenerates.** The `spec-kitty doctor command-files` **handler** only reads: it
reports health and writes nothing (`cli/commands/_command_surface_doctor.py:748-775` calls
`check_command_file_health` and prints). But CLI **startup** calls `ensure_global_agent_commands()`
for every invocation except `doctor skills` (`specify_cli/__init__.py:191-192`, test at `:279-287`),
so any other spec-kitty command, `doctor command-files` included, may regenerate missing or stale
files *before* it runs. That makes it neither a reliable freshness gate nor the documented
regenerator. The explicit one is `spec-kitty doctor skills --fix` (`_command_surface_doctor.py:182-194`,
called at `:231`; `doctor skills` skips the startup sync so its gap report is not hidden), or
`doctor tool-surfaces --fix` (`tool_surface/providers/slash_commands.py:332-339`). Both reach
`ensure_global_agent_commands()` (`runtime/agent_commands.py:967`), which writes only the missing or
stale files of the slash-command agents configured in the current project: run them **inside a
kittified project**. Regenerated files are created mode `0444` (`agent_commands.py:845`), which the
recipe accounts for. Check your own build's help (`spec-kitty doctor skills --help`).

```bash
CMD="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/commands"       # the ACTIVE config tree
BK=<backup-dir>
[ -z "$(ls -A "$BK" 2>/dev/null)" ] || { echo "$BK must be new or empty"; exit 1; }   # fresh state only
mkdir -p "$BK/aside"; cp -p "$CMD"/spec-kitty.*.md "$BK"/   # back up everything; reversible

# Phase A: before the upgrade, OLD CLI still installed.
# Run NO other spec-kitty command between the first mv and the restore check below:
# its startup sync could regenerate the aside files and blur the comparison.
: > "$BK/unmodified.list"; : > "$BK/handedited.list"
for f in $(grep -l "spec-kitty-command-version:" "$CMD"/spec-kitty.*.md); do mv "$f" "$BK/aside/"; done
spec-kitty doctor skills --fix                           # the OLD CLI regenerates what it generated
for f in "$BK"/aside/*.md; do n=$(basename "$f")
  if cmp -s "$f" "$CMD/$n"; then echo "$n" >> "$BK/unmodified.list"          # byte-identical: unmodified
  else diff -u "$CMD/$n" "$f" > "$BK/$n.handedit.diff"; echo "$n" >> "$BK/handedited.list"; fi
done
# restore the originals; regenerated files are mode 0444, so force and keep modes
for f in "$BK"/aside/*.md; do cp -pf "$f" "$CMD/$(basename "$f")"; done
for f in "$BK"/aside/*.md; do cmp -s "$f" "$CMD/$(basename "$f")" || { echo "RESTORE FAILED: $f"; exit 1; }; done
# the restore check must pass before you upgrade

# ... upgrade ...

# Phase B: after the upgrade, NEW CLI
for n in $(cat "$BK/unmodified.list"); do rm -f "$CMD/$n"; done   # delete ONLY the unmodified-generated files
spec-kitty doctor skills --fix                           # the NEW CLI regenerates them
diff -ru -x aside -x "*.list" -x "*.diff" "$BK" "$CMD" | diffstat 2>/dev/null || diff -rq -x aside -x "*.list" -x "*.diff" "$BK" "$CMD"   # delta, command files only
```

**Hand-edited files** (on `handedited.list`): move the file aside, regenerate it with the new CLI,
then re-apply your edits with `chmod u+w "$CMD/$n"; patch "$CMD/$n" < "$BK/$n.handedit.diff"` (`n` = the file name; the regenerated file is mode 0444). The
saved diff runs old render → your hand-edited file (`diff -u "$CMD/$n" "$f"` in Phase A), so it carries
only your changes and applies onto the new render. Report any hunk that does not apply instead of forcing
it, and never re-apply the stale file wholesale. A file that is on neither list was added or removed
between the phases: treat it as hand-edited.

⚠ **v1.4 correction (2026-09-13, measured on `3.2.6.1` → `4.0.0rc1`): the one-file recipe no longer
works.** This section previously said removing only `spec-kitty.plan.md` rewrote all 15, on the
strength of `_all_global_agent_commands_healthy()` failing for any single missing file and dropping
the whole set into the slow path. On this upgrade it rewrote **only the deleted file**; the other
three stale files kept their `3.2.6.1` markers. The old "back up and `rm` all 15" recipe is no longer
redundant — it is the one that works.

**The staleness is partial and not visible by mtime.** After `upgrade --yes` +
`doctor tool-surfaces --fix`, 11 of 15 files carried the new marker and 4 did not — `analyze`,
`plan`, `specify`, `tasks`. Those four are the **prompt-driven runbooks that carry the actual step
instructions**; every CLI-driven shim updated cleanly. So the files most likely to be left behind are
the ones whose staleness matters most. Check the marker per file:

```bash
cd "$CMD" && for f in spec-kitty.*.md; do
  printf '%-32s %s\n' "$f" "$(grep -ho 'spec-kitty-command-version: *[^ ]*' "$f" | head -1)"
done
```

**Measure the delta afterwards rather than assuming.** On this upgrade `spec-kitty.specify.md` went
864 → 864 lines with 6 changed lines — essentially just the marker. A previous upgrade rewrote 137
lines of the same file. Both outcomes are normal; only measurement distinguishes them.

`spec-kitty --version` does **not** trigger the sync (eager exit) — use a real subcommand. Verify by
mtime and line count, never by the doctor's "healthy".

⚠ **In an agent session, only the tree that session runs under can be refreshed.** The Claude Code
classifier blocks writes to `~/.claude/` from a work-account session (`CLAUDE_CONFIG_DIR` =
`~/.claude-work`), which is why the recipe above resolves the path from the environment rather than
hardcoding `~/.claude`. **The other account's copies stay stale until a session running under that
account regenerates them** — a personal-account session must repeat the recipe for `~/.claude`.
(The work account, `kent@spec-kitty.ai` with `~/.claude-work`, belongs to the company, which is being shut
down; this two-tree guidance is kept as a machine fact while those accounts still exist.)
Check both:

```bash
ls -lt ~/.claude/commands/spec-kitty.*.md ~/.claude-work/commands/spec-kitty.*.md | head
```

### Do not file any of this upstream

The build-aware upgrade path and both follow-up defects are **already Kent's own open issues** —
**#2617** (build-aware `upgrade --project`: apply newer builds within the same version), **#2265**
(`upgrade` does not refresh the generated `.claude/CLAUDE.md` orientation surface), and **#2527**
(`doctor tool-surfaces --fix` reports "repaired" but leaves doctrine skills drifted, emits untracked
`dist/`). #2617 is queued behind the stability release. Re-filing any of them is duplicate noise.

**Filed 2026-08-23 from the `8a03733e7` upgrade (#3651, #3652, #3653, #3654). Do not re-file
them.** Query each issue for its status. The workaround register
([`../diagnostics/spec-kitty-issues.md`](../diagnostics/spec-kitty-issues.md)) is the only place their workarounds live, so
do not keep a status table here. On 2026-11-17 only #3652 still had a row there. The `--yes`
behaviour that #3653 described is now by design, and it is covered in §4.

**Found on `d060cff9a` and NOT yet filed.** No doctor/tool-surface file appears in the delta
(`gh api compare 8a03733e7...d060cff9a --jq '.files[].filename'`), so there is **no evidence these
are regressions** — but a filename filter is not proof of pre-existence, since shared helpers,
templates, callers or packaging outside those paths could change the behaviour. Treat as
*probably pre-existing, not established*; confirm against the older build before saying so upstream:

- `doctor tool-surfaces` reports `ok: true` and exit 0 while `summary.missing` is non-zero, printing
  only benign `info` notes and never naming the missing paths.
- `--fix` writes zero-byte files literally named `<unsupported>`. Possibly adjacent to **#2527** but
  distinct — **dedupe before filing.**
- The command-file freshness blindness is a **facet of #2617**, so it is comment material on that
  issue, ⛔ **not a new filing.**

⚠ Two claims from that session were **withdrawn by the intent check rather than filed**, and should
not be resurrected without new evidence: the protected-branch auto-commit is designed and tested, and
"`--fix` destroys verdicts" is stale post-#3541. Before any "they forgot X" finding here, grep
upstream's own tests for X — half of what looked like oversights turned out to be decisions.

## 4. Per-repo project state — gates first, and they are hard stops

The CLI upgrade is global; project state is per repo and **branch-scoped**. For each repo:

```bash
cd ~/repos/<repo> && git worktree list && git status --porcelain && git branch --show-current
spec-kitty upgrade --project --dry-run < /dev/null
spec-kitty upgrade --project --yes < /dev/null
```

⛔⛔ **CORRECTED 2026-09-28 — `--yes` NOW OPTS INTO THE MISSION-STATE REPAIR. `< /dev/null` NO
LONGER DECLINES IT.** Measured on installed build `894f7cb9d` (898 commits past `619bd1137`):
`spec-kitty upgrade --project --yes < /dev/null` printed **`Mission-state repair complete
(updated=2, unchanged=114, errors=11)`** and rewrote a merged mission's `status.events.jsonl`
(376 insertions / 376 deletions). The CLI's own help now states it: *"`--yes` … **Also opts into
the mission-state repair sub-gate**"*, and `_finalizer_step_offer_repair` passes
`repair_opt_in=confirm`. **This is intentional upstream behaviour, not a regression** — the
retired row that called this form safe was verified on `d060cff9a` and is stale.

> **So the safe non-interactive form is `--project` WITHOUT `--yes`**, or `--yes` only when you
> have satisfied gate 1 below by taking the before/after mission-state hash. **Take the hash
> either way** — it is the only thing that detected the rewrite, and the damage was fully
> recoverable *because* the hash existed.

⚠ **`< /dev/null` still matters for stdin determinism**, and the text below remains true of the
build it was written against — but it no longer carries the auto-decline guarantee:
mission-state repair auto-decline (§5). Use it on every invocation, interactive or not.

Gates, all of which must pass before that repo is touched:

1. **No migration may touch mission state while a mission is open.** A migration applied mid-mission
   can permanently break that mission's accept/merge gates. An open mission worktree is the *signal*
   that this gate is live — it is not itself the thing being tested.

   **If a mission is open, the gate is satisfied in exactly one of two ways, and there is no third:**
   **(a)** wait for the mission to merge — always correct, and **mandatory** if the plan names
   `runtime_state_backfill` or anything under `kitty-specs/`; or **(b)** prove after the fact that
   mission state did not move, by the hash procedure below. ⛔ **Nothing else discharges it** — in
   particular a benign-looking dry-run does not, and neither does "the diff looked small".

   ⚠ **The dry-run is NOT the evidence.**
   §5 below establishes that a dry-run plan can under-report — one showed `pending_migrations: []`
   and the real run planned ~38. So a benign-looking plan is a reason to *attempt*, never a reason to
   *trust*. **The evidence that discharges the gate is a before/after hash of mission state**, taken
   around the real run:

   ```bash
   # BEFORE — capture, and keep it somewhere the upgrade cannot touch
   find kitty-specs -type f \( -name 'status.json' -o -name 'status.events.jsonl' \
        -o -name 'meta.json' \) | sort | xargs shasum > /tmp/mission-before.txt

   spec-kitty upgrade --project --dry-run < /dev/null   # attempt only if this looks benign
   spec-kitty upgrade --project --yes < /dev/null

   # AFTER — this diff is the gate. Non-empty means mission state moved.
   find kitty-specs -type f \( -name 'status.json' -o -name 'status.events.jsonl' \
        -o -name 'meta.json' \) | sort | xargs shasum > /tmp/mission-after.txt
   diff /tmp/mission-before.txt /tmp/mission-after.txt
   ```

   ⚠ **A repo with NO `kitty-specs/` directory is not a gap in this recipe — it is the empty case.**
   Measured 2026-09-29 on `metalbox`, which is kittified (`.kittify/` present) but has never run a
   mission: the `find` above exits **0** and produces a **zero-byte** file, so BEFORE and AFTER are
   both empty, the `diff` passes, and gate 1 is satisfied *vacuously* — there is no mission state to
   move. Running it there is the recipe applied to an empty set, not a substituted protocol.
   ⛔ **Do not create a `kitty-specs/` directory to make the output look normal.** An absent root is
   the correct state for such a repo. Keep the `2>/dev/null`: without it `find` writes to stderr,
   which reads like a failure and is not.

   Done once on `spec-kitty-qa` (`d060cff9a`) with a 6/6-done unmerged mission: all **45** files came
   back byte-identical and the mission still reported 6/6. ⛔ **Not a licence to skip the gate** —
   and if the plan names `runtime_state_backfill` or anything under `kitty-specs/`, do not attempt it
   at all: **wait for the mission to merge.** A hash proves damage *after the fact*; for a migration
   known to rewrite mission state that is too late.

   ⚠ **v1.9: "open" means live, and that is the repo owner's call, not the lane's.** A long-lived
   repo can carry dozens of missions whose WPs never reached a terminal lane because the workflow
   broke and was worked around (`kg-automation`: 49 missions, 44 stuck at `approved`, 4 `in_review`,
   1 `planned`, none live). Waiting for those to merge never ends. When the repo owner rules that such
   residue is not live work, gate 1 is satisfied by the §4b rehearsal plus the hash, not by waiting.
   Record the ruling and who made it. ⛔ Do not make that ruling yourself.
2. **Clean tree, including `kitty-specs/`.** Dirty `meta.json` residue makes mission-state repair refuse.
3. **On the integration branch, not a feature branch.** Kittify state is branch-scoped, so upgrading on
   a feature branch puts migration churn inside a PR under review.
4. **Never run `upgrade --project` in `~/repos/spec-kitty`.** It carries `.kittify/` only because it
   dogfoods; it is the product, not a consumer.
5. **Current with the remote — fetch, and do not upgrade a branch that is behind.** The upgrade
   rewrites tracked, generated files (`.kittify/command-skills-manifest.json`,
   `.kittify/agent_profiles_manifest.json`, `config.yaml`, `metadata.yaml`), and another checkout may
   already have pushed its own rewrite of the same files. Integrating afterwards means a merge
   conflict in those files, and resolving that by hand means hand-editing workflow-managed state.
   ```bash
   git fetch origin && git rev-list --count HEAD..origin/"$(git branch --show-current)"   # must be 0
   ```
   If it is non-zero, fast-forward first. Measured 2026-10-02: a project clone upgraded while one
   commit behind conflicted in both manifests on push. The clean recovery was to keep the local
   commit on a backup branch, `git reset --hard origin/<branch>`, and **re-run the upgrade** so the
   CLI regenerates the files, not to resolve the conflict by choosing whose hashes win.

⚠ **On a prerelease build, project state may be un-upgradeable — check before spending effort on the
gates.** A repo whose `.kittify/metadata.yaml` records a *release* version refuses a prerelease CLI:

```text
$ spec-kitty upgrade --project --dry-run
Error: Refusing to downgrade project metadata from 3.2.6 to 3.2.6rc2     # exit 1
```

PEP 440 orders `3.2.6rc2` **below** `3.2.6`, so the build we deliberately installed reads as a
downgrade. Nothing about the gates is involved. **Run the dry-run first** — it is cheap and it tells
you whether the per-repo work is even possible, before you clear worktrees or negotiate a waiver.
(This is also why the fleet drift detector is noise on a prerelease pin: it lists repos it then refuses.)

### A repo can be *stranded*, not merely behind — and the waiver is a re-stamp

> ⛔ **v1.9: HISTORICAL from `ef23380b7` on — do not re-stamp.** This section describes the retired
> version-window selector. On a ledger build the `metadata.yaml` `version:` stamp no longer decides
> which migrations run, so a re-stamp moves nothing. On a ledger build every migration a stranded repo
> never received is re-selected by `detect()` instead, which is §4b's subject. Kept because builds
> before `ef23380b7` still behave this way.

Worse than the refusal: a repo stamped **above every migration target that exists** can never be
reached by any build. `upgrade/registry.py:89` gates on `from_v < target <= to_v`, with a
`target == from_v` + `detect()` escape at `:92`. `spec-kitty-qa` sat at `3.2.6` while every migration
targeted `3.2.6rc1`, `3.2.6rc2` or `3.3.1` — the first two below its stamp, the third above `to_v` —
and **no migration is stamped exactly `3.2.6`**, so the `detect()` escape could not fire either.
Zero migrations were applicable, on any build. It had been that way, unnoticed, since the day it was
kittified.

⚠ **Say this precisely.** Such a repo is **not** "blocked from upgrading" — the CLI build is global
and it already runs the current one. Only the migration bookkeeping is stuck. Conflating the two
wastes everyone's time. Confirm with `direct_url.json` plus
`gh api …/compare/<sha>...main --jq .ahead_by`.

The waiver is to re-stamp `version:` in `.kittify/metadata.yaml` **downward**, to just below the
migrations you need. Choose the value deliberately:

| re-stamp to | reaches | pulls in |
|---|---|---|
| `3.2.6rc2` | the rc2-targeted migrations via the `detect()` branch | nothing else — **preferred** |
| `3.2.6rc1` | rc2 migrations via the normal range | ⛔ also `detect()`-evaluates `runtime_state_backfill` and `verdict_provenance_backfill` |

Verify with `--dry-run` before applying; the plan names exactly which migrations will run.

⚠ In agent sessions `.kittify/` is classifier-blocked for shell writes — a file-edit tool still works,
so this does not need to be handed to the operator, but the header does say `DO NOT EDIT MANUALLY`.
Back the file up first; it is tracked, so `git checkout --force -- .kittify` is the way back.

⚠ Read the exit code from the command, not from a pipeline. `cmd | sed; echo $?` reports `sed`'s
status — the refusal above exits **1**, but a naive check reads **0**.

Do the lowest-risk repo first as a rehearsal — it is the cheapest way to see whether this build's
migration machinery behaves before pointing it at one that has broken before.

## 4a. The fleet sweep — which repos need this at all

**Absorbed 2026-09-28 from `kg-automation/docs/runbooks/spec-kitty-per-repo-upgrade.md`
(kentonium3/kg-automation#599), which is now a pointer here.** It is in this file because it
restated the build-identity rule independently, and two statements of that rule drift.

**Run after any CLI bump, and periodically.**

1. **Discover the fleet live. Do not trust a static list.** The repos live on Kent's Mac under
   `~/repos`, and the set grows.
2. ⚠ **Check in-flight-mission safety for each candidate BEFORE upgrading.** A migration applied
   mid-mission can permanently break that mission's accept/merge gates.
   ```bash
   for repo in <candidate repos>; do
     d="$HOME/repos/$repo"
     echo "=== $repo ==="; (cd "$d" && git worktree list 2>/dev/null | grep -v "^$d ")
   done
   ```
   ⛔ **An open mission worktree is a signal, not the test.** The authoritative check is §4 gate 1:
   read mission state repo-wide and treat any non-terminal work package as an open mission.
   *(Measured 2026-09-28: `kg-automation` had five missions with non-terminal WPs and no open
   worktrees at all.)*
3. **Upgrade each safe repo** per §3 (build, by SHA) and §4 (project state, gates first).
4. **Re-confirm** with a dry-run per repo. **There is no fleet-wide exit code**, deliberately —
   the drift-check helper was **deleted 2026-09-02** because it compared **version strings**,
   which identify nothing, and produced whole-fleet false positives. ⛔ **Do not rebuild it on
   that basis.** A repo's `.kittify/metadata.yaml` stamp is **migration bookkeeping, not build
   identity** — see §1.

### Membership — a standing question, not a settled list

Which repos the routine should *act* on is undecided:

- **`spec-kitty` itself** — carries `.kittify/` only because it dogfoods. ⛔ **Never run
  `upgrade --project` on it**; it is the source, not a consumer.
- **Maintainer carve-out repos** (`spec-kitty-analyzer`) — dogfooded in place.
- **`teamspace-qa-scratch*`** — temporary QA tenants; probably excluded.

### The always-on trigger — surfaced, not built

`#599` asks for a mechanical trigger that surfaces drift without operator action. **Deliberately
not shipped**: the repos are on the Mac, so an office2 cron cannot see them. Candidate shapes are
a session-start hook, a launchd job, per-repo scheduled CI (would touch carve-out and source
repos), or a Felix automation with Mac reach. **Until decided, this sweep is operator-run.**

**Upstream fixes to watch:** `open-kitty/spec-kitty#2617` (build/SHA-aware version reporting) and
`#2771` (Build Identity contract). Until one lands, **there is nothing here to automate** — any
automation would have to compare the identifier §1 says is meaningless.

## 4b. The first upgrade onto a ledger build — once per repo

**Applies to the first `upgrade --project` on any build at or after `ef23380b7`** (upstream main
2026-10-17; first measured on `5068301dd`, which reports `4.0.0rc8`). After that one run the repo has
a ledger and later upgrades are ordinary. Measured once, in `kg-automation`. The other fleet repos
have not been through it yet, so treat the specifics as one data point.

**What happens.** `4.0.0rc8_backfill_migration_ledger` seeds `.kittify/migration-ledger.jsonl` from
`metadata.yaml` `migrations.applied`. Every migration **not** in that list is then re-selected and
gated only by its `detect()`. On a repo that was stamped past many migrations' targets, that is a
lot: the `kg-automation` dry-run planned **131 rows back to `0.2.0_specify_to_kittify`**, and 23
actually applied. Two classes:

- **Mission-state catch-up: correct, and the reason to do this rather than defer it.**
  `runtime_state_backfill` (117 of 130 missions still carried legacy runtime state),
  `verdict_provenance_backfill` (8 stranded verdicts in 2 missions) and `migrate_lifecycle_envelope`
  (33 legacy-shaped event logs) had **never run**; the old window had been hiding them. They append
  events and rewrite envelopes. **Lanes were unchanged in all 130 missions.** Each leaves a
  `status.events.jsonl.pre-migration.bak` beside the log it rewrote, and a mission with an empty
  orphan `status.json` gets it set aside as `status.json.orphan.bak.<ts>`.
- **Legacy surface migrations: where the damage is.** These were superseded by later migrations that
  *are* recorded, so the later one is skipped and the earlier one's effect comes back:
  - `3.0.2_restore_prompt_commands` recreates **per-project** command files
    (`.claude/commands/spec-kitty.*.md`, `.github/prompts/`, and in a clone `.agent/`,
    `.gemini/commands/`). `3.1.2_globalize_commands`, which removed them, is recorded and skipped. The
    restored set can include **retired commands** (`spec-kitty.checklist.md`), which Claude Code then
    offers as a live slash command.
  - `2.0.6_consistency_sweep` moves gitignored legacy copies under `.kittify/missions/` and
    `.kittify/scripts/` into **`.kittify/overrides/`**. It classifies them *customized, no shipped
    counterpart*. In `kg-automation`, 24 of the 47 sat at a path the package does ship
    (`missions/<m>/templates/*`, `missions/<m>/mission.yaml`), so they became **live tier-1
    overrides** (`runtime/resolver.py`, `overrides/missions/{mission}/{subdir}/{name}`).
    `2.0.7_fix_stale_overrides` will not clear them; it only removes overrides that *match* current
    defaults.
  - `0.4.8_gitignore_agents` adds the agent-directory block. With `auto_commit: false` the
    upgrade holds `.gitignore` for manual review.

**Procedure.**

1. **Dry-run and read the plan for `kitty-specs/`-touching migrations** (§4). Expect them on a
   long-lived repo. Their presence is the reason for steps 2–3, not a reason to abandon.
2. **Rehearse on a full copy, not a `git clone`.** `cp -Rp <repo> <scratch>/rehearsal`. A clone
   lacks gitignored local state, and that state produced *both* of the worst surprises above. A
   `git clone` rehearsal in `kg-automation` showed no overrides and no `checklist` command; the real
   repo had both.
3. **Snapshot lanes per mission before, and diff after.** Read the reduced `status.json` per mission
   (`CLAUDE.md` workflow rule 7), never by tail-reading the event log. Expect event counts to grow and
   lanes not to move. Any lane change is a stop: an unexpected lane change during an upgrade is a loss
of mission state, which is the material-loss case of the fault rule (#1285), not a fault to work
around.
4. **Upgrade until a pass writes nothing.** It is not convergent in one pass. In `kg-automation`
   run 2 applied `unify_charter_activation_promote_answers`, which run 1 had called "not needed", and
   run 3 was the first true no-op (applied 23 → 1 → 0). Verify the no-op with
   `find . -newer <marker>`, not from the banner.
5. **Clean up the residue, then commit.** Move it aside rather than deleting it, so it stays
   recoverable:
   - **per-project command surfaces:** move out. A further upgrade did not recreate them, and
     `doctor tool-surfaces` was unchanged without them.
   - **`.kittify/overrides/`:** if any of it came from this run, it is not a customization. In
     `kg-automation` the files were moved back to their original paths (exact inverse:
     `.kittify/overrides/<p>` → `.kittify/<p>`), and then removed outright. The reason is below.
   - **`.kittify/missions/<m>/` and `.kittify/scripts/`:** ⛔ **remove these legacy local copies.**
     `mission.py:_mission_path_by_name` prefers `.kittify/missions/<name>/` over the packaged mission
     whenever it holds a `mission.yaml`. Stale copies there mean the project **runs a stale mission
     definition**, and this was already true *before* the upgrade, invisibly, because the directory
     is gitignored. A freshly initialized project has neither directory. Back them up outside the
     repo first.
   - **the held `.gitignore` block:** accept it **verbatim**. It is exactly what `spec-kitty init`
     writes for every project (`GitignoreManager.protect_all_agents`), so declining it makes the repo
     an outlier. For paths the repo tracks on purpose under a newly ignored directory, add a comment
     naming them. Do not add `!` negations: git cannot re-include beneath an excluded directory without
     rewriting the block. Tracked files stay tracked; only *new* files there need `git add -f`.
   - **`*.pre-migration.bak`, `*.orphan.bak.*`, `.kittify/.backup-*/`:** move out, do not commit.
6. **Verify, then commit by explicit path.** Lanes unchanged; mission predicates now false; a
   further upgrade writes nothing; `doctor tool-surfaces --json` shows `drifted: 0`; the
   per-mission resolution check below names the package. Commit `.kittify/`, `kitty-specs/`, and the
   upgrade-generated root files (`.gitignore`, `.gitattributes`, `.claudeignore`, the orientation
   banners) by name, never with `git add -A`.

The checks behind step 5, read-only, run from the repo with the CLI's own interpreter:

```bash
PY="$(dirname "$(readlink -f "$(command -v spec-kitty)")")/python"
"$PY" -c '
from pathlib import Path
from specify_cli.mission import _mission_path_by_name
for m in ["software-dev","research","documentation","plan"]:
    print(m, _mission_path_by_name(m, Path(".kittify").resolve()))'   # must name the package
ls -d .kittify/overrides .kittify/missions .kittify/scripts 2>&1      # all three absent, normally
```

⚠ **Open with the product owner, not a defect to file as one.** Whether the ledger cutover should
mark every migration below the project's stamped version as applied, instead of re-checking them by
`detect()`, is a design question. The mission-state catch-up argues for re-checking; the legacy
surface damage argues against it.

## 5. Abort conditions — stop, do not iterate

Observed on a real upgrade of `spec-kitty-saas`, and the reason this section is not advisory:

- **A dry-run reporting zero pending migrations is not evidence of anything.** One reported
  `pending_migrations: []`, `state: compatible`, `decision: ALLOW` — then the real run planned ~38.
  ⚠ **v1.9: on a ledger build it also over-reports.** The dry-run does not simulate the ledger
  backfill, so it lists migrations the real run then skips as already recorded. It also misses some
  the real run applies. In `kg-automation` the dry-run's "applied" list named
  `normalize_mission_lifecycle`, `charter_pack_cutover` and several `2.1.x` skill fixes that the real
  run skipped, and omitted 6 that the real run applied. Read the plan as a forecast of *classes* (does
  it touch `kitty-specs/`?), not as a list.
- The real run applied 19 and failed **non-atomically** inside `runtime_state_backfill`.
- The failure **deleted `schema_version`** from `.kittify/metadata.yaml`, after which `upgrade` refused
  to run at all.

Therefore:

- **If `runtime_state_backfill` aborts: stop. Do not re-run `upgrade`.** Recover with
  `git checkout --force -- .kittify` — the auto-commit boundary is what makes that recoverable — confirm
  `schema_version` is present again, then decide whether to retry.
- **Do not hand-repair while tired.** Last time that consumed a full session.
- Any other unexpected behaviour → [the workflow-fault protocol](spec-kitty-workflow-fault-protocol.md):
  capture the evidence, diagnose while fresh, check the register and then upstream (open and
  closed), apply a **safe** workaround (one you work out yourself counts), record it, and park the
  upstream draft for Kent's review (#1285).

### ⛔ The `--yes` mission-state hazard is BACK — this section's old "FIXED" verdict is retired

> **Scope, added 2026-11-22.** The hazard below describes `4f74543de` and earlier. On
> `spec-kitty/spec-kitty` main `f8fee580b` it no longer applies: the TeamSpace gate is report-only
> (`cli/commands/_teamspace_mission_state_gate.py`; #6164 removed the hosted surface), and no
> `_finalizer_step_offer_repair` or `repair_opt_in` exists on that build. `doctor mission-state --fix`
> is still the only mission-state repair path (ADR 2026-10-07-1), so §4 gate 1 still applies to it.
> Check which build you are on before relying on either reading.

**§4's correction is the authority; read it first.** This section published a ✅ FIXED verdict and a
"Current safe form" recipe from 2026-09-07. **Both are retired as of 2026-09-28.** The history is
kept below because the *shape* of the reversal is the lesson: a fix was verified by running it, and
still did not hold.

**The history.** `--yes` used to auto-accept an offer to run `doctor mission-state --fix` with the
prompt never displayed, and the prompt defaulted to **yes** when it was shown. Filed **#3653**, and
genuinely fixed on build `d060cff9a` — three halves in
`cli/commands/_teamspace_mission_state_gate.py`: `:189` made `assume_yes` intentionally unread,
`:163` flipped the confirm default to **No**, and `:160` made non-TTY deny without aborting.

⛔ **It did not hold.** Measured 2026-09-28 on build `894f7cb9d`, re-confirmed 2026-09-29 on
`4f74543de`: `--yes` **opts into the mission-state repair**, and `< /dev/null` does not decline it.
The CLI's own help now says so — *"`--yes` … Also opts into the mission-state repair sub-gate
(NFR-003)"* — and `_finalizer_step_offer_repair` passes `repair_opt_in=confirm`. The `:189` row
above therefore describes a build we no longer run. **This is intentional upstream behaviour, not a
regression to file.**

⛔ **So the two commands this section used to publish as "Current safe form" are NOT safe.** Neither
`spec-kitty upgrade --project --yes < /dev/null` nor `spec-kitty upgrade --yes < /dev/null` declines
the repair any more. Do not copy them from here.

⚠ **And the obvious substitute is inert, not safe.** §4 names `--project` *without* `--yes` as the
safe non-interactive form. Measured 2026-09-29 on `4f74543de` in `local-agent-bus`: that form prints
`Apply 2 migration(s)? [Y/n]:` against closed stdin and exits `Upgrade cancelled.` — it applies
nothing. It is safe because it does nothing, which is a fine way to confirm a plan and no way to
perform an upgrade. **Do not read "it ran without touching mission state" as success there; check
whether it ran at all.**

**There is exactly one working non-interactive path, and it is gated:**

```bash
# 1. BEFORE — the hash is the gate; the dry-run is not (§4 gate 1)
find kitty-specs -type f \( -name 'status.json' -o -name 'status.events.jsonl' \
     -o -name 'meta.json' \) | sort | xargs shasum > /tmp/mission-before.txt

# 2. the plan must be benign, and must not name runtime_state_backfill or anything under kitty-specs/
spec-kitty upgrade --project --dry-run < /dev/null

# 3. apply — --yes is permissible ONLY because step 1 happened
spec-kitty upgrade --project --yes < /dev/null

# 4. AFTER — a non-empty diff means mission state moved
find kitty-specs -type f \( -name 'status.json' -o -name 'status.events.jsonl' \
     -o -name 'meta.json' \) | sort | xargs shasum > /tmp/mission-after.txt
diff /tmp/mission-before.txt /tmp/mission-after.txt
```

⚠ **Use the `--project` form in §4.** Bare `upgrade` also applies project migrations — it is what was
actually run across the fleet on `d060cff9a` — but `--project` is the one that matches this section's
subject and suppresses the unrelated CLI nag. Do not read a bare-`upgrade` transcript as evidence
that `--project` was exercised.

⚠ **§3a inherits this hazard and has not been reworded.** Its second step is still spelled
`spec-kitty upgrade --yes`. Either take the before/after hash there too, or run it from a repo whose
project state is already current so the project-level action is a no-op — which is what §3a intended
all along.

⛔ **Do not reinstate `{ printf 'y\n'; yes n; } | spec-kitty upgrade --project`.** Guessing prompt
counts was always its weakness, and it does not touch the flag-level opt-in that replaced the prompt.

⛔ **"The repair is unreachable from `upgrade` entirely" is retired as well.** This section asserted
it on the strength of `repair_opt_in` having no CLI flag at `upgrade.py:1103`. `--yes` reaches it.
The old text closed with *"it is not a fault to file"* — a judgement that rested on unreachability
and does not survive it. If the repair is genuinely wanted, `spec-kitty doctor mission-state --fix`
by hand is still the deliberate way to ask for it.

⚠ **The per-file drift prompt is a separate class**, and its behaviour is *unresolved* — do not
assume either way. On `8a03733e7` an interactive `upgrade` asked **29 times** on
`spec-kitty-analyzer` (`Drifted: … Overwrite? [y/N]`, `tool_surface/repair.py:144`), which
contradicts the `repair_drift=False` default (`tool_surface/repair.py:498`; the `upgrade.py:470`
hardcode it cites is gone on `f8fee580b`) that should have suppressed the prompt entirely. **That contradiction was never resolved**, and this run could not resolve it either:
every `d060cff9a` upgrade here ran non-TTY, so no prompt could appear regardless of the flag.

Until someone runs an interactive upgrade on a repo with drifted surfaces and reports what happens,
treat the prompt as *possible*. Handle drifted surfaces deliberately with
`doctor tool-surfaces --fix` rather than through the upgrade's prompts.

⚠ Whether the repair would have executed also depends on tree state: on one repo it refused itself
(`Refusing mission-state repair with dirty relevant paths`) because the upgrade had just dirtied
`kitty-specs/`. **A clean tree is what lets it run.** Do not read that refusal as evidence it is safe.

⚠ And a dry-run showing no mission-state step proves nothing — one showed none, then the real run
found a blocker and attempted repair. Same lesson as the pending-migrations count below.

### `upgrade` always commits — and where `auto_commit: true`, that is correct

`upgrade --project` creates a commit. Where the project sets `auto_commit: true` that is simply
correct behaviour — **do not cite #3654 for it.** #3654 (`upgrade` ignoring the `auto_commit`
**opt-out**) was filed against `8a03733e7` and **fixed** in `6ca5ab473`; it was not re-tested on
`d060cff9a` because every repo in the fleet has `auto_commit: true`, so the opt-out path was never
exercised. Re-verify against a repo with `auto_commit: false` before restating either way.

⚠ **v1.9: that premise was wrong — `kg-automation` is `auto_commit: false`.** On `5068301dd` its
upgrade made **no commit**, printed *"Changes were left uncommitted (auto_commit is disabled) — commit
them yourself"*, and also printed *"Skipped auto-commit of 1 file(s) held for manual review:
.gitignore"*. That second message names an auto-commit that cannot happen; it's cosmetic, not filed.
This is the first observation of the opt-out path. It is consistent with #3654 being fixed, but it
was one repo on one build, so call it *observed honoured once*, not *verified fixed*. Check
`auto_commit` per repo before assuming either behaviour.

On an integration branch that is PR-only at the hosting layer, relocate the commit afterwards —
this is a hosting-workflow choice, not a defect workaround:

```bash
git branch <topic> HEAD && git checkout <topic>
git branch -f main origin/main
git push -u origin <topic>
```

Safe because the guard only ever commits locally and never pushes.

⚠ **Do not call this a branch-protection violation.** The protected-branch commit is designed and
tested (`GuardCapability.UPGRADE_BOOKKEEPING`, `test_commit_guard.py:89`), and spec-kitty's
"protected branch" is its own local guard list, not a hosting provider's ruleset
(`core/commit_guard.py:82-83`).

### Expected-but-alarming behaviour — do not read these as failure

Measured and filed. ⚠ **Several now have fixes upstream — per-entry status is noted inline below; do
not read this list as "all still open".** None is retired *here* until re-verified under the
conditions that produced it. Recognise them so a successful upgrade is not mistaken for
a broken one, or vice versa:

- **`upgrade --project --yes` can exit 1 while succeeding** (#3392). No failure message, no completion
  banner — yet the version is stamped, `schema_version` intact, blockers cleared, and a follow-up
  dry-run reports up to date. **Judge by the stamped state, not the exit code.** A CI gate cannot tell
  this from a real failure, which is the defect.
  ✅ **A fix landed in `eb1ec072`** ("single finalizer + entry decomposition, exit derived once").
  **Not reproduced** across five repos on `d060cff9a` — every run exited 0 *with* a completion banner.
  Record that as not-reproduced, not as proof: none of those runs hit a failure path.
- **The auto-commit is incomplete** (comment on #2491). One run committed 188 files, then the
  mission-state phase ran *after* the commit and left **196** uncommitted — mostly `kitty-specs/`
  `status.events.jsonl` and `status.json`. **Where the mission-state phase runs, expect a dirty tree
  on success** and commit the residue separately — never folded into a feature PR.
  ⚠ **A fix landed in `6ca5ab473`** (finalizer seams + residuals), and on `d060cff9a`
  `spec-kitty-analyzer` finished completely clean. **That is not evidence either way:** the
  mission-state phase was *declined* on every run here, so the phase that produces the residue never
  executed. **Check the tree after any upgrade where the repair actually ran** — that is the only
  condition under which this entry applies, and nobody has tested it since the fix.
- **A migration gitignores paths it leaves tracked** (#3393): `.agents/skills/` and
  `.kittify/skills-manifest.json` get added to `.gitignore` while files under them are already tracked,
  and `.gitignore` is inert for tracked paths. The result rides into every future PR until the paths are
  untracked deliberately.
- **`.kittify/agent_profiles_manifest.json` embeds absolute pipx paths** in `source_path` (48 of them in
  one case). This is why untracked `.kittify/*manifest.json` files appear after an upgrade.
- **`doctor mission-state --audit` is blind to the corruption that blocks the upgrade** (comment on
  #3372): it reported `Errors: 0` for a mission whose duplicate `review_feedback` frontmatter key was
  what failed `runtime_state_backfill`'s verify. **The prescribed repair path cannot see the thing that
  stops the upgrade** — read the upgrade's own error, which does name mission, file, key and line.
  ⛔⛔ And never run `doctor mission-state --fix` **casually**: it destroyed 102 review verdicts in a
  sandbox while printing `errors=0`. `--audit` is safe.

  ⚠ **That premise is now partly stale — cite it accurately.** #3541 was closed 2026-08-19 with a
  code citation, not a bare close: `migration/mission_state.py:1879` preserves
  `"review_result": new_row.get("review_result")` (landed `bec7c25273`), with the reducer projecting
  it (#3543). A build after that fix should retain verdicts. What remains open, folded into epic
  #2624/#3549 at P1, is that **the repair's manifest still does not enumerate the fields it removed**,
  plus a clone re-anchor false-green. Keep declining it — but argue from the manifest residual, not
  from destruction that was fixed. (Not re-verified empirically here; and closed ≠ fixed in this org.)

### Fleet drift detection is unreliable while we are on a prerelease build

With an expected version of `3.2.6rc2` the detector reported **14/14 repos drifted**, including eleven
legitimately current at `3.2.6` and the `spec-kitty` source repo itself — and the tool then refuses
those anyway, because `3.2.6` → `3.2.6rc2` is a downgrade. Only genuinely-behind repos can move. Do not
treat a drift report as a work list on a prerelease pin.

⚠ Choose the rehearsal repo for what it can actually exercise. A scratch tenant with **zero missions**
cannot exercise `runtime_state_backfill` — the migration that has broken things twice.

### Known wedges worth recognising on sight

- **`synthesized_drg stale` blocking `implement`, which `charter synthesize` cannot heal.** Fix is
  re-stamping `bundle_content_hash` in `.kittify/charter/synthesis-manifest.yaml`. In agent sessions
  `.kittify/` is classifier-blocked, so **the operator runs it**.
- **`CHARTER_PACK_CONFIG_INVALID`** was cured once by merging the integration branch, not by `upgrade`.
- With `auto_commit: true`, resolve the working tree **before** running any mission.

### `Unresolved tool-surface drift` after the migrations applied: repair, don't delete

Measured 2026-10-02 on the `4.0.0rc5` release (`cc58393e0`), in two repos. `upgrade --project --yes`
applied its migrations, auto-committed, then printed `✗ Unresolved tool-surface drift in N file(s)`
and `Upgrade failed.` and exited 1. Every flagged file was gitignored generated output that nobody
had edited, under `.claude/agents/`, `.claude/skills/` or `.agents/skills/`. Each was byte-identical
to a hash an **earlier** commit of its tracked manifest had recorded
(`agent_profiles_manifest.json`, `skills-manifest.json`, `command-skills-manifest.json`). Another
checkout's upgrade had moved the hash, and the ignored files never travelled with it. Filed as
`open-kitty/spec-kitty#5574` and `#5575`; same class as `#702`.

**Why `--yes` cannot clear it.** `upgrade` grants no overwrite consent
(`specify_cli/cli/commands/upgrade.py:1063` at `cc58393e0`), and keeping a drifted managed file until
its exact path is authorized is a tested decision, not a bug (per `#5575`, which cites
`test_drift_policy.py:524-526`).
Do not read the exit 1 as the run having failed to migrate: the version is stamped and the commit
landed.

**The order, and it matters:**

1. Take the mission-state hash (§4 gate 1).
2. `spec-kitty doctor tool-surfaces --fix`. At rc5 it is the only place the CLI grants exact-path
   consent, and only for **agent profiles**
   (`specify_cli/tool_surface/providers/agent_profiles.py:479-484`; `#5575` asks for more). That clears `.claude/agents/`
   drift with nothing deleted.
3. Read `doctor tool-surfaces --json`. Whatever is still `managed-file-drift` (doctrine skills,
   command skills) has **no** consent route in rc5. `--fix` prints `Repaired: N` for the surfaces it
   *could* fix, exits 0, and leaves these drifted. Prove each one is generated: gitignored,
   untracked, and its sha256 equals either a hash some earlier commit of the manifest recorded for
   that path, or what the installed CLI renders for it (`#5574`'s case). Back up those files, remove only them, and re-run `--fix`, which regenerates them.
4. Re-run `upgrade --project --yes`. It must exit 0 with the hash gate identical.
5. Commit the manifest residue the repair wrote, separately from any feature work.

⛔ **Never remove a file you have not proven generated.** A hand edit is exactly what the consent
gate protects, and removing it is unrecoverable for a gitignored path. The earlier advice in this
programme, "delete the generated files", is right only after step 3's proof. For agent profiles it
was not needed in either measured repo.

⚠ **A no-op re-run can exit 1 while printing only `Project is already up to date!`**: the drift
error is printed on the first run and not on later ones (`open-kitty/spec-kitty#4925`). Read
`doctor tool-surfaces --json`, not the exit code, to see why.

⚠ **Read the dry-run's "Would preserve N paths requiring separate consent" as the forecast.** Under
`--yes` those paths fail the run. Do not read the plan's other fields as a prediction:
`--plan-json`'s `process_exit_code` is the plan command's **own** exit code, and `decision: ready`
means only that the assessment completed (upstream `docs/guides/how-to/installation/upgrade-project.md`:
*"`--plan-json` reports its process code directly in `process_exit_code`"*; the plan is
*"informational, not an apply token"*). The `consent_required` entries under `dispositions` are
the paths that will fail. An earlier wording of this paragraph read the two fields as a prediction,
and that draft would have filed a false bug.

## 6. Post-checks

```bash
# the build actually moved — provenance, never --version (§1)
cat ~/.local/share/uv/tools/spec-kitty-cli/uv-receipt.toml 2>/dev/null           # uv
grep -o '"url":[[:space:]]*"[^"]*"\|"commit_id":[[:space:]]*"[^"]*"' \
  ~/.local/share/uv/tools/spec-kitty-cli/lib/python3.*/site-packages/spec_kitty_cli-*.dist-info/direct_url.json 2>/dev/null
grep -o '"commit_id":[[:space:]]*"[^"]*"' \
  ~/.local/pipx/venvs/spec-kitty-cli/lib/python3.*/site-packages/spec_kitty_cli-*.dist-info/direct_url.json 2>/dev/null   # pipx
# ...and for a local-wheel install, the checkout SHA it was built from (§1b)

# each repo stamped — this is migration BOOKKEEPING, not the installed build.
# Do not read these numbers as identifying the CLI (§0 rule 2).
for r in spec-kitty-qa spec-kitty-saas; do
  printf "%-20s " "$r"; grep -E '^  version:' ~/repos/$r/.kittify/metadata.yaml | head -1
done

# command files regenerated — check both config trees IF they are really two trees.
# ⚠ On Office4 ~/.claude-work/commands and ~/.claude-work/skills are SYMLINKS into ~/.claude/,
#   so they cannot drift independently here. Verify before assuming: readlink -f ~/.claude-work/commands
for T in ~/.claude ~/.claude-work; do
  [ -d "$T/commands" ] || continue
  echo "--- $T"
  ls -lt "$T"/commands/spec-kitty.*.md | head -3        # mtimes must be from this upgrade
  wc -l "$T"/commands/spec-kitty.*.md | sort -n | tail -3
done
```

**Reading the shape check:** under 10 lines is a **CLI shim** — run the underlying CLI command
directly. Hundreds of lines is a **prompt runbook** — read it fresh and follow it. If that split has
moved, the auto-drive doctrine in `CLAUDE.md` needs updating with it.

Measured on `4f74543de` (2026-09-29): **7 shims** (`accept`, `consolidate`, `dashboard`,
`implement`, `review`, `status`, `tasks-finalize`) at 9 lines each, and **8 runbooks** (`specify`,
`plan`, `tasks`, `tasks-outline`, `tasks-packages`, `analyze`, `charter`, `research`) in the
hundreds. Total across the 15 went 3270 → 3407 (`d060cff9a`) → 3453.

Measured on the `4.0.0rc5` release (tag `cc58393e0`, 2026-10-02): **14 files.** `spec-kitty.dashboard.md`
is gone because the bundled dashboard was removed upstream (#5530, replaced by a mission-status read
API), and the `4.0.0rc5_retire_bundled_dashboard` project migration removes its per-repo surfaces. That
leaves **6 shims** (`accept`, `consolidate`, `implement`, `review`, `status`, `tasks-finalize`) and the
same 8 runbooks. A force-regeneration from `4f74543de` output, where every marker already read
`4.0.0rc5`, changed `plan`, `research`, `specify`, `tasks`, `tasks-outline` and `tasks-packages` by a
few lines each. That is the §3a same-version-string blindness again: delete and regenerate, then
measure.

⛔ **`merge` left this list — it is now `consolidate`.** On `4f74543de` `spec-kitty merge` is a stub
that always fails (*"[REMOVED] Renamed to `spec-kitty consolidate`"*), `spec-kitty.merge.md` is gone
and `spec-kitty.consolidate.md` replaced it. **The count did not move, which is exactly why a count
check would have missed this** — 7 shims before and 7 after. Compare the *set*, not the number. The
auto-drive doctrine in `~/.claude/CLAUDE.md` was corrected the same day; a session still holding the
older text will run a command that cannot succeed.

⚠ **The generated `AGENTS.md` orientation banner still describes the arc as "… review → merge"** on
this build, so the surface teaches the removed command. Do not read it as contradicting the above.

⚠ **Verify the two-tree loop is really two trees before trusting it.** On the Mac,
`~/.claude-work/commands` is a **symlink to `~/.claude/commands`** — the same as Office4 — so the
loop above inspects one directory twice and can never show drift between the hats.

⚠ **`spec-kitty status` is not a command** — the `spec-kitty.status.md` shim dispatches to
`spec-kitty agent tasks status --mission <handle>`. Do not read its absence from `--help` as a
regression.

**Cheap drift check:** diff the on-disk assets against the installed packs. That is how a "the runbooks
are the old build's output" worry was measured down to six comment-only path references — and how one
template was shown byte-identical across 323 commits, which made a held fault *stronger* rather than
stale.

Then **re-verify anything held against the old build.** A held fault re-tested on a superseded build is
worthless, and a landed fix silently retires findings we would otherwise file. Note the new SHA in the
session record so the next reader knows what "current" meant.

## 7. Where the other pieces live

- **Fleet drift detection** (detection only, never upgrades) and the per-repo fleet sweep live in
  `kg-automation`. ⚠ That runbook is **semver-shaped** — it mentions no pipx, no commit, no `--force` —
  and `spec-kitty-init-in-existing-repo.md` still prescribed `pipx upgrade spec-kitty-cli` when this was
  written, the path that silently no-ops on a build. **It needs a pointer to this file.** (This copy now
  lives in kg-automation, so that edit is made here; check whether it has been.)
- [The executed 2026-08-13 upgrade record](https://github.com/spec-kitty/spec-kitty-qa/blob/33139ed64e3595481e429b4fb87abbadfb0a9da3/docs/evidence/spec-kitty-upgrade-2026-08-13.md)
  is preserved at its last git revision; the `docs/evidence/` directory was removed in #368. Its
  failed dry-run, partial `runtime_state_backfill`, and lost `schema_version` seeded §5; its §8 records
  findings F-1 through F-6 and where they were filed. Read it as point-in-time evidence, never as an
  upgrade procedure.
