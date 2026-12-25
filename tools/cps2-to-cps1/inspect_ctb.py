#!/usr/bin/env python3
"""Inspect a CPS1 outer container without decrypting or modifying it."""
import argparse, base64, json, hashlib
from pathlib import Path
from lxml import etree

def inspect(raw):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    root = etree.fromstring(raw, parser)
    if root.getroottree().docinfo.doctype or root.tag != 'ARCHIVE':
        raise ValueError('Expected ARCHIVE without DTD')
    radio = root.find('RADIO')
    if radio is None or radio.get('ENCODING') != 'Base64':
        raise ValueError('Expected Base64 RADIO element')
    body = base64.b64decode(''.join((radio.text or '').split()), validate=True)
    return {'archive_type': root.get('TYPE'), 'radio_version': radio.get('VERSION'),
            'encoding': radio.get('ENCODING'), 'archive_bytes': len(raw),
            'payload_bytes': len(body), 'aes_block_aligned': bool(body) and len(body)%16 == 0,
            'exact_archive_eof': raw.endswith(b'</ARCHIVE>'),
            'trailing_newline_bytes': len(raw)-len(raw.rstrip(b'\r\n')),
            'signature_verified': False, 'radio_compatibility_verified': False}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('source',type=Path); a=p.parse_args()
    try: print(json.dumps(inspect(a.source.read_bytes()),indent=2))
    except (ValueError,OSError,etree.XMLSyntaxError) as e: p.exit(1,f'ERROR: {e}\n')
if __name__=='__main__': main()
