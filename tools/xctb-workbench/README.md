# XCTB Workbench v0.4.5 RC4

Windows/Linux Python 3.10+ desktop utility with a headless CLI for editing CPS2 `.xctb` codeplugs. This is an engineering preview, not a replacement for all functions of CPS2. Use a genuine, existing default-protected `.xctb` as the structural baseline. No vendor software, binaries, or user radio data are included.

## Setup and launch

Extract the Workbench directory anywhere and launch it, or install it at `tools/xctb-workbench/` inside an existing `Tools-for-XCTB` checkout. In the repository layout, the root shared resolver is preferred. Standalone installations use the included Workbench-only fallback to read the same local configuration. Neither method ships, discovers, or fetches archive material. In the full checkout, follow `docs/CPS2_SETUP.md` and run `python check_setup.py --format xctb` before opening a codeplug.

Local material lookup order:
- `XCTB_LOCAL_MATERIAL_FILE` and `XCTB_SEED_HEX` environment variables (explicit env values take precedence over JSON)
- Windows: `%LOCALAPPDATA%\Tools-for-XCTB\material.json`
- Linux: `~/.config/tools-for-xctb/material.json` (or `$XDG_CONFIG_HOME/tools-for-xctb/material.json`)

Only `XCTB_SEED_HEX` is required for this editor. Other configuration fields are ignored in standalone mode. Ensure the JSON has commas between its top-level fields; malformed JSON fails with an actionable error. No generated material file is provided. Keep `material.json` out of the checkout, do not share it, and use mode `0600` or stricter on Linux/macOS. Setup checks only verify presence and format, not archive validity.

