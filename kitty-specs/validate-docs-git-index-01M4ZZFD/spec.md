# Mission Specification: Validate docs from the git index

**Mission Branch**: `fix/validate-docs-git-index`
**Created**: 2026-10-15
**Status**: Draft
**Input**: kentonium3/kg-automation#963. The docs validator should decide which Markdown files to check from the files git tracks, instead of a hand-kept list of directory names to skip (the treatment the link checker already received; see #959). The issue body is the spec input. This mission is deliberately run on office3 (Windows 11, Git for Windows defaults, `core.autocrlf=true`) to exercise the spec-kitty workflow on Windows.

## Intent Summary (confirmed 2026-10-15)

- **Primary actors:** anyone committing in kg-automation (Kent, an agent session, or spec-kitty's own internal commits), and the Docs CI run.
- **Trigger:** the pre-commit hook or Docs CI runs the docs validator.
- **Outcome:** the frontmatter check judges exactly the Markdown files git tracks, minus the directories deliberately kept out of validation. An untracked or gitignored directory, whatever it is called, can never change the verdict.
- **Rule that always holds:** the deliberate scope exclusions are preserved exactly. If the list of tracked files cannot be read, or comes back empty, the validator fails loudly and never reports OK on an empty check.
- **Main exception:** run outside a git checkout, the validator fails with a clear message.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A stray generated directory cannot block commits (Priority: P1)

A contributor works on a machine where a tool has written a directory of generated Markdown that git ignores, as spec-kitty did with `dist/` on 2026-09-06. They commit an unrelated change. The docs gate judges only tracked documents, so the commit goes through. Today the gate fails with hundreds of "missing front-matter" findings against files that can never be committed, and blocks every commit until someone hand-edits the skip list.

**Why this priority**: this is the outage the mission exists to prevent; it has already happened once and blocked the whole repository.

**Independent Test**: add a gitignored directory with frontmatter-less Markdown and run the validator. It fails before the change and passes after.

**Acceptance Scenarios**:

1. **Given** a checkout with a gitignored directory containing Markdown that has no frontmatter, **When** the validator runs, **Then** it reports no findings for those files and its verdict is the same as without the directory.
2. **Given** a checkout with an untracked, not-ignored Markdown file that has no frontmatter, **When** the validator runs, **Then** the file is not judged (it is not part of what can be committed until it is staged).
3. **Given** a staged new Markdown file with no frontmatter in an in-scope directory, **When** the validator runs, **Then** it is reported.

---

### User Story 2 - Deliberate exclusions keep working (Priority: P1)

The repository deliberately keeps some tracked content out of frontmatter validation, such as mission artifacts, archives, agent configuration, scripts and tests. After the change, those stay excluded exactly as before, and everything that was judged before is still judged.

**Why this priority**: losing an exclusion would turn the gate red on content it was never meant to check. Losing an inclusion would let real frontmatter errors through silently. Either is a regression.

**Independent Test**: compare the set of files judged on a clean checkout before and after the change, and check a tracked bad-frontmatter file both inside and outside an excluded directory.

**Acceptance Scenarios**:

1. **Given** a clean checkout, **When** the validator runs before and after the change, **Then** the set of files it judges is identical.
2. **Given** a tracked Markdown file with bad frontmatter under an in-scope directory, **When** the validator runs, **Then** it is reported, and the same file under an excluded directory is not.

---

### User Story 3 - The gate fails loudly, never silently (Priority: P2)

If the validator cannot get the list of tracked files, because git is unavailable, the command fails, or the list comes back empty inside a checkout, it stops with a clear message and a failing exit status. It never reports "OK" after checking nothing.

**Why this priority**: a gate that silently checks zero files is worse than no gate, because it looks green.

**Independent Test**: simulate a failed and an empty file-list read and confirm a non-zero exit with a message.

**Acceptance Scenarios**:

1. **Given** the tracked-file list cannot be read, **When** the validator runs, **Then** it exits non-zero with a message that names the cause.
2. **Given** the tracked-file list comes back empty inside a checkout, or every listed file is missing from the working tree or excluded by scope, **When** the validator runs, **Then** it exits non-zero rather than reporting OK.
3. **Given** the validator is run outside any git checkout, **When** it runs, **Then** it exits non-zero with a clear message.

---

### Edge Cases

- A Markdown filename with spaces or non-ASCII characters is listed and judged correctly.
- Paths from git use `/` separators on every platform, including Windows, and must still match excluded directory names correctly.
- Working files checked out with CRLF line endings (Windows default) are judged the same as LF ones.
- A linked worktree (a spec-kitty lane) judges its own tracked files.
- A decision document in an otherwise-skipped category stays covered by its existing special case.
- A sparse checkout, where tracked files are absent from the working tree: absent files cannot be read and are not judged. If that leaves nothing to judge, the validator fails rather than reporting OK.
- Submodule contents are not judged; the repository has no submodules today, and the parent index lists a submodule only as a single entry.
- The secret-scan-only `--staged` mode behaves exactly as today, including in a checkout with no tracked Markdown.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Judge only tracked Markdown | As a contributor, I want the frontmatter check to judge only Markdown files in the git index (including staged files) so that machine-local files never affect the verdict. | High | Open | [build] | no |
| FR-002 | Untracked and ignored directories are invisible | As a contributor, I want a gitignored or untracked directory of frontmatter-less Markdown to leave the result unchanged so that a generated directory cannot block commits; proved by a test that fails before the change and passes after. | High | Open | [build] | no |
| FR-003 | Fail closed on an unreadable or empty file list | As a contributor, I want the validator to exit non-zero with a message when the tracked-file list cannot be read, is empty, contains a name it cannot decode, or leaves zero files to judge after scope is applied, so that the gate never reports OK on an empty check. | High | Open | [build] | no |
| FR-004 | Deliberate exclusions preserved | As the maintainer, I want the set of files judged on a clean checkout to be identical before and after the change, so that no exclusion or inclusion is lost. | High | Open | [ratchet] | yes — paired with a same-fixture positive control: a tracked bad-frontmatter file in scope is reported and the same file under an excluded directory is not |
| FR-005 | Two lists, two jobs | As the maintainer, I want the untracked-artifact directory names (including `dist`) removed from the frontmatter check's skip set, and the deliberate exclusions kept as a separately named set, so that the policy is visible and the drifting half is gone. | Medium | Open | [build] | no |
| FR-006 | Secret scan unchanged | As the maintainer, I want the secret scan's behaviour unchanged, so that this mission cannot narrow what it catches. | Medium | Open | [ratchet] | yes — paired with an existing secret-scan test as the positive control |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Cross-platform | The validator and its tests pass on Windows 11 with Git for Windows defaults (`core.autocrlf=true`) and on Linux CI: 100% of the tooling tests pass on both. | Portability | High | Open |
| NFR-002 | Gate speed | The full pre-commit doc gate completes in under 5 seconds on office3 (about 2.3 s measured on 2026-10-14). | Performance | Medium | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Scope policy unchanged | Which tracked directories are in scope for frontmatter validation does not change. | Business | High | Open |
| C-002 | Secret scan out of scope | The secret scan keeps its own separate directory walk; whether it should also use the tracked-file list is a separate decision. | Technical | High | Open |
| C-003 | Tooling only | Repository tooling only: nothing is deployed to office2, and it touches no audited surface, so no rebaseline is required. | Technical | Medium | Open |
| C-004 | No third copy | The tracked-file listing logic shared with the link checker must not be duplicated a third time. | Technical | Medium | Open |

### Key Entities

- **Tracked Markdown file**: a `.md` file present in the git index (committed or staged) of the checkout being validated.
- **Deliberate scope exclusion**: a tracked directory the repository intentionally keeps out of frontmatter validation (policy).
- **Untracked artifact directory**: a directory present on one machine but not tracked by git, such as a virtual environment or generated tool output.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Adding any gitignored directory of frontmatter-less Markdown changes the validator's verdict in 0 cases (it changed it in 1 known case before: `dist/`, about 700 findings). — [build] · no-op passable: no
- **SC-002**: On a clean checkout the set of files judged is identical before and after the change: 0 files added and 0 removed. — [ratchet] · no-op passable: yes — paired with the in-scope and excluded-directory positive control from FR-004
- **SC-003**: In 100% of simulated failures (unreadable list, empty list, no checkout), the validator exits non-zero with a message. — [build] · no-op passable: no
- **SC-004**: The skip set used by the frontmatter check contains 0 untracked-artifact names, including `dist`. — [build] · no-op passable: no

## Assumptions

- `git` is available wherever the validator runs (the pre-commit hook, Docs CI and agent sessions); the link checker already depends on this.
- Only staged and committed files can be committed, so judging the git index is the right scope for a pre-commit gate. An unstaged new file is judged once it is staged.
- The pre-commit hook fix for Windows (`476977b0`; see #1075) is in place, so the gate actually runs on office3 and in lane worktrees cut from this mission's base.

## Out of Scope

- The secret scan's directory walk (C-002).
- Changing which tracked directories are in scope (C-001).
- The link checker's behaviour, beyond sharing its file-listing logic.
- The pre-commit hook itself (fixed separately; see #1075).
