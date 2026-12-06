import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cps2_dll_setup import _decode_string, read_default_material, SUPPORTED_SIZE

class DllSetupTests(unittest.TestCase):
    def test_character_transform(self):
        value = 'DEMO'.encode('utf-16le')
        start = 253
        swapped = b''.join(value[i:i+2][::-1] for i in range(0,len(value),2))
        encoded = bytes(x ^ ((start+i)&255) for i,x in enumerate(swapped))
        self.assertEqual(_decode_string(encoded,start), b'DEMO')
        with self.assertRaises(ValueError):
            _decode_string(b'x',start)

    def test_reject_unreviewed_build(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'test.dll'
            path.write_bytes(b'not a dll')
            with self.assertRaisesRegex(ValueError,'size mismatch'):
                read_default_material(path)
            path.write_bytes(bytes(SUPPORTED_SIZE))
            with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
                read_default_material(path)