**Windows** (Python 3.10+ required; double-click `start-windows.cmd` or run in PowerShell from `tools/xctb-workbench`):
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**Linux** (install Tk support, e.g., `python3-tk`, first):
```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

## v0.4.5 RC4: bandwidth and bulk change builder

- Main grid: **Bandwidth (kHz)** directly after Mode. FM uses the stored CP_CHNLBWDTH value when the token explicitly identifies 12.5 or 25 kHz; unrecognized values display Unknown. DMR displays its fixed nominal 12.5 kHz and is not bandwidth-editable.
- FM bandwidth edits recognize the operator-confirmed CPS2 enum family: STR_12PT5KHZ = 12.5 kHz and STR_25KHZ = 25 kHz. Both options are available when either confirmed token establishes that family in the source. Other token families retain the conservative source-observed fallback. Unknown encodings remain read-only.
- Bulk edit: select all checked, FM-only or DMR-only targets, add each desired supported field, choose a value, and preview actual changes. All validated fields supported by at least one selected target are offered, with exact compatible target counts. The preview identifies partial-target fields. FM/DMR filters remain available for mode-specific options. Mixed values require explicit entry. Unavailable fields can be inspected with the Unavailable fields button. Name is single-record only; Zone uses Move checked; raw columns and mode conversion remain read-only.
- One atomic transaction, one Undo. No implicit save. Existing Save-as path remains unchanged. CSV template/import/export include bandwidth. Export honors the native Save As overwrite confirmation and replaces the old file only after the new CSV has been fully written. CSV templates and XCTB Save as retain their original no-overwrite behavior.
- The complete original 82-test suite has been restored and supplemented with 26 new tests. This Markdown guide is the current public documentation; the obsolete Word guide is not included in this GitHub handoff.

### RC4 digital change-set controls

Color code (0–15), RX group, single-call TX contact, IP Site Connect, time slot, in-call/admit criteria, private/data confirmed flags (verify CPS), enhanced privacy enabled/alias, RAS enabled/alias, plus all previously validated common and analog fields. The editor lists existing configured aliases only, never actual key values. Unknown privacy layouts, unsupported/missing fields, name, raw fields, and mode conversion are not edited. Mixed-mode admit criteria use the shared supported choices; select DMR-only to access DMR-specific admit criteria. Each batch validates and applies as one Undo.

## First-run workflow

- [ ] Open a known-good `.xctb` and select the radio band matching the model's limits before changing frequencies.
- [ ] Edit records via the spreadsheet grid (double-click editable cells, Enter/Apply to commit, Esc/Cancel to discard), details pane, or **Apply changes**.
- [ ] Clone an existing compatible record when adding entries; review inherited privacy, signaling, and template settings before saving.
- [ ] Manage ordered memberships via **Edit members…** (side-by-side current/available lists, search, multi-select, **Select all matching**, **Add selected**; one undoable transaction).
- [ ] Use **Check visible channels**, **Clear checks**, **All records** / **All fields** search, column/sort controls, **Full row**, **Sort contacts A–Z**, and **Bulk edit checked** (hidden checked rows stay selected and are reported before confirmation).
- [ ] Run **Move checked…**, **Delete checked…**, or **Delete entire zone** with reference/capacity checks and single-step undo.
- [ ] Use **CSV template…** (keeps row 1 headers, data on row 2, blank first instruction column) and **Import CSV…** to preview and apply UTF-8/BOM batch edits (`Action=update` with UUID, `Action=add` with compatible templates, `None` or `<clear>` for supported optional fields).
- [ ] Save as a **new** `.xctb` (existing files are never overwritten; dirty state tracks unsaved/unapplied edits, `Ctrl+S` applies and saves, undo history survives save).
- [ ] Open the output in stock CPS2 to verify fields and confirm on a spare radio after review.

## Key capabilities (v0.4.4 baseline + RC4)

| Area | Scope |
|---|---|
| General | Edit Radio Alias (1–16 printable chars) and Radio ID (1–16,776,415) with DBNode/XML mirror sync; talker alias, model, serial, and credentials stay untouched |
| Channels | Analog/digital RX/TX, FM bandwidth, power, timeout, CSQ/PL/DPL, DMR slot/color code, admit & digital in-call criteria, **IP Site Connect** (`CP_MLTSTPSNLTIND`, blank for analog), tentative `verify CPS` confirmed-call flags, privacy/RAS alias refs (no key creation/editing), clone, bulk edit, move, cascade delete |
| Zones & memberships | Normal-zone ordering, clone, add/move/delete; scan, roam, and receive-group editors; 16-slot scan/roam cap (fixed `Selected` slot first when designated-TX is Selected, leaving 15 channel slots); roam requires IP Site Connect on new digital candidates |
| Contacts & RX groups | Contact name/ID edits, **Two-tone contacts** (TX Tone A/B, format, strip PL/DPL), **Quick Call II systems** (Tone A/B/C/D, strictly from observed source pairs), persistent A–Z sort, digital RX groups |
| Capacity Plus & systems | Voice/data/site list names and RSSI, existing site/list refs, group list names; alias-only editing for other signaling/emergency/phone systems |
| Archive & CSV | Validated Save-as output preserving outer metadata and no-op bytes; UTF-8/BOM CSV export (formula-escaped) and previewed import; Tk UI (no browser UI) |

Conservative limits (16 scan/roam, 32 RX group, 160 zone) are not universal radio limits, and band ranges are operator-supplied. Unknown tones, unverified fields, missing templates, and over-capacity/incompatible changes are rejected or flagged rather than guessed or silently truncated.

## CLI

```sh
python cli.py input.xctb inventory > inventory.json
python cli.py input.xctb search "146.52" --group ConventionalPersonality --sort "RX frequency (MHz)" > matches.json
python cli.py input.xctb --band 136 174 apply plan.json edited.xctb
python cli.py input.xctb --band 136 174 csv-import edits.csv --preview
python cli.py input.xctb --band 136 174 csv-import edits.csv new.xctb
```

Plan JSON actions use real UUIDs from `inventory`:
- `edit` (`GeneralSettings` with `RC_RADIOALIAS_CPS` / `RC_SUBSCRIBERID_CPS`, or `ConventionalPersonality` changes)
- `bulk_edit` (strict common fields), `bulk_change_set` (explicit compatible target UUID lists per field), `sort_contacts`, `zone_order`, `move_channels`, `delete_channels`, `delete_zone`
- Conservative actions: `add`, `delete`, `members`, `move`, `reorder` (scan/roam membership IDs use zone-member records; see `Editor.member_choices()`)

## Tests

Run the public tests without a real codeplug or production material:

```powershell
Remove-Item Env:XCTB_TEST_SOURCE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The material tests generate random disposable test material and a synthetic archive in a temporary directory. No valid vendor material, real encrypted data, or personal codeplug information ships with the tests. The eight material tests now also run standalone using the fallback resolver. The full-checkout shared resolver remains preferred and must be tested in repository CI.

For optional real-archive regression testing only, set `XCTB_TEST_SOURCE` to a privately held compatible VHF `.xctb` (50 tests skip without it; do not commit archives, local configuration, exports or logs):

```powershell
$env:XCTB_TEST_SOURCE = 'C:\Radio\original.xctb'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

See `TEST_RESULTS.md` for execution notes and `PUBLIC_RELEASE_AUDIT.md` for the package privacy review. UI tests use widget stand-ins; rendered desktop verification is still pending. Runtime dependencies only; `unittest` is standard library.
