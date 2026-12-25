#!/usr/bin/env python3
"""Basic release allowlist and credential-pattern check; not a DLP guarantee."""
from pathlib import Path
import re,sys
ROOT=Path(__file__).resolve().parents[1]
EXT={'.py','.md','.txt','.yml'}
ROOT_FILES={'.gitignore','LICENSE'}
SKIP={'.git','__pycache__','.venv','venv','.pytest_cache'}
PATTERNS=[r'-----BEGIN (?:RSA |EC |ENCRYPTED )?PRIVATE KEY-----',r'(?im)^\s*(?:signing_key|signing_password|api_key|password)\s*=\s*[A-Za-z0-9+/]{16,}={0,2}\s*$']
def check(root=ROOT):
    problems=[]; total=0
    for p in sorted(root.rglob('*')):
        rel=p.relative_to(root)
        if any(x in SKIP for x in rel.parts): continue
        if p.is_symlink(): problems.append(f'{rel}: symlink');continue
        if not p.is_file():continue
        total+=1
        if p.suffix not in EXT and str(rel) not in ROOT_FILES:
            problems.append(f'{rel}: disallowed file type');continue
        try: s=p.read_text(encoding='utf-8')
        except (UnicodeError,OSError):problems.append(f'{rel}: unreadable text');continue
        if any(re.search(rx,s) for rx in PATTERNS):problems.append(f'{rel}: credential pattern')
    return total,problems
if __name__=='__main__':
    n,problems=check();print(f'Checked {n} text files; {len(problems)} findings')
    for p in problems: print(p)
    sys.exit(bool(problems))
