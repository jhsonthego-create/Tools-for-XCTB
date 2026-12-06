"""Read only the default archive-format material from a verified local CPS DLL.
No vendor code is executed, no values are embedded, and user passwords are not read.
This profile is deliberately restricted to the exact reviewed assembly build.
"""
import hashlib
from pathlib import Path

DLL_NAME = 'Motorola.CommonCPS.RadioManagement.ConfigManagement.dll'
# Profile derived from the reviewed assembly's CLR metadata and method bodies.
# This digest identifies the vendor build, not a user or radio file.
# 2.159
SUPPORTED_SHA256 = '044bcca3c33c90d435bc820d912a6929d5dd27a2bae3cca7364ea0f91f9ec386'
SUPPORTED_SIZE = 1402640
_CTOR = 0x45630
_HELPER = 0x107e50
_USER_STRINGS = 0x13f3cc
_USER_STRINGS_SIZE = 29360
_FIELDS = (
    ('XCTB_SEED_HEX', 166, 6),
    ('CTB2_KEY_HEX', 185, 8),
    ('CTB2_IV_HEX', 204, 8),
)


def _decode_string(encoded, start):
    """Reverse the reviewed helper's character transformation."""
    if len(encoded) % 2:
        raise ValueError('Malformed CLR string')
    mixed = bytes(value ^ ((start + i) & 255) for i, value in enumerate(encoded))
    return b''.join(mixed[i:i+2][::-1] for i in range(0, len(mixed), 2)).decode('utf-16le').encode('ascii')


def read_default_material(path):
    """Extract the three known format fields from the exact supported DLL only."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size != SUPPORTED_SIZE:
        raise ValueError('Not the reviewed CPS/RM DLL build (file size mismatch)')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SUPPORTED_SHA256:
        raise ValueError('Unsupported CPS/RM DLL build (SHA-256 mismatch); no extraction attempted')
    ctor = raw[_CTOR:_CTOR+224]
    helper = raw[_HELPER:_HELPER+125]
    heap = raw[_USER_STRINGS:_USER_STRINGS+_USER_STRINGS_SIZE]
    # Read the helper's operands from the local DLL rather than embedding its values.
    if ctor[0] != 0x20 or helper[7] != 0x20:
        raise ValueError('Unexpected initializer shape')
    start = int.from_bytes(helper[8:12], 'little') + int.from_bytes(ctor[1:5], 'little')
    for i in (14, 21, 28, 35, 42):
        if helper[i] != 0x20:
            raise ValueError('Unexpected helper operand')
        start += int.from_bytes(helper[i+1:i+5], 'little')
    result = {}
    for name, pos, length in _FIELDS:
        if ctor[pos] != 0x72 or ctor[pos+4] != 0x70:
            raise ValueError('Unexpected CLR user-string reference')
        index = int.from_bytes(ctor[pos+1:pos+4], 'little')
        if index >= len(heap) or heap[index] != length * 2 + 1:
            raise ValueError('Unexpected CLR user-string size')
        value = _decode_string(heap[index+1:index+1+length*2], start)
        if len(value) != length:
            raise ValueError('Unexpected default format field length')
        result[name] = value.hex()
    return result
