#!/usr/bin/env python3
"""One entry point for XCTB, CTB2, DBN, and already-decoded MatrixRadio XML."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('--outdir', type=Path)
    p.add_argument('--pretty', action='store_true')
    p.add_argument('--overwrite', action='store_true')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--inspect', action='store_true', help='Header only for XCTB/CTB2; decode/verify without writes for DBN')
    mode.add_argument('--verify-only', action='store_true')
    p.add_argument('--prompt-password', action='store_true', help='Enter your own password for user-protected XCTB')
    a = p.parse_args()
    ext = a.source.suffix.lower()
    if ext not in ('.xctb', '.ctb2', '.dbn', '.xml'):
        p.error('Expected .xctb, .ctb2, .dbn or MatrixRadio .xml')
    dbn = ext == '.dbn'
    if a.prompt_password and ext != '.xctb':
        p.error('--prompt-password applies only to XCTB')
    script = 'decode_radio_management_dbn.py' if dbn else 'decode_cps2_embedded_xml.py'
    cmd = [sys.executable, str(ROOT / 'tools/xctb' / script), str(a.source)]
    if a.outdir:
        if dbn and not (a.inspect or a.verify_only):
            a.outdir.mkdir(parents=True, exist_ok=True)
        cmd.extend(['--output-dir' if dbn else '--outdir', str(a.outdir)])
    if a.pretty: cmd.append('--pretty')
    if a.overwrite: cmd.append('--overwrite')
    if a.inspect: cmd.append('--inspect')
    if a.verify_only: cmd.append('--inspect' if dbn else '--verify-only')
    if a.prompt_password: cmd.append('--prompt-password')
    return subprocess.call(cmd)


if __name__ == '__main__':
    raise SystemExit(main())
