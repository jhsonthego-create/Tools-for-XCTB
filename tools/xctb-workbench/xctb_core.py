#!/usr/bin/env python3
"""Default-protected Motorola CPS2 XCTB document I/O, based on observed files.

This is NOT a universal XCTB codec. Unknown models/protection must fail closed.
Needs cryptography and lxml. No radio-specific data or vendor DLLs included.
Does not change a source in place; the original outer MatrixRadio XML is spliced
byte-for-byte except for its DBNodeCmpBytes text, preserving namespace prefixes.
"""
from __future__ import annotations
import base64
import copy
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import uuid
import zlib
from lxml import etree as ET
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MODEL_VERSIONS = frozenset({'2.151.206', '2.153.50', '2.159.125'})
XSI_TYPE='{http://www.w3.org/2001/XMLSchema-instance}type'
DBNODE_PATTERN = re.compile(rb'(<DBNodeCmpBytes>)([^<]*)(</DBNodeCmpBytes>)')
HEADER_SIGNATURE = b'{\r\n  "version"'
PARSER = ET.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
MAX_ARCHIVE_BYTES=128*1024*1024
MAX_OUTER_XML_BYTES=128*1024*1024
MAX_DB_XML_BYTES=256*1024*1024


def bounded_decompress(data:bytes,wbits:int,limit:int)->bytes:
    obj=zlib.decompressobj(wbits)
    try:
        result=obj.decompress(data,limit+1)
    except zlib.error:
        raise ValueError('Compressed XML is malformed') from None
    if len(result)>limit or not obj.eof or obj.unused_data or obj.unconsumed_tail:
        raise ValueError('Compressed XML exceeds limit or is malformed')
    return result


def digest(data:bytes)->bytes:
    return hashlib.sha256(data).digest()


def xor(a:bytes,b:bytes)->bytes:
    if len(a)!=len(b): raise ValueError('XOR length mismatch')
    return bytes(x^y for x,y in zip(a,b))


def shared_material_resolver():
    """Return the shared resolver only in the documented repository layout."""
    here=Path(__file__).resolve().parent
    if here.name=='xctb-workbench' and here.parent.name=='tools':
        return here.parent.parent/'cps2_local_material.py'
    return None


def load_xctb_seed()->bytes:
    """Prefer the shared repository resolver; otherwise read the same local file."""
    resolver=shared_material_resolver()
    if resolver is None or not resolver.is_file():
        from workbench_local_material import local_material
        return local_material('XCTB_SEED_HEX')
    spec=importlib.util.spec_from_file_location('_workbench_cps2_local_material',resolver)
    if spec is None or spec.loader is None:
        raise ValueError('Unable to load shared CPS2 setup module')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.local_material('XCTB_SEED_HEX')


def derive_key(iv:bytes,seed:bytes)->bytes:
    if len(iv)!=16: raise ValueError('Invalid AES IV')
    h=digest(seed)
    return digest(xor(iv, xor(h[:16],h[16:])))


def record(element)->bool:
    return element.get(XSI_TYPE)=='Record'


def records(group):
    return [v for v in group if record(v)] if group is not None else []


def child(element,name):
    if element is None: return None
    return next((v for v in element if v.get('Name')==name),None)


def value(element,field):
    v=child(element,field)
    return v.get('Value') if v is not None else None


def set_value(element,field,new):
    v=child(element,field)
    if v is None: raise ValueError(f'Missing field {field!r}')
    v.set('Value',str(new))


def clone_record(element):
    result=copy.deepcopy(element)
    for v in result.iter():
        if record(v): v.set('UUID',str(uuid.uuid4()))
    return result


def reindex(group,sort_key=None):
    rs=records(group)
    if sort_key is not None:
        rs=sorted(rs,key=sort_key)
        for r in records(group): group.remove(r)
        for r in rs: group.append(r)
    for index,r in enumerate(rs): r.set('Name',str(index))


def unique(group,field,name):
    matches=[r for r in records(group) if (value(r,field) or '').casefold()==name.casefold()]
    if len(matches)!=1: raise ValueError(f'Expected exactly one {name!r} in {field}; got {len(matches)}')
    return matches[0]


def stable_fingerprint(element):
    return (element.tag,tuple(sorted(element.attrib.items())),element.text,element.tail,
            tuple(stable_fingerprint(c) for c in element))


