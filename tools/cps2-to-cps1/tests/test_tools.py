import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import motorola_decoder as d
import dbnode_plan as plan
from inspect_ctb import inspect
from dbnode_export import extract, export, cell
from cps1_archive import ArchiveBackend

T = d.XSI_TYPE

def sample_db():
    root=ET.Element('DBNode', OriginalVersion='SYNTHETIC')
    top=ET.SubElement(root,'DBNode',{T:'Record'})
    ch=ET.SubElement(top,'DBNode',Name='ConventionalPersonality')
    for alias in ('DEMO CHANNEL A','DEMO CHANNEL B'):
        r=ET.SubElement(ch,'DBNode',{T:'Record'})
        ET.SubElement(r,'DBNode',Name='CP_CNVPERSALIAS',Value=alias)
        ET.SubElement(r,'DBNode',Name='CP_PERSTYPE',Value='ANALOG')
    zone=ET.SubElement(top,'DBNode',Name='Zone')
    r=ET.SubElement(zone,'DBNode',{T:'Record'})
    ET.SubElement(r,'DBNode',Name='ZP_ZONEALIAS',Value='DEMO ZONE')
    items=ET.SubElement(r,'DBNode',Name='ZoneItems')
    ET.SubElement(items,'DBNode',{T:'Record'})
    return root

class Tests(unittest.TestCase):
    def test_cli_help(self):
        for name in ('motorola_decoder','mototrbo_convert','xctb_to_cps1_donor','inspect_ctb','dbnode_plan','dbnode_export'):
            with self.subTest(tool=name):
                r=subprocess.run([sys.executable,str(ROOT/f'{name}.py'),'--help'],capture_output=True)
                self.assertEqual(r.returncode,0,r.stderr.decode())
    def test_inspection(self):
        raw=b'<ARCHIVE TYPE="GEMSTONE"><RADIO VERSION="1" ENCODING="Base64">'+base64.b64encode(bytes(16))+b'</RADIO></ARCHIVE>'
        self.assertTrue(inspect(raw)['exact_archive_eof'])
        self.assertFalse(inspect(raw+b'\n')['exact_archive_eof'])
        self.assertEqual(inspect(raw+b'\r\n')['trailing_newline_bytes'],2)
        self.assertFalse(inspect(raw)['signature_verified'])
    def test_dbnode(self):
        raw=ET.tostring(sample_db()); c=zlib.compressobj(wbits=-15); packed=c.compress(raw)+c.flush()
        self.assertEqual(d.inflate_dbnode(packed),raw)
        with self.assertRaises(ValueError): d.inflate_dbnode(packed+b'junk')
        radio=ET.fromstring(b'<MatrixRadio><WorkingCodeplug><Configuration><DBNodeCmpBytes>'+base64.b64encode(packed)+b'</DBNodeCmpBytes></Configuration></WorkingCodeplug></MatrixRadio>')
        _,decoded,meta=d.extract_dbnode(radio,ET.tostring(radio),'synthetic','synthetic','XML',{})
        self.assertEqual(decoded,raw);self.assertEqual(meta['channel_personality_records'],2)
    def test_planner(self):
        r=plan.plan(sample_db(),True)
        self.assertEqual(r['sl300']['source_channels'],2)
        self.assertEqual(r['zone_member_counts'],[1])
        self.assertTrue(r['sl300']['fits_user_zone_limit'])
        self.assertNotIn('private_alias_plan',r)
        r=plan.plan(sample_db(),True,True)
        names=[v for _,v in r['private_alias_plan']['ConventionalPersonality']]
        self.assertEqual(len(set(names)),2)
        self.assertTrue(all(len(n)<=12 for n in names))
    def test_conventional_export(self):
        root=sample_db(); group=plan.groups(root)
        group['ConventionalPersonality'][0].set('UUID','synthetic-1')
        zone=group['Zone'][0]
        member=next(x for x in zone if x.get('Name')=='ZoneItems')[0]
        ET.SubElement(member,'DBNode',Name='ZP_PERSIT',Value='synthetic-1')
        data=extract(root)
        self.assertEqual(data['zone_members'][0]['channel'],'DEMO CHANNEL A')
        self.assertEqual(data['unresolved_zone_members'],0)
        self.assertEqual(cell('-DEMO'),"'-DEMO")
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'export';export(data,out)
            self.assertEqual(len(json.loads((out/'inventory.json').read_text())['channels']),2)
            with self.assertRaises(FileExistsError):export(data,out)
    def test_local_material(self):
        with tempfile.TemporaryDirectory() as empty, patch.dict(os.environ,{'XCTB_LOCAL_MATERIAL_FILE':str(Path(empty)/'absent.json')},clear=True):
            with self.assertRaises(ValueError): d.local_material('XCTB_SEED_HEX')
        with patch.dict(os.environ,{'XCTB_SEED_HEX':'010203'}):
            self.assertEqual(d.local_material('XCTB_SEED_HEX'),b'\x01\x02\x03')
    def test_synthetic_archive_guard(self):
        # Test solely with ephemeral, self-generated material and a synthetic XML tree.
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import serialization, hashes
        from lxml import etree
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from datetime import datetime,timedelta,timezone
        from cryptography.hazmat.primitives.serialization import pkcs12
        subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Synthetic fixture')]);now=datetime.now(timezone.utc)
        cert=x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=1)).sign(key,hashes.SHA256())
        pwd=os.urandom(16).hex().encode();p12=pkcs12.serialize_key_and_certificates(b'fixture',key,cert,None,serialization.BestAvailableEncryption(pwd))
        b64=lambda b:base64.b64encode(b).decode()
        with tempfile.TemporaryDirectory() as tmp:
            cfg=Path(tmp)/'local.cfg';cfg.write_text('[codeplug]\nkey='+b64(os.urandom(32))+'\niv='+b64(os.urandom(16))+'\nsigning_key='+b64(p12)+'\nsigning_password='+b64(pwd)+'\n')
            backend=ArchiveBackend(cfg)
            synthetic=b'<LTD_CODEPLUG VERSION="SYNTHETIC"><SECURITY_PARTITION><FIXTURE>unchanged</FIXTURE></SECURITY_PARTITION><APP_PARTITION><ALIAS>DEMO</ALIAS></APP_PARTITION></LTD_CODEPLUG>'
            with self.assertRaises(ValueError):backend.encode(synthetic)
            backend.donor=etree.fromstring(synthetic);backend.outer_attributes={'TYPE':'GEMSTONE','COPYRIGHT':'SYNTHETIC'}
            encoded=backend.encode(synthetic)
            self.assertTrue(encoded.endswith(b'</ARCHIVE>'));self.assertIn(b'COPYRIGHT="SYNTHETIC"',encoded)
            decoded=backend.decode(encoded,establish_donor=True)
            self.assertEqual(etree.fromstring(decoded).findtext('.//ALIAS'),'DEMO')
            with self.assertRaises(ValueError):backend.encode(synthetic.replace(b'unchanged',b'changed'))

if __name__=='__main__': unittest.main()
