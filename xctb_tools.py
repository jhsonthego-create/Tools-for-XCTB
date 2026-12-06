#!/usr/bin/env python3
"""Launch a bundled tool with its original CLI and current working directory."""
import sys, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
TOOLS={'decode': 'decode.py', 'check-setup': 'check_setup.py', 'extract-dbnode': 'tools/xctb/extract_dbnode.py', 'decode-xctb': 'tools/xctb/export-xctb/motorola_decoder.py', 'decode-cps2-embedded': 'tools/xctb/decode_cps2_embedded_xml.py', 'decode-rm-dbn': 'tools/xctb/decode_radio_management_dbn.py', 'view-radio': 'tools/xctb/build_radio_explorer.py', 'view-foundry': 'tools/radio-foundry/foundry-to-xctb/scripts/build_foundry_explorer.py', 'decode-ctb': 'tools/ctb/decode-ctb/ctb_inspect_decode_xml.py', 'prepare-ctb-config': 'tools/ctb/prepare-local-config/codeplug_prepare.py', 'xctb-to-ctb': 'tools/cps2-to-cps1/mototrbo_convert.py', 'xctb-to-rdb': 'tools/xctb/export-xctb/xctb_to_cs_rdb.py', 'xctb-to-rcdx': 'tools/xctb/export-xctb/xctb_to_hytera_rcdx.py', 'xctb-to-foundry': 'tools/xctb/export-xctb/xctb_to_foundry_csv.py', 'ctb-to-rdb': 'tools/ctb/export-ctb/ctb-to-rdb/ctb_to_cs_rdb.py', 'ctb-to-rcdx': 'tools/ctb/export-ctb/ctb-to-rcdx/ctb_to_hytera_rcdx.py', 'ctb-to-foundry': 'tools/ctb/export-ctb/ctb-to-foundry/ctb_to_foundry_csv.py', 'rdb-to-xctb': 'tools/connect-systems/rdb-to-xctb/cs711_to_xctb.py', 'rdb-to-xctb-complete': 'tools/connect-systems/rdb-complete-export/cs711_to_xctb.py', 'export-rdb': 'tools/connect-systems/rdb-complete-export/export_cs711.py', 'rcdx-to-xctb': 'tools/hytera/rcd-rcdx-to-xctb/hytera_to_xctb.py', 'decode-rcd': 'tools/hytera/rcd-rcdx-to-xctb/hytera_rcd_decode.py', 'export-rcdx': 'tools/hytera/rcd-rcdx-to-xctb/hytera_extract.py', 'foundry-preflight': 'tools/radio-foundry/foundry-to-xctb/scripts/rf_preflight.py', 'foundry-audit': 'tools/radio-foundry/foundry-to-xctb/scripts/audit_xctb_merge.py', 'xctb-roundtrip': 'tools/radio-foundry/foundry-to-xctb/scripts/xctb_roundtrip.py', 'decode-foundry-xctb': 'tools/radio-foundry/foundry-to-xctb/scripts/decode_xctb_with_dbnode.py', 'inspect-ctb': 'tools/cps2-to-cps1/inspect_ctb.py', 'plan-destination': 'tools/cps2-to-cps1/dbnode_plan.py', 'export-dbnode': 'tools/cps2-to-cps1/dbnode_export.py', 'inspect-private-fields': 'tools/radio-foundry/foundry-to-xctb/scripts/privacy_inventory.py'}

def main():
    args=sys.argv[1:]
    if not args or args[0] in ('-h','--help','list'):
        print('Usage: python xctb_tools.py TOOL [original tool arguments]')
        for name in sorted(TOOLS): print(f'  {name:26} {TOOLS[name]}')
        return 0
    name=args[0]
    if name not in TOOLS:
        print(f'Unknown tool: {name}. Run with --help.',file=sys.stderr); return 2
    return subprocess.call([sys.executable,str(ROOT/TOOLS[name]),*args[1:]])
if __name__=='__main__': raise SystemExit(main())