class XCTB:
    def __init__(self,source:Path):
        self.source=Path(source)
        self.source_bytes=self.source.read_bytes()
        raw=self.source_bytes
        if len(raw)>MAX_ARCHIVE_BYTES:raise ValueError('Archive too large')
        at=raw.find(HEADER_SIGNATURE)
        if at<4: raise ValueError('Unsupported XCTB header layout')
        hlen=struct.unpack_from('<I',raw,at-4)[0]
        if hlen<16 or at+hlen>len(raw): raise ValueError('XCTB header truncated')
        self.binary_prefix=raw[:at-4]
        self.header=json.loads(raw[at:at+hlen].decode('utf-8'))
        if self.header.get('type')!='xctb' or self.header.get('protect')!='d':
            raise ValueError('Only default-protected XCTB (protect=d) is supported')
        version=self.header.get('dataModelVersion',{}).get('Version')
        if version not in MODEL_VERSIONS:
            raise ValueError(f'Untested data model version {version!r}; refusing to edit')
        iv=base64.b64decode(self.header['stamp'],validate=True)
        crypt=raw[at+hlen:]
        if not crypt or len(crypt)%16: raise ValueError('Ciphertext is missing or misaligned')
        self._seed=load_xctb_seed()
        c=Cipher(algorithms.AES(derive_key(iv,self._seed)),modes.CBC(iv)).decryptor()
        plain=c.update(crypt)+c.finalize()
        pad=plain[-1]
        if pad<1 or pad>16 or plain[-pad:]!=bytes([pad])*pad:
            raise ValueError('Bad AES padding')
        body=bounded_decompress(plain[:-pad],16+zlib.MAX_WBITS,MAX_OUTER_XML_BYTES+65536)
        if len(body)<4: raise ValueError('Missing inner XCTB metadata')
        ilen=struct.unpack_from('<I',body)[0]
        if ilen<2 or 4+ilen>len(body): raise ValueError('Bad inner header length')
        self.inner_header=json.loads(body[4:4+ilen])
        self.outer_xml=body[4+ilen:]
        if base64.b64encode(digest(self.outer_xml)).decode('ascii')!=self.inner_header.get('checksum'):
            raise ValueError('Inner XML checksum mismatch')
        if self.outer_xml.count(b'<DBNodeCmpBytes>')!=1:
            raise ValueError('Expected exactly one DBNodeCmpBytes field')
        self.outer_root=ET.fromstring(self.outer_xml,PARSER)
        if ET.QName(self.outer_root).localname!='MatrixRadio':
            raise ValueError('Unexpected MatrixRadio XML root')
        compressed=base64.b64decode(DBNODE_PATTERN.search(self.outer_xml).group(2),validate=True)
        self.db_original=bounded_decompress(compressed,-15,MAX_DB_XML_BYTES)
        self.db=ET.fromstring(self.db_original,PARSER)
        top=next((v for v in self.db if record(v)),None)
        if top is None: raise ValueError('Missing top-level DBNode record')
        self.groups={g.get('Name'):g for g in top if g.get('Name')}
        self.model=self.outer_root.findtext('.//{*}ModelNumber')
        self.serial=self.outer_root.findtext('.//{*}SerialNumber')

    def counts(self):
        return {k:len(records(self.groups.get(k))) for k in
                ('ConventionalPersonality','Zone','PCRContacts','ScanItems','RoamList')}

    def validate(self,strict_one_to_one=True):
        gs=self.groups
        needed={'ConventionalPersonality','Zone','PCRContacts','ScanItems','RoamList'}
        if not needed<=set(gs): raise ValueError('Required CPS2 data groups missing')
        all_uids=[e.get('UUID') for e in self.db.iter() if record(e) and e.get('UUID')]
        if len(all_uids)!=len(set(all_uids)): raise ValueError('Duplicate record UUID')
        cp={r.get('UUID'):r for r in records(gs['ConventionalPersonality'])}
        zones={r.get('UUID'):r for r in records(gs['Zone'])}
        zone_items={}
        counts={x:0 for x in cp}
        for zone in zones.values():
            for zi in records(child(zone,'ZoneItems')):
                uid=value(zi,'ZP_PERSIT')
                if uid not in cp: raise ValueError(f'Dangling zone personality {uid}')
                counts[uid]+=1
                zone_items[zi.get('UUID')]=(zone,zi)
        if strict_one_to_one and (set(counts.values())!={1}):
            raise ValueError('Expected one channel personality per zone entry: sharing or orphans found')
        scans={r.get('UUID'):r for r in records(gs['ScanItems'])}
        roams={r.get('UUID'):r for r in records(gs['RoamList'])}
        allowed=set(scans)|set(roams)|{'NONE','SELECTED'}
        for r in cp.values():
            src=value(r,'CP_SCNROAMLISTIT')
            if src is not None and src not in allowed:
                raise ValueError('Channel references a missing scan/roam list')
        for scan in scans.values():
            for item in records(child(scan,'ScanListItems')):
                zi=value(item,'SP_CNVPERCOMP')
                if zi not in zone_items: raise ValueError('Dangling scan zone-member reference')
                z,_=zone_items[zi]
                if value(item,'SP_CNVPERCOMP_Zone')!=z.get('UUID'):
                    raise ValueError('Incorrect scan member zone qualifier')
        for roam in roams.values():
            for item in records(child(roam,'RoamListItems')):
                member_id=value(item,'SSP_CNVPERCOMP')
                if member_id not in zone_items:
                    raise ValueError('Dangling roam zone-member reference')
                zone,_=zone_items[member_id]
                if value(item,'SSP_CNVPERCOMP_Zone')!=zone.get('UUID'):
                    raise ValueError('Incorrect roam member zone qualifier')
        return self.counts()

    def rebuild(self)->bytes:
        if self.model!=self.outer_root.findtext('.//{*}ModelNumber') or self.serial!=self.outer_root.findtext('.//{*}SerialNumber'):
            raise ValueError('Model or serial changed')
        # Match observed Motorola DBNode serialization; never rewrite outer XML tree.
        db_bytes=b'\xef\xbb\xbf<?xml version="1.0" encoding="utf-8"?>'+ET.tostring(self.db,encoding='utf-8')
        compressor=zlib.compressobj(level=9,wbits=-15)
        comp=compressor.compress(db_bytes)+compressor.flush()
        new_b64=base64.b64encode(comp)
        match=DBNODE_PATTERN.search(self.outer_xml)
        new_xml=self.outer_xml[:match.start(2)]+new_b64+self.outer_xml[match.end(2):]
        if DBNODE_PATTERN.sub(rb'\1HIDDEN\3',new_xml)!=DBNODE_PATTERN.sub(rb'\1HIDDEN\3',self.outer_xml):
            raise ValueError('Outer XML changed outside DBNodeCmpBytes')
        inner=dict(self.inner_header)
        inner['checksum']=base64.b64encode(digest(new_xml)).decode('ascii')
        inner_bytes=json.dumps(inner,ensure_ascii=False,separators=(',',':')).encode('utf-8')
        payload=struct.pack('<I',len(inner_bytes))+inner_bytes+new_xml
        zipped=gzip.compress(payload,mtime=0)
        pad=16-len(zipped)%16
        zipped+=bytes([pad])*pad
        iv=os.urandom(16)
        header=dict(self.header)
        header['stamp']=base64.b64encode(iv).decode('ascii')
        head_bytes=(json.dumps(header,ensure_ascii=False,indent=2).replace('\n','\r\n')+'\r\n').encode('utf-8')
        if not head_bytes.startswith(HEADER_SIGNATURE): raise ValueError('Unsupported header reserialization')
        c=Cipher(algorithms.AES(derive_key(iv,self._seed)),modes.CBC(iv)).encryptor()
        crypt=c.update(zipped)+c.finalize()
        return self.binary_prefix+struct.pack('<I',len(head_bytes))+head_bytes+crypt


def write_new_xctb(document:XCTB,destination:Path):
    dest=Path(destination)
    if dest.resolve()==document.source.resolve(): raise ValueError('Refusing to overwrite source')
    data=document.rebuild()
    with dest.open('xb') as out:
        try:
            out.write(data)
        except Exception:
            out.close()
            dest.unlink(missing_ok=True)
            raise
    try:
        check=XCTB(dest)
        if (check.model,check.serial)!=(document.model,document.serial):
            raise ValueError('Model/serial changed during rebuild')
        return check
    except Exception:
        dest.unlink(missing_ok=True)
        raise
