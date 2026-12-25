"""Exercise the shared configuration contract with random, disposable test material."""
import base64
import gzip
import json
import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from xctb_core import XCTB, digest, derive_key, load_xctb_seed, write_new_xctb


class LocalMaterialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.material = self.root / 'material.json'
        self.seed = os.urandom(6)
        self.env = patch.dict(os.environ, {'XCTB_LOCAL_MATERIAL_FILE': str(self.material)})
        self.env.start()
        self.addCleanup(self.env.stop)
        os.environ.pop('XCTB_SEED_HEX', None)

    def config(self, seed):
        self.material.write_text(json.dumps({'XCTB_SEED_HEX': seed.hex()}))
        self.material.chmod(0o600)

    def archive(self):
        db = b'<Root xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><Node xsi:type="Record"/></Root>'
        c = zlib.compressobj(wbits=-15)
        outer = b'<MatrixRadio><DBNodeCmpBytes>' + base64.b64encode(c.compress(db)+c.flush()) + b'</DBNodeCmpBytes></MatrixRadio>'
        inner = json.dumps({'checksum':base64.b64encode(digest(outer)).decode()}).encode()
        body = gzip.compress(struct.pack('<I',len(inner))+inner+outer)
        pad = 16-len(body)%16
        iv = os.urandom(16)
        header = {'version':'test','type':'xctb','protect':'d','dataModelVersion':{'Version':'2.159.125'},'stamp':base64.b64encode(iv).decode()}
        head = json.dumps(header,indent=2).replace('\n','\r\n').encode()
        cipher = Cipher(algorithms.AES(derive_key(iv,self.seed)),modes.CBC(iv)).encryptor()
        path = self.root/'synthetic.xctb'
        path.write_bytes(b'TEST'+struct.pack('<I',len(head))+head+cipher.update(body+bytes([pad])*pad)+cipher.finalize())
        return path

    def test_missing_material(self):
        with self.assertRaisesRegex(ValueError,'Missing local archive material'):
            XCTB(self.archive())

    def test_invalid_material(self):
        self.material.write_text('{"XCTB_SEED_HEX":"not hex"}')
        self.material.chmod(0o600)
        with self.assertRaisesRegex(ValueError,'Invalid hex'):
            load_xctb_seed()

    def test_malformed_json(self):
        self.material.write_text('{')
        self.material.chmod(0o600)
        with self.assertRaisesRegex(ValueError,'JSON'):
            load_xctb_seed()

    @unittest.skipIf(os.name=='nt','POSIX mode check')
    def test_insecure_permissions(self):
        self.config(self.seed)
        self.material.chmod(0o644)
        with self.assertRaisesRegex(ValueError,'chmod 600'):
            load_xctb_seed()

    def test_env_precedence(self):
        self.config(os.urandom(6))
        with patch.dict(os.environ,{'XCTB_SEED_HEX':self.seed.hex()}):
            self.assertEqual(load_xctb_seed(),self.seed)

    def test_roundtrip(self):
        self.config(self.seed)
        source=self.archive()
        original=source.read_bytes()
        document=XCTB(source)
        output=self.root/'rebuilt.xctb'
        result=write_new_xctb(document,output)
        self.assertEqual(result.outer_root.tag,document.outer_root.tag)
        self.assertEqual(result.db.tag,document.db.tag)
        self.assertEqual(source.read_bytes(),original)
        with self.assertRaises(FileExistsError):
            write_new_xctb(document,output)
        with self.assertRaisesRegex(ValueError,'overwrite source'):
            write_new_xctb(document,source)

    def test_failed_rebuild_verification_cleans_output(self):
        self.config(self.seed)
        source=self.archive()
        doc=XCTB(source)
        self.config(os.urandom(6))
        output=self.root/'failed.xctb'
        with self.assertRaises(ValueError):
            write_new_xctb(doc,output)
        self.assertFalse(output.exists())
        self.assertTrue(source.exists())

    def test_wrong_material_rejected(self):
        self.config(os.urandom(6))
        with self.assertRaises(ValueError):
            XCTB(self.archive())


class StandaloneResolverTest(unittest.TestCase):
    def test_missing_shared_resolver_uses_local_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            material=Path(tmp)/'material.json'
            seed=os.urandom(6)
            material.write_text(json.dumps({'XCTB_SEED_HEX':seed.hex()}))
            material.chmod(0o600)
            with patch('xctb_core.shared_material_resolver',return_value=None),patch.dict(os.environ,{'XCTB_LOCAL_MATERIAL_FILE':str(material)}):
                os.environ.pop('XCTB_SEED_HEX',None)
                self.assertEqual(load_xctb_seed(),seed)
    def test_missing_comma_is_rejected_without_echoing_material(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'material.json'
            seed=os.urandom(6).hex()
            path.write_text('{"_INSTALL_INSTRUCTIONS":{} "XCTB_SEED_HEX":"'+seed+'"}')
            path.chmod(0o600)
            with patch('xctb_core.shared_material_resolver',return_value=None),patch.dict(os.environ,{'XCTB_LOCAL_MATERIAL_FILE':str(path)}):
                os.environ.pop('XCTB_SEED_HEX',None)
                with self.assertRaisesRegex(ValueError,'JSON syntax') as err:load_xctb_seed()
                self.assertNotIn(seed,str(err.exception))
    def test_shared_resolver_preferred_and_errors_not_masked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            module=root/'cps2_local_material.py'
            module.write_text("def local_material(field):\n    raise ValueError('shared resolver intentionally failed')\n")
            with patch('xctb_core.shared_material_resolver',return_value=module):
                with self.assertRaisesRegex(ValueError,'shared resolver intentionally failed'):load_xctb_seed()
    def test_windows_default_location(self):
        from workbench_local_material import material_path
        # Use a mock Path factory to exercise Windows branch on POSIX.
        concrete=type(Path('.'))
        target=Path('fake-localappdata')/'Tools-for-XCTB'/'material.json'
        with patch('workbench_local_material.os.name','nt'),patch('workbench_local_material.Path',side_effect=concrete),patch.dict(os.environ,{'LOCALAPPDATA':'fake-localappdata'},clear=True):
            self.assertEqual(material_path(),target)


if __name__=='__main__':
    unittest.main()
