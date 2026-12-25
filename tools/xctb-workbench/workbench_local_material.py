"""Standalone fallback for the existing user-local XCTB configuration.

No default material, discovery, extraction, or network access. The full
repository's shared resolver takes precedence when installed.
"""
import json
import os
import re
import stat
from pathlib import Path

FIELD='XCTB_SEED_HEX'
MAX_CONFIG_BYTES=65536

def material_path():
    override=os.environ.get('XCTB_LOCAL_MATERIAL_FILE')
    if override:
        return Path(override).expanduser()
    if os.name=='nt':
        local=os.environ.get('LOCALAPPDATA')
        if not local:
            raise ValueError('LOCALAPPDATA is unavailable; set XCTB_LOCAL_MATERIAL_FILE')
        return Path(local)/'Tools-for-XCTB'/'material.json'
    base=os.environ.get('XDG_CONFIG_HOME')
    return (Path(base).expanduser() if base else Path.home()/'.config')/'tools-for-xctb'/'material.json'

def _parse(raw):
    if not isinstance(raw,str) or not re.fullmatch(r'[0-9a-fA-F]{12}',raw):
        raise ValueError('Invalid hex for XCTB_SEED_HEX: expected exactly 12 hexadecimal characters')
    return bytes.fromhex(raw)

def _unique_object(pairs):
    result={}
    for key,val in pairs:
        if key in result:
            raise ValueError('Invalid JSON: duplicate configuration field')
        result[key]=val
    return result

def local_material(field):
    if field!=FIELD:
        raise ValueError('Standalone Workbench only supports XCTB material')
    if field in os.environ:
        return _parse(os.environ[field])
    path=material_path()
    try:
        with path.open('rb') as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode):
                raise ValueError('Local material must be a regular file')
            if os.name!='nt' and stat.S_IMODE(st.st_mode)&0o077:
                raise ValueError('Insecure local material permissions; chmod 600 the material file')
            data=f.read(MAX_CONFIG_BYTES+1)
    except FileNotFoundError:
        raise ValueError('Missing local archive material: configure material.json or XCTB_SEED_HEX') from None
    except OSError:
        raise ValueError('Unable to read local archive material; check file permissions') from None
    if len(data)>MAX_CONFIG_BYTES:
        raise ValueError('Local material JSON exceeds size limit')
    try:
        config=json.loads(data.decode('utf-8-sig'),object_pairs_hook=_unique_object)
    except (UnicodeError,json.JSONDecodeError):
        raise ValueError('Invalid material.json JSON syntax; check commas and braces') from None
    if not isinstance(config,dict):
        raise ValueError('Invalid material.json JSON: expected an object')
    if field not in config:
        raise ValueError('Missing local archive material: configure XCTB_SEED_HEX')
    return _parse(config[field])
