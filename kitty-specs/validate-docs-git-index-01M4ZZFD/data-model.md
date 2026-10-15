# Data Model: Validate docs from the git index

No persistent data. The entities are the sets the validator reasons about.

## Entities

### TrackedMarkdownFile
- **What**: a root-relative path to a `.md` file that is in the git index (committed or staged) and exists in the working tree.
- **Source**: the shared lister (`repo_files`), from `git ls-files --cached -z -- '*.md'`.
- **Invariants**: paths are `/`-separated as git prints them and are joined to the repository root before use. Index entries whose working file is missing are dropped (nothing to read).

### ScopeExclusion
- **What**: a directory name whose tracked contents are deliberately not frontmatter-validated (policy, C-001).
- **Values**: the 16 names in `research.md` §R-2, unchanged.
- **Rule**: a TrackedMarkdownFile with any path segment in this set is not judged, unless the decision-document special case re-admits it (unchanged).

### JudgedFile
- **What**: a TrackedMarkdownFile that is not excluded by ScopeExclusion, or is re-admitted by the decision-document special case.
- **Invariant (FR-004)**: on a clean checkout, the set of JudgedFiles equals the set the tree walk judged before the change (137 files on 2026-10-15, frozen in `research/baseline-judged-files.txt`).

## Validation outcome (state)

| Outcome | Exit | When |
|---|---|---|
| OK | 0 | Listing succeeded; no blocking findings |
| Findings | 1 | Listing succeeded; at least one blocking finding |
| Cannot enumerate | 2 | Listing failed (git missing or erroring, empty result, an undecodable name, not a work tree), or the judged set is empty after the existence filter and scope. Reached before any OK output. |

Exit 2 also remains the code for the validator's existing fatal configuration errors (invalid policy or taxonomy files).
