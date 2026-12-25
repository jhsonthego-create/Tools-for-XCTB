#!/usr/bin/env python3
"""Decode the DBNodeCmpBytes field of a Motorola CPS2 MatrixRadio XML export.

Pure Python 3.9+ standard library; read-only for original input files.

Examples (WSL/Linux):
  ./extract_motorola_dbnode.py out.xml
  ./extract_motorola_dbnode.py out.xml --compare reference.decrypted.xml
  ./extract_motorola_dbnode.py out.xml --compare RM_DBNode.xml --inspect
  ./extract_motorola_dbnode.py out.xml --outdir private/output --overwrite

Creates: out.DBNode.xml (actual, unmodified decompressed XML bytes),
         out.DBNodeCmpBytes.bin (Base64-decoded raw DEFLATE),
         out.DBNode.metadata.json (SHA256 and counts).

Never modifies the input file, codeplug, or RM database.
"""

import argparse
import base64
import binascii
import hashlib
import json
import sys
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_DB_NODE_XML = 256 * 1024 * 1024  # stop unexpectedly large/untrusted streams
XSI_TYPE = '{http://www.w3.org/2001/XMLSchema-instance}type'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def local(element):
    return element.tag.rsplit('}', 1)[-1]


def first_child(parent, name):
    if parent is None:
        return None
    return next((c for c in parent if local(c) == name), None)


def text(parent, name):
    child = first_child(parent, name)
    return child.text.strip() if child is not None and child.text and child.text.strip() else None


def inflate(raw):
    """Raw DEFLATE without zlib/gzip wrapper (wbits=-15), bounded for safety."""
    dec = zlib.decompressobj(-15)
    try:
        decoded = dec.decompress(raw, MAX_DB_NODE_XML + 1)
        if len(decoded) > MAX_DB_NODE_XML or dec.unconsumed_tail:
            raise ValueError('DBNode expansion exceeds safety limit (256 MiB)')
        decoded += dec.flush(MAX_DB_NODE_XML + 1 - len(decoded))
    except zlib.error as exc:
        raise ValueError('DBNode raw DEFLATE decompression failed: ' + str(exc)) from exc
    if not dec.eof or dec.unused_data or len(decoded) > MAX_DB_NODE_XML:
        raise ValueError('Invalid/incomplete/trailing DBNode DEFLATE stream')
    return decoded


def describe_node(xml_bytes):
    try:
        node = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError('Decompressed content is not valid XML: ' + str(exc)) from exc
    if local(node) != 'DBNode':
        raise ValueError('Expected decompressed <DBNode>, got <' + local(node) + '>')
    # Count records directly below the defined RefSets; this is not a heuristic
    # search for arbitrary occurrences of the word "Channel".
    top_record = next((e for e in node if local(e) == 'DBNode' and e.get(XSI_TYPE) == 'Record'), None)
    counters = {}
    for name, out_key in [('ConventionalPersonality', 'channel_personality_records'),
                          ('Zone', 'zone_records'), ('PCRContacts', 'contact_records'),
                          ('ScanItems', 'scan_item_records')]:
        group = next((e for e in top_record if local(e) == 'DBNode' and e.get('Name') == name), None) if top_record is not None else None
        counters[out_key] = sum(1 for e in group if local(e) == 'DBNode' and e.get(XSI_TYPE) == 'Record') if group is not None else None
    counters['dbnode_xml_root_name'] = node.get('Name')
    counters['dbnode_xml_original_version'] = node.get('OriginalVersion')
    return counters


