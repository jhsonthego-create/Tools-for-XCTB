import base64, gzip, hashlib, json, os, struct, subprocess, sys, tempfile, unittest, zlib
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
try:
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
except ImportError:
    from cryptography.hazmat.primitives.ciphers.algorithms import TripleDES
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cps2_local_material import local_material


class LocalDecodeTests(unittest.TestCase):
    def test_file_config_and_environment_override(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'material.json'
            p.write_text(json.dumps({'XCTB_SEED_HEX':'010203'}));p.chmod(0o600)
            with patch.dict(os.environ, {'XCTB_LOCAL_MATERIAL_FILE':str(p)},clear=True):
                self.assertEqual(local_material('XCTB_SEED_HEX'), b'\x01\x02\x03')
                with self.assertRaises(ValueError):local_material('CTB2_KEY_HEX')
                with patch.dict(os.environ,{'XCTB_SEED_HEX':'ABCD'}):
                    self.assertEqual(local_material('XCTB_SEED_HEX'), b'\xab\xcd')
                if os.name!='nt':
                    p.chmod(0o644)
                    with self.assertRaises(ValueError):local_material('XCTB_SEED_HEX')
    def test_three_formats(self):
        seed,key,iv=os.urandom(12),os.urandom(8),os.urandom(8)
        env=dict(os.environ,XCTB_SEED_HEX=seed.hex(),CTB2_KEY_HEX=key.hex(),CTB2_IV_HEX=iv.hex())
        db=b'<DBNode Name="Synthetic"/>'
        co=zlib.compressobj(wbits=-15);packed=base64.b64encode(co.compress(db)+co.flush())
        radio=b'<MatrixRadio><WorkingCodeplug><Configuration><DBNodeCmpBytes>'+packed+b'</DBNodeCmpBytes></Configuration></WorkingCodeplug></MatrixRadio>'
        conf=b'<MatrixConfiguration><DBNodeCmpBytes>'+packed+b'</DBNodeCmpBytes></MatrixConfiguration>'
        def enc(alg,iv,data,block):
            n=block-len(data)%block; e=Cipher(alg,modes.CBC(iv)).encryptor();return e.update(data+bytes([n])*n)+e.finalize()
        h=hashlib.sha256(seed).digest();aesiv=os.urandom(16);aeskey=hashlib.sha256(bytes(a^b^c for a,b,c in zip(aesiv,h[:16],h[16:]))).digest()
        outer=json.dumps({'version':'1.0','type':'xctb','protect':'d','stamp':base64.b64encode(aesiv).decode(),'dataModelVersion':{'Version':'2.159.125'}},indent=2).replace('\n','\r\n').encode()
        inner=json.dumps({'checksum':base64.b64encode(hashlib.sha256(radio).digest()).decode()}).encode()
        banner=b'Copyright (c) 2020 Motorola Solutions, Inc. All Rights Reserved '
        meta=json.dumps({'dataModelVersion':{'Version':'2.159.125'}}).encode()
        samples={'xctb':b'Synthetic '+struct.pack('<I',len(outer))+outer+enc(algorithms.AES(aeskey),aesiv,gzip.compress(struct.pack('<I',len(inner))+inner+radio),16), 'ctb2':banner+enc(TripleDES(key*3),iv,gzip.compress(b'Ver:02.16\x00'+radio),8),'dbn':banner+enc(TripleDES(key*3),iv,bytes(16)+struct.pack('<I',len(meta))+meta+conf,8)}
        with tempfile.TemporaryDirectory() as td:
            t=Path(td)
            for ext,raw in samples.items():
                with self.subTest(ext=ext):
                    p=t/('fixture.'+ext);p.write_bytes(raw)
                    out=t/('output-'+ext)
                    result=subprocess.run([sys.executable,str(ROOT/'decode.py'),str(p),'--outdir',str(out),'--pretty'],env=env,capture_output=True,text=True)
                    self.assertEqual(result.returncode,0,result.stderr+'\n'+result.stdout)
                    files=list(out.rglob('*.DBNode.xml'))+list(out.rglob('*.DBNode.decompressed.xml'))
                    self.assertEqual(len(files),1);self.assertEqual(files[0].read_bytes(),db);self.assertEqual(p.read_bytes(),raw)
                    bad=dict(env,XCTB_SEED_HEX=os.urandom(12).hex(),CTB2_KEY_HEX=os.urandom(8).hex())
                    result=subprocess.run([sys.executable,str(ROOT/'decode.py'),str(p),'--verify-only'],env=bad,capture_output=True,text=True)
                    self.assertNotEqual(result.returncode,0)
    def test_no_material_inspection(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);env={k:v for k,v in os.environ.items() if k not in ('XCTB_SEED_HEX','CTB2_KEY_HEX','CTB2_IV_HEX')};env['XCTB_LOCAL_MATERIAL_FILE']=str(t/'absent.json')
            p=t/'fixture.ctb2';p.write_bytes(b'Copyright (c) 2020 Motorola Solutions, Inc. All Rights Reserved '+bytes(8))
            cmd=[sys.executable,str(ROOT/'decode.py'),str(p)]
            a=subprocess.run(cmd+['--inspect'],env=env,capture_output=True,text=True);self.assertEqual(a.returncode,0,a.stderr)
            b=subprocess.run(cmd+['--verify-only'],env=env,capture_output=True,text=True);self.assertNotEqual(b.returncode,0);self.assertIn('Missing local archive material',b.stderr)
