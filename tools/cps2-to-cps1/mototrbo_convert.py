#!/usr/bin/env python3
"""One-command offline CPS2 to CPS1 donor migration (v1.2).
Native Python archive handling using an existing local configuration.
No external Windows executable, credential extraction, or radio connection.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from cps1_archive import ArchiveBackend
from lxml.etree import XMLSyntaxError

HERE = Path(__file__).resolve().parent

def digest(p: Path) -> str:
    with p.open('rb') as f:
        h = hashlib.sha256()
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
        return h.hexdigest()

def check_file(p: Path, label: str) -> Path:
    p = p.expanduser().resolve()
    if not p.is_file() or not p.stat().st_size:
        raise ValueError(f'{label} is missing or empty: {p}')
    return p

def inspect_archive(path: Path) -> dict:
    raw = path.read_bytes()
    root = ET.fromstring(raw)
    radio = root.find('RADIO')
    if root.tag != 'ARCHIVE' or root.get('TYPE') != 'GEMSTONE' or radio is None:
        raise ValueError('Expected CPS1 GEMSTONE ARCHIVE/RADIO container')
    if radio.get('VERSION') != '1' or radio.get('ENCODING') != 'Base64':
        raise ValueError('Unexpected RADIO version or encoding')
    payload = base64.b64decode(''.join((radio.text or '').split()), validate=True)
    if not payload or len(payload) % 16:
        raise ValueError('Empty or unaligned archive payload')
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
            'payload_bytes': len(payload), 'payload_sha256': hashlib.sha256(payload).hexdigest(),
            'ends_at_archive_tag': raw.endswith(b'</ARCHIVE>')}

def normalize_eof(path: Path) -> dict:
    before = inspect_archive(path)
    raw = path.read_bytes()
    fixed = raw.rstrip(b'\r\n')
    if not fixed.endswith(b'</ARCHIVE>'):
        raise ValueError('Unexpected bytes after closing ARCHIVE tag; refusing to rewrite')
    if fixed != raw:
        path.write_bytes(fixed)
    after = inspect_archive(path)
    if before['payload_sha256'] != after['payload_sha256'] or not after['ends_at_archive_tag']:
        raise ValueError('Archive payload or EOF validation failed')
    after['trailing_newline_bytes_removed'] = len(raw) - len(fixed)
    return after

def equal_xml(a: Path, b: Path) -> bool:
    """Compare complete XML trees, allowing pretty-print whitespace only."""
    def norm(s):
        return '' if s is None or not s.strip() else s
    stack = [(ET.parse(a).getroot(), ET.parse(b).getroot())]
    while stack:
        x, y = stack.pop()
        if (x.tag != y.tag or x.attrib != y.attrib or len(x) != len(y)
            or norm(x.text) != norm(y.text) or norm(x.tail) != norm(y.tail)):
            return False
        stack.extend(zip(x, y))
    return True

def migrate(args):
    source = check_file(args.source, 'Source')
    donor = check_file(args.donor, 'Donor')
    if source == donor:
        raise ValueError('Source and donor must be different files')
    if source.suffix.lower() not in ('.xctb', '.ctb2', '.xml') or donor.suffix.lower() not in ('.ctb', '.xml'):
        raise ValueError('Source must be XCTB, CTB2, MatrixRadio or DBNode XML; donor must be CTB or LTD_CODEPLUG XML')
    out = args.outdir.expanduser().resolve()
    if out.exists():
        raise ValueError(f'Output directory already exists: {out}; choose a new directory')
    need_backend = donor.suffix.lower() == '.ctb' or not args.xml_only
    backend = None
    if not args.xml_only and donor.suffix.lower() != '.ctb':
        raise ValueError('Full CTB output requires the original signed donor CTB, not a decoded donor XML. XML donor remains supported in --xml-only mode.')
    if need_backend:
        cfg = check_file(args.config or HERE / 'codeplug.cfg', 'Existing local configuration')
        backend = ArchiveBackend(cfg)
    original_hashes = {str(p): digest(p) for p in (source, donor)}
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.mototrbo-stage-', dir=out.parent) as temp:
        work = Path(temp)
        stage = work / 'result'
        if donor.suffix.lower() == '.ctb':
            print('[1/4] Decoding and verifying original CPS1 donor in Python', flush=True)
            inspect_archive(donor)
            donor_xml = work / 'donor.xml'
            donor_xml.write_bytes(backend.decode(donor.read_bytes(), establish_donor=True))
        else:
            print('[1/4] Using existing decoded CPS1 donor XML', flush=True)
            donor_xml = donor
        print('[2/4] Running donor-schema migration', flush=True)
        cmd = [sys.executable, str(HERE / 'xctb_to_cps1_donor.py'), str(source), str(donor_xml), '--outdir', str(stage), '--decoder', str(HERE / 'motorola_decoder.py')]
        result = subprocess.run(cmd, cwd=work, timeout=args.timeout)
        if result.returncode:
            raise ValueError(f'Migration failed (exit {result.returncode})')
        xml = stage / 'CODEPLUG.ctb.xml'
        root = ET.parse(xml).getroot()
        donor_root = ET.parse(donor_xml).getroot()
        if root.get('VERSION') != donor_root.get('VERSION') or root.findtext('.//RS_MODELNUM') != donor_root.findtext('.//RS_MODELNUM'):
            raise ValueError('Donor identity changed')
        if ET.tostring(root.find('SECURITY_PARTITION')) != ET.tostring(donor_root.find('SECURITY_PARTITION')):
            # Formatting of the root's tail can differ; compare parsed structure instead.
            def sig(e):
                return (e.tag, sorted(e.attrib.items()), (e.text or '').strip(), [sig(c) for c in e])
            if sig(root.find('SECURITY_PARTITION')) != sig(donor_root.find('SECURITY_PARTITION')):
                raise ValueError('Donor security partition changed')
        report = {'source_sha256': original_hashes[str(source)], 'donor_sha256': original_hashes[str(donor)],
                  'xml_sha256': digest(xml), 'donor_identity_preserved': True, 'donor_security_partition_preserved': True,
                  'cps_acceptance': 'NOT TESTED BY THIS RUN', 'radio_write': 'NOT TESTED'}
        if args.xml_only:
            print('[3/4] XML-only mode: no CTB produced', flush=True)
            report['archive'] = None
        else:
            print('[3/4] Encoding CTB and verifying full XML round trip', flush=True)
            model=root.findtext('.//RS_MODELNUM')
            names={'M28JQN9KA1AN':'XPR5550','M28JQN9WA1AN':'XPR5550e','H56JDN9KA1AN':'XPR7550','H56JDN9WA1AN':'XPR7550e','H02JDH9JA2AN':'XPR3500','H02JDH9VA1AN':'XPR3500e'}
            import re
            label=names.get(model,re.sub(r'[^a-zA-Z0-9_-]','_',model or 'radio'))
            ctb=stage / (label+'_converted.ctb')
            ctb.write_bytes(backend.encode(xml.read_bytes()))
            report['archive'] = normalize_eof(ctb)
            roundtrip = work / 'roundtrip.xml'
            roundtrip.write_bytes(backend.decode(ctb.read_bytes()))
            if not equal_xml(xml, roundtrip):
                raise ValueError('Decoded CTB XML differs from migration XML; refusing to publish')
            report['archive']['native_decoder_roundtrip_equal'] = True
            report['archive']['signature_verified'] = True
            report['archive']['signer_matches_verified_donor'] = True
        if any(digest(Path(name)) != h for name, h in original_hashes.items()):
            raise ValueError('Source/donor changed during conversion; refusing to publish')
        (stage / 'workflow_validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        if out.exists():
            raise ValueError('Output directory appeared during conversion')
        stage.rename(out)
    print('[4/4] Complete:', out, flush=True)
    print('Offline review only. Output may contain sensitive donor configuration. No radio write performed.')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path, help='XCTB, CTB2, MatrixRadio or DBNode XML')
    p.add_argument('donor', type=Path, help='Populated GEMSTONE CTB or decoded LTD_CODEPLUG donor XML')
    p.add_argument('--config', type=Path, help='Existing local codeplug.cfg (default beside this script)')
    p.add_argument('--outdir', type=Path, default=Path('conversion_output'))
    p.add_argument('--xml-only', action='store_true', help='Stop after donor migration XML and reports')
    p.add_argument('--timeout', type=int, default=300, help='Maximum seconds for each subprocess')
    a = p.parse_args()
    if a.timeout < 1:
        p.error('--timeout must be positive')
    try:
        migrate(a)
    except (OSError, ValueError, ET.ParseError, XMLSyntaxError, subprocess.TimeoutExpired) as exc:
        p.exit(1, f'ERROR: {exc}\n')
if __name__ == '__main__':
    main()
