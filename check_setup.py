#!/usr/bin/env python3
"""Check or configure your locally supplied CPS2 archive material; never display values."""
import argparse
import getpass
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from cps2_local_material import config_path, local_material, parse_material
from cps2_dll_setup import read_default_material

GROUPS = {'xctb': ('XCTB_SEED_HEX',), 'ctb2': ('CTB2_KEY_HEX', 'CTB2_IV_HEX'),
          'dbn': ('CTB2_KEY_HEX', 'CTB2_IV_HEX'),
          'all': ('XCTB_SEED_HEX', 'CTB2_KEY_HEX', 'CTB2_IV_HEX')}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--format', choices=GROUPS, default='all')
    setup = p.add_mutually_exclusive_group()
    setup.add_argument('--configure', action='store_true', help='Prompt for local hex bytes; never overwrite existing config')
    setup.add_argument('--from-dll', type=Path, help='Read default archive material from the reviewed local CPS/RM DLL build')
    p.add_argument('--verify-archive', type=Path, action='append', default=[], help='With --from-dll, verify an archive before saving configuration; repeat for multiple files')
    args = p.parse_args()
    path = config_path()
    print('Configuration file:', path)
    if args.verify_archive and not args.from_dll:
        p.error('--verify-archive requires --from-dll')
    if args.configure or args.from_dll:
        repo = Path(__file__).resolve().parent
        if path.resolve().is_relative_to(repo):
            p.error('Keep local configuration outside the repository')
        if path.exists():
            p.error('Configuration already exists; retain or relocate it before creating a replacement')
        if args.from_dll:
            recovered = read_default_material(args.from_dll)
            values = {name: recovered[name] for name in GROUPS[args.format]}
            print('Supported local DLL verified; default format fields recovered (values hidden).')
            for archive in args.verify_archive:
                if archive.suffix.lower() not in ('.xctb', '.ctb2', '.dbn'):
                    p.error('Verification input must be XCTB, CTB2 or DBN')
                # Do not print decoder output, which may contain private radio information.
                env = dict(os.environ, **recovered)
                result = subprocess.run([sys.executable, str(repo / 'decode.py'), str(archive), '--verify-only'], env=env, capture_output=True)
                if result.returncode:
                    raise ValueError('Archive verification failed; configuration not saved')
                print('Archive verification passed: ' + archive.suffix.lower())
        else:
            if not sys.stdin.isatty():
                p.error('Configuration requires an interactive terminal; input will not be echoed')
            values = {}
            for name in GROUPS[args.format]:
                raw = parse_material(name, getpass.getpass(name + ' (local hex bytes): '))
                values[name] = raw.hex()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(values, f, indent=2)
            f.write('\n')
        print('Created private local configuration; no values displayed.')
    ok = importlib.util.find_spec('cryptography') is not None
    print('cryptography:', 'installed' if ok else 'missing (install requirements.txt)')
    for name in GROUPS[args.format]:
        try:
            value = local_material(name)
            print(name + ': present, valid hex and length' if name != 'XCTB_SEED_HEX' else name + ': present, nonempty valid hex')
            del value
        except ValueError as exc:
            print(name + ': not ready (' + str(exc) + ')')
            ok = False
    print('Configuration syntax check complete; archive verification is separate.')
    return 0 if ok else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        raise SystemExit('ERROR: ' + str(exc)) from None
