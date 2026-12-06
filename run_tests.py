#!/usr/bin/env python3
"""Run each independent bundled test suite without mixing module paths."""
import os,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent
failed=[]
for d in [root/'tests', *sorted(root.glob('tools/**/tests'))]:
    if not list(d.glob('test*.py')): continue
    print(f'\n=== {d.relative_to(root)} ===',flush=True)
    # Only disposable synthetic material in test subprocesses; never read real keys.
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1', XCTB_SEED_HEX=os.urandom(12).hex(), CTB2_KEY_HEX=os.urandom(8).hex(), CTB2_IV_HEX=os.urandom(8).hex())
    ret=subprocess.call([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=d.parent,env=env)
    if ret: failed.append(str(d.relative_to(root)))
print('Failed suites:',failed)
raise SystemExit(bool(failed))