def extract_matrix_radio(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError('Could not parse MatrixRadio XML: ' + str(exc)) from exc
    if local(root) != 'MatrixRadio':
        raise ValueError('Expected input <MatrixRadio>, got <' + local(root) + '>')
    working = first_child(root, 'WorkingCodeplug')
    config = first_child(working, 'Configuration')
    blob = first_child(config, 'DBNodeCmpBytes')
    if blob is None or not blob.text:
        raise ValueError('Missing MatrixRadio/WorkingCodeplug/Configuration/DBNodeCmpBytes')
    try:
        packed = base64.b64decode(''.join(blob.text.split()), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError('DBNodeCmpBytes is not valid Base64: ' + str(exc)) from exc
    decoded = inflate(packed)
    info = {
        'source_matrixradio_xml': str(path),
        'source_matrixradio_xml_sha256': sha(path.read_bytes()),
        'field_path': 'MatrixRadio/WorkingCodeplug/Configuration/DBNodeCmpBytes',
        'radio_model': text(root, 'ModelNumber'),
        'serial_number': text(working, 'SerialNumber'),
        'radio_alias': text(working, 'RadioAlias'),
        'codeplug_version': text(working, 'CodeplugVersion'),
        'configuration_name': text(config, 'Name'),
        'original_radio_serial': text(config, 'Original_RadioSN'),
    }
    info.update(describe_node(decoded))
    info.update({
        'dbnode_compression': 'raw DEFLATE (no zlib/gzip wrapper; wbits=-15)',
        'dbnode_compressed_bytes': len(packed),
        'dbnode_compressed_sha256': sha(packed),
        'dbnode_xml_bytes': len(decoded),
        'dbnode_xml_sha256': sha(decoded),
        'dbnode_compressed_hex_prefix': packed[:32].hex(' ').upper(),
        'dbnode_xml_hex_prefix': decoded[:24].hex(' ').upper(),
    })
    return packed, decoded, info


def comparison_data(path):
    if path.suffix.lower() == '.xml':
        root = ET.parse(path).getroot()
        if local(root) == 'MatrixRadio':
            return extract_matrix_radio(path)[1:]
        if local(root) == 'DBNode':
            raw = path.read_bytes()
            info = describe_node(raw)
            info.update({'source_dbnode_xml': str(path), 'dbnode_xml_bytes': len(raw), 'dbnode_xml_sha256': sha(raw)})
            return raw, info
        raise ValueError('Comparison XML must have a <MatrixRadio> or <DBNode> root')
    packed = path.read_bytes()
    decoded = inflate(packed)
    info = describe_node(decoded)
    info.update({'source_raw_deflate': str(path), 'dbnode_xml_bytes': len(decoded), 'dbnode_xml_sha256': sha(decoded)})
    return decoded, info


def print_info(label, info):
    print('\n=== ' + label + ' ===', flush=True)
    for k, v in info.items():
        print(f'{k.upper()}: {v if v is not None else "(not present)"}', flush=True)


def output_file(path, data, overwrite):
    with path.open('wb' if overwrite else 'xb') as stream:
        stream.write(data)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('xml', type=Path, help='Decrypted MatrixRadio XML (out.xml)')
    p.add_argument('--compare', type=Path, help='Compare to another MatrixRadio XML, decompressed RM DBNode XML, or raw DEFLATE .bin')
    p.add_argument('--outdir', type=Path, help='Output directory; defaults to same directory as input')
    p.add_argument('--inspect', action='store_true', help='Inspect and compare without writing anything')
    p.add_argument('--overwrite', action='store_true', help='Replace existing output files explicitly (never input)')
    args = p.parse_args()
    if not args.xml.is_file():
        raise ValueError('File not found: ' + str(args.xml))
    packed, decoded, info = extract_matrix_radio(args.xml)
    print_info('DECODED MOTOROLA DBNODE', info)

    if args.compare:
        if not args.compare.is_file():
            raise ValueError('Comparison file not found: ' + str(args.compare))
        other, other_info = comparison_data(args.compare)
        print_info('REFERENCE DBNODE', other_info)
        print('\n=== COMPARISON ===')
        print('SAME_DBNode_XML_BYTES:', 'YES' if decoded == other else 'NO')
        print('SIZE_DELTA_BYTES:', len(decoded) - len(other))
        print('CHANNEL_PERSONALITY_RECORD_DELTA:', info['channel_personality_records'] - other_info['channel_personality_records']
              if info['channel_personality_records'] is not None and other_info['channel_personality_records'] is not None else 'N/A')
        print('NOTE: XML byte differences alone do not imply incompatible DBNode schemas.')

    if args.inspect:
        print('\nINSPECT_ONLY: No files written.')
        return
    outdir = args.outdir or args.xml.parent
    outdir.mkdir(parents=True, exist_ok=True)
    stem = args.xml.stem
    outputs = [outdir / (stem + '.DBNode.xml'),
               outdir / (stem + '.DBNodeCmpBytes.bin'),
               outdir / (stem + '.DBNode.metadata.json')]
    originals = {args.xml.resolve()}
    if args.compare: originals.add(args.compare.resolve())
    if any(x.resolve() in originals for x in outputs):
        raise ValueError('Output path collides with input; refusing to overwrite it')
    if not args.overwrite and any(x.exists() for x in outputs):
        raise FileExistsError('Output exists: ' + ', '.join(str(x) for x in outputs if x.exists()) + ' (specify --overwrite)')
    metadata = (json.dumps(info, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    for path, content in zip(outputs, (decoded, packed, metadata)):
        output_file(path, content, args.overwrite)
    # Verify output against the exact decompressed stream before reporting success.
    if sha(outputs[0].read_bytes()) != info['dbnode_xml_sha256']:
        raise ValueError('Written DBNode XML checksum mismatch')
    print('\n=== FILES WRITTEN ===')
    for x in outputs: print('OUTPUT:', x)
    print('OUTPUT_DBNode_XML_VERIFIED_SHA256:', info['dbnode_xml_sha256'])
    print('INPUT_UNCHANGED: YES (read-only)')
    print('NOTE: Raw DBNode XML was extracted, NOT imported into an RM database.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, ET.ParseError, FileExistsError) as exc:
        sys.exit('ERROR: ' + str(exc))
