#!/usr/bin/env python3
"""Public release inventory checks; not a substitute for human review."""
from pathlib import Path
import configparser, csv, io, re, sys, zipfile, argparse
ROOT=Path(__file__).resolve().parent
ALLOWED={'.py','.md','.txt','.yml','.json','.html','.example'}
SKIP={'.git','__pycache__','.venv','venv','.pytest_cache'}
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--local-config',type=Path,help='Optional private config outside the repository to check for literal matches (values never printed)');a=ap.parse_args()
    secrets=[]
    if a.local_config:
        c=configparser.ConfigParser(interpolation=None)
        with a.local_config.open(encoding='utf-8-sig') as f:c.read_file(f)
        secrets=[v.encode() for sec in c.sections() for _,v in c.items(sec) if len(v)>=12]
    bad=[];count=0
    for p in sorted(ROOT.rglob('*')):
        rel=p.relative_to(ROOT)
        if any(x in SKIP for x in rel.parts):continue
        if p.is_symlink():bad.append((str(rel),'symlink'));continue
        if not p.is_file():continue
        count+=1
        if p.name=='radiofoundry_blank_schema.zip':
            try:
                with zipfile.ZipFile(p) as z:
                    assert z.testzip() is None
                    assert len(z.namelist())==6
                    for n in z.namelist():assert n.endswith('.csv') and len(list(csv.reader(io.StringIO(z.read(n).decode('utf-8-sig')))))==1
            except Exception:bad.append((str(rel),'invalid header-only schema'))
            continue
        if p.suffix not in ALLOWED and p.name not in ('LICENSE','.gitignore'):
            bad.append((str(rel),'unexpected file type'));continue
        if p.suffix=='.html' and p.name!='index.html':bad.append((str(rel),'generated HTML not allowed'))
        if p.suffix=='.json' and not p.name.endswith('.example.json'):bad.append((str(rel),'nonexample JSON not allowed'))
        b=p.read_bytes()
        if any(s in b for s in secrets):bad.append((str(rel),'private config match'))
        if re.search(rb'-----BEGIN (?:RSA |EC |ENCRYPTED )?PRIVATE KEY-----',b):bad.append((str(rel),'private key marker'))
    print(f'Checked {count} files; {len(bad)} findings; {len(secrets)} local config values checked')
    for p,reason in bad:print(p,reason)
    return bool(bad)
if __name__=='__main__':raise SystemExit(main())
