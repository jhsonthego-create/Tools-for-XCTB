# LLM engineering handoff

## Scope and source layout

This is the unified public source collection for conventional MOTOTRBO and cross-radio programming. Five public ZIPs were merged. Original converter variants remain isolated because their models, dependencies and assumptions differ. Root `xctb_tools.py` dispatches to existing CLIs. See README for the route matrix. No private operational fixtures are distributed; supply them locally if needed and never commit their outputs.

## Archive layers and regression rules

- CPS2 XCTB default protection: wrapper verification, decrypted MatrixRadio XML, embedded DBNode raw DEFLATE, identity and UUID references. CTB2 is a separate older CPS2 format, not CPS1 CTB. Some decoders accept different archive versions or protection modes; see each tool's help.
- CPS1 CTB donor migration: GEMSTONE is the implemented direct backend in the public derivative; use compatible populated donor XML or CTB and authorized local config. Preserve hardware/model and authorization partitions. Maintain native member types and destination-native enumeration values. Three historical Error #1106 fixes: `CP_TXCOMPUDPIPHEADEN` NONE→0; `CP_LOCATIONDATADELIVERYMODE` FOLLOW_CALL_DATA_SETTING→FOLLOW_DEVMEDFORINDDATACALL; `CP_CBCHANNEL` NONCBCHANNEL→0. Apply only where the destination schema supports them. Final archive must end at `</ARCHIVE>` without terminal LF or CRLF. Do not change internal line endings needlessly.
- Historical XPR5550 V2 donor migration opened in CPS16; this was not a test of every model nor of this newly merged distribution. MATRIX and PARADISE_LIGHT direct conversion are outstanding for this public backend. An SL300 experimental file opened in CPS, but over-capacity radio writing failed; keep 4-character contact and 12-character channel aliases in planning, and respect the actual donor limits. Zone/list lengths require independent model validation. Never equate declared capacity with physical storage.
- Native list members need valid references and model-specific uniqueness. Keep source order, aliases, frequencies, tone types, contact and list associations. Report all unmapped fields or capacity issues rather than silently omitting data.
- Hytera and Connect Systems writers need genuine compatible donors; never assume binary layouts are interchangeable. Review all unknown signaling and donor-specific settings. Foundry CSV→XCTB is a preflight/audit/roundtrip workflow with a detailed merge specification, not an automated complete importer.

## HTML and tooling

`tools/xctb/build_radio_explorer.py` builds an offline linked radio-management/codeplug explorer. `tools/radio-foundry/foundry-to-xctb/scripts/build_foundry_explorer.py` builds the Foundry-specific viewer. The bundled static guide remains `tools/radio-foundry/foundry-to-xctb/index.html`. Do not merge the generators just because they have overlapping features. The Foundry explorer no longer embeds a site-specific QCII table; the optional `--qcii-reference` argument accepts a private JSON table, with source-only QCII records displayed when no table is supplied. Keep generated HTML local; it embeds actual radio data.

## Next work

1. Run the isolated unit tests and CLI checks, then test representative model-specific donors locally in CPS.
2. Complete the Foundry DBNode merge implementation from its specification; add synthetic record/reference tests and confirm actual CPS acceptance.
3. Extend CPS1 supported donor archive families only after structural and format checks, then regression-test capacity and list reference validation.
4. Keep route-specific reports private; use only synthetic examples in public releases. Update docs and renamed-path mappings when refactoring.

The public archive omits vendor binaries, local credentials, personal records and real radio files. All CPS2 archive material is now loaded lazily by `cps2_local_material.py`, from local environment or a private JSON file. Do not reintroduce actual values into source, docs, examples or HTML. `decode.py` selects XCTB/CTB2/DBN/MatrixRadio XML; `check_setup.py` checks configuration without echoing values. See `CPS2_SETUP.md` for verified assembly identifiers and limitations. Preserve the scope and limitations of each component; no new conversion engine is claimed in this merge.

## Verified local DLL setup update

`check_setup.py --from-dll PATH` uses `cps2_dll_setup.py` to read the three reviewed default archive fields from one exact SHA-256-pinned DLL. A real XCTB passed `--verify-archive` before local configuration publication. Unknown builds and existing configurations are refused. Do not publish extracted values or vendor files; do not infer compatibility with other builds or user-protected archives.
