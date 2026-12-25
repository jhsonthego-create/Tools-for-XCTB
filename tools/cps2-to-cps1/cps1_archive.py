"""Local CPS1 GEMSTONE archive backend. Uses only an existing user-supplied CFG.
No credential discovery, key export, CPS patches, or radio connections.
"""
from __future__ import annotations
import base64
import configparser
import zlib
from pathlib import Path
from lxml import etree
from cryptography.hazmat.primitives import hashes, padding, serialization
from cryptography.hazmat.primitives.asymmetric import padding as rsa_padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.exceptions import InvalidSignature

BOM = b'\xef\xbb\xbf'
MAX_XML = 128 * 1024 * 1024

def parse(raw):
    if len(raw) > MAX_XML: raise ValueError('XML size limit exceeded')
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    root = etree.fromstring(raw, parser=parser)
    if root.getroottree().docinfo.doctype: raise ValueError('DOCTYPE is not supported')
    return root

def b64(text):
    return base64.b64decode(''.join(text.split()), validate=True)

def pub_numbers(signature):
    if signature.tag != 'SIGNATURE' or signature.findtext('VERSION') != '1.0':
        raise ValueError('Unsupported signature structure')
    n = int.from_bytes(b64(signature.findtext('RSAKeyValue/Modulus') or ''), 'big')
    e = int.from_bytes(b64(signature.findtext('RSAKeyValue/Exponent') or ''), 'big')
    return rsa.RSAPublicNumbers(e, n)

class ArchiveBackend:
    def __init__(self, config: Path):
        cfg = configparser.ConfigParser(interpolation=None)
        try:
            with config.open('r', encoding='utf-8-sig') as f: cfg.read_file(f)
            c = cfg['codeplug']; self.key = b64(c['key']); self.iv = b64(c['iv'])
            if 'signing_password' in c:
                key, cert, _ = pkcs12.load_key_and_certificates(b64(c['signing_key']), b64(c['signing_password']))
                if cert is None or not isinstance(key, rsa.RSAPrivateKey) or cert.public_key().public_numbers() != key.public_key().public_numbers():
                    raise ValueError('Invalid signing certificate')
            else:
                key = serialization.load_pem_private_key(c['signing_key'].encode('ascii'), password=None)
            if not isinstance(key, rsa.RSAPrivateKey) or len(self.key) not in (16,24,32) or len(self.iv) != 16:
                raise ValueError('Invalid archive configuration')
            self.signer = key
            self.public = key.public_key().public_numbers()
        except Exception as exc:
            raise ValueError('Invalid or unsupported local codeplug.cfg; details withheld') from exc
        self.donor = None
        self.outer_attributes = None

    def decode(self, raw: bytes, *, establish_donor=False):
        if not raw.rstrip(b'\r\n').endswith(b'</ARCHIVE>'):
            raise ValueError('Unsupported archive ending')
        a = parse(raw)
        radio = a.find('RADIO')
        if a.tag != 'ARCHIVE' or a.get('TYPE') != 'GEMSTONE' or radio is None or len(a) != 1 or radio.get('VERSION') != '1' or radio.get('ENCODING') != 'Base64':
            raise ValueError('Expected GEMSTONE RADIO version 1/Base64')
        ct = b64(radio.text or '')
        if not ct or len(ct)%16: raise ValueError('Invalid ciphertext alignment')
        dec = Cipher(algorithms.AES(self.key), modes.CBC(self.iv)).decryptor()
        padded = dec.update(ct)+dec.finalize()
        u = padding.PKCS7(128).unpadder(); compressed = u.update(padded)+u.finalize()
        z = zlib.decompressobj(31)
        try:
            signed = z.decompress(compressed, MAX_XML+1)
        except zlib.error as exc:
            raise ValueError("Invalid GZIP payload") from exc
        if len(signed)>MAX_XML or not z.eof or z.unused_data or z.unconsumed_tail:
            raise ValueError('Invalid/oversized GZIP member')
        if not signed.startswith(BOM): raise ValueError('Missing payload BOM')
        i = signed.rfind(b'<SIGNATURE>')
        if i < len(BOM): raise ValueError('Missing signature')
        payload = signed[len(BOM):i]; sig = parse(signed[i:]); public = pub_numbers(sig)
        if public != self.public: raise ValueError('Archive signer does not match existing local signing configuration')
        try:
            public.public_key().verify(bytes.fromhex(sig.findtext('DIGEST') or ''), payload.decode('utf-8').encode('utf-16-le'), rsa_padding.PKCS1v15(), hashes.SHA1())
        except InvalidSignature as exc: raise ValueError('Archive signature verification failed') from exc
        root = parse(payload)
        if root.tag != 'LTD_CODEPLUG': raise ValueError('Expected LTD_CODEPLUG payload')
        if establish_donor:
            self.donor = root
            self.outer_attributes = dict(a.attrib)
        return etree.tostring(root, encoding='UTF-8', pretty_print=True)

    def encode(self, xml: bytes):
        if self.donor is None: raise ValueError('A verified original donor archive is required first')
        root = parse(xml)
        # Guard donor-native identity and security partition. Do not allow arbitrary archive signing.
        def canonical(node):
            if node is None: raise ValueError('Missing security partition')
            return (node.tag, sorted(node.attrib.items()), node.text if node.text and node.text.strip() else '', tuple(canonical(c) for c in node))
        if root.tag != self.donor.tag or root.attrib != self.donor.attrib or canonical(root.find('SECURITY_PARTITION')) != canonical(self.donor.find('SECURITY_PARTITION')):
            raise ValueError('Donor schema or security partition changed')
        # Match original encoder: serialize UTF-8; signature over UTF-16LE representation.
        payload = etree.tostring(root, encoding='UTF-8', xml_declaration=False)
        signature = self.signer.sign(payload.decode('utf-8').encode('utf-16-le'), rsa_padding.PKCS1v15(), hashes.SHA1())
        s = etree.Element('SIGNATURE'); etree.SubElement(s,'VERSION').text='1.0'; etree.SubElement(s,'DIGEST').text=signature.hex().upper()
        pk = etree.SubElement(s,'RSAKeyValue')
        for name,num in [('Modulus',self.public.n),('Exponent',self.public.e)]:
            etree.SubElement(pk,name).text=base64.b64encode(num.to_bytes((num.bit_length()+7)//8,'big')).decode('ascii')
        signed=BOM+payload+etree.tostring(s,encoding='UTF-8')
        z=zlib.compressobj(wbits=31); compressed=z.compress(signed)+z.flush()
        p=padding.PKCS7(128).padder(); padded=p.update(compressed)+p.finalize()
        enc=Cipher(algorithms.AES(self.key),modes.CBC(self.iv)).encryptor(); ct=enc.update(padded)+enc.finalize()
        a=etree.Element('ARCHIVE',attrib=self.outer_attributes); radio=etree.SubElement(a,'RADIO',VERSION='1',ENCODING='Base64');radio.text=base64.b64encode(ct).decode('ascii')
        result=etree.tostring(a,encoding='UTF-8',xml_declaration=False)
        if not result.endswith(b'</ARCHIVE>'): raise ValueError('Invalid archive EOF')
        return result
