"""Judged-file set: current tree walk vs planned index enumeration, using the FULL admission
predicate (scope skip + the decision-document re-admission). cwd = repo root.
argv[1] (optional): write the walk-based (pre-change) reference list there."""
import ast, re, subprocess, sys
from pathlib import Path
src = Path('tooling/scripts/validate_docs.py').read_text(encoding='utf-8')
consts = {}
for node in ast.parse(src).body:
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if getattr(t, 'id', '') in ('SKIP_DIRS', 'DECISION_SCAN_EXCLUDE'):
                consts[t.id] = ast.literal_eval(node.value)
SKIP, DEX = consts['SKIP_DIRS'], consts['DECISION_SCAN_EXCLUDE']
ARTIFACT = {'.git', 'node_modules', '.venv', '.pytest_cache', 'temp', '.worktrees', '.codex-tmp-home', 'dist'}
SCOPE = SKIP - ARTIFACT
def is_decision(rel: Path) -> bool:
    if not rel.parts or rel.parts[0] != 'docs' or DEX & set(rel.parts):
        return False
    try:
        head = rel.read_text(encoding='utf-8', errors='ignore').split('\n---', 1)[0]
    except OSError:
        return False
    return re.search(r'^doc_type:\s*["\']?decision["\']?\s*$', head, re.M) is not None
def admitted(rel: Path, skip) -> bool:
    return not any(s in rel.parts for s in skip) or is_decision(rel)
walk = {p.as_posix() for p in Path('.').rglob('*.md') if admitted(p, SKIP)}
names = subprocess.run(['git', 'ls-files', '--cached', '-z', '--', '*.md'], capture_output=True, check=True).stdout.decode('utf-8').split('\0')
index = {n for n in names if n and Path(n).is_file() and admitted(Path(n), SCOPE)}
readmitted = sorted(p for p in walk if any(s in Path(p).parts for s in SKIP))
print(f"walk={len(walk)} index={len(index)} common={len(walk & index)} walk-only={sorted(walk-index)} index-only={sorted(index-walk)}")
print(f"decision re-admissions ({len(readmitted)}): {readmitted}")
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text('\n'.join(sorted(walk)) + '\n', encoding='utf-8', newline='\n')
    print(f"wrote {len(walk)} paths to {sys.argv[1]}")
