"""Resolve user-supplied CPS2 archive material without bundling any values."""
import json
import os
from pathlib import Path

FIELDS = {'XCTB_SEED_HEX': None, 'CTB2_KEY_HEX': 8, 'CTB2_IV_HEX': 8}


def config_path():
    override = os.environ.get('XCTB_LOCAL_MATERIAL_FILE')
    if override:
        return Path(override).expanduser()
    if os.name == 'nt':
        base = Path(os.environ.get('LOCALAPPDATA') or Path.home())
        return base / 'Tools-for-XCTB' / 'material.json'
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'tools-for-xctb' / 'material.json'


def parse_material(name, value, size=None):
    if name not in FIELDS:
        raise ValueError('Unknown local archive field: ' + name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Missing local archive material: ' + name)
    try:
        raw = bytes.fromhex(value)
    except ValueError:
        raise ValueError('Invalid hex for local archive material: ' + name) from None
    expected = FIELDS[name] if size is None else size
    if not raw or (expected is not None and len(raw) != expected):
        raise ValueError('Invalid byte length for local archive material: ' + name)
    return raw


def load_file():
    path = config_path()
    if not path.exists():
        return {}
    if not path.is_file():
        raise ValueError('Local archive material path is not a file')
    if os.name != 'nt' and path.stat().st_mode & 0o077:
        raise ValueError('Local archive material file must not be group/world accessible (chmod 600)')
    try:
        values = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ValueError('Unable to read local archive material JSON') from None
    if not isinstance(values, dict) or set(values) - set(FIELDS):
        raise ValueError('Invalid local archive material JSON fields')
    return values


def local_material(name, size=None):
    value = os.environ.get(name)
    if value is None:
        value = load_file().get(name)
    try:
        return parse_material(name, value, size)
    except ValueError as exc:
        if value is None:
            raise ValueError(f'{exc}. See docs/CPS2_SETUP.md or run python check_setup.py --help') from None
        raise
