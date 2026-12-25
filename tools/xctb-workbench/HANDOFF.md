# XCTB Workbench — GitHub integration handoff

**Baseline:** Workbench v0.4.4; continuation candidate v0.4.5 RC4 (December 25, 2026).  
**Target:** existing Tools-for-XCTB repository, `tools/xctb-workbench/`.  
**Scope:** offline editing of existing, supported default-protected CPS2 XCTB files.

## Installation / merge checklist

- [ ] Extract this ZIP at the root of the existing Tools-for-XCTB checkout. The archive contains only `tools/xctb-workbench/`; do not replace other tools, setup scripts, or repository documentation.
- [ ] Keep the existing root `cps2_local_material.py`, `check_setup.py`, and `docs/CPS2_SETUP.md`. The Workbench prefers that shared resolver in the repository layout and includes a standalone-only fallback to the same user-local configuration.
- [ ] Add a link to `tools/xctb-workbench/README.md` in the root README and update LICENSES.md if the repository maintains a per-tool license inventory. Retain the Workbench MIT LICENSE.
- [ ] The historical root .gitignore ignores all CSVs. Add only `!/tools/xctb-workbench/CSV_Import_Template.csv` so the one-row blank template can be tracked; keep data exports ignored.
- [ ] The historical root audit rejects .cmd and .csv files. Make exactly two path-specific exceptions for `tools/xctb-workbench/start-windows.cmd` and `tools/xctb-workbench/CSV_Import_Template.csv`. Require the latter to contain exactly one header row. Do not broaden the global allowlist or ignore private file types.
- [ ] Root `run_tests.py` already discovers `tools/**/tests`: no runner rewrite needed. Ensure CI installs compatible versions (Workbench requires cryptography >=42 and lxml >=4.9; the existing root cryptography upper bound remains unchanged) and Python Tk support. Run `python run_tests.py` and the public audit before committing.
- [ ] Review the Git diff and verify the staged tree is free of codeplug archives, material.json, vendor binaries, private output, logs, and user-specific fixtures.
- [ ] Perform stock CPS open/save/reopen and rendered desktop checks with authorized local archives. Do not commit test archives or their local material.
- [ ] Commit and publish only after those checks; this delivery does not modify GitHub.

## RC4 mixed-mode bulk change set

RC3 listed the intersection of supported fields only. RC4 keeps the legacy strict bulk_edit API but adds bulk_change_set with explicit compatible target UUIDs per field, atomic validation, preview and single Undo. The GUI shows all available validated fields and counts (including the requested digital settings), and exposes an unavailable-fields explanation. The exact approved aliases and reference IDs are validated using existing editor constraints; no key values are handled. No archive codec, material resolver, CSV, or Save-as changes. Eight added synthetic/controller tests passed.

## RC3 standalone launch correction

The user reported the shared-resolver-missing error when launching from an arbitrary standalone directory. Workbench now prefers the shared resolver in the documented repository layout and otherwise uses workbench_local_material.py, which reads the same local configuration, never generates or ships production material, and accepts only the XCTB field. JSON syntax errors are explicit and do not echo the secret. The full repository resolver's errors are not hidden by fallback. The core codec's algorithm and Save-as behavior remain unchanged. Standalone application and tests may now be extracted anywhere. See TEST_RESULTS.md for new validation.

## Restored public tests and privacy review

All nine recovered source-test modules matched the original v0.4.4 handoff exactly before adaptation. The recovered suite had 82 cases; 15 additional cases bring discovery to 97. In the isolated Workbench package: 39 passed and 58 skipped (50 private archive-dependent; eight shared-resolver integration tests); no failures. This was historical RC2 evidence; RC3 removes that standalone dependency and runs the material tests using the fallback. In a full checkout the eight integration cases must run. The former duplicate-name rollback test now verifies rename rejection; a new synthetic test independently verifies rollback after the first row has already changed.

No production secret, real codeplug, private CSV, user identity, known personal path, or external binary is included. Synthetic material tests generate temporary random values, not actual vendor keys. The historical Word guide has been left out of this GitHub-oriented package in favor of the updated Markdown guide. See PUBLIC_RELEASE_AUDIT.md before publishing.

## RC2 corrections

Operator exports confirm FM bandwidth tokens STR_12PT5KHZ and STR_25KHZ. Both choices are enabled for that confirmed family, including single-bandwidth source files. CSV export honors the Windows native overwrite confirmation and uses a same-directory staged replacement; no change to XCTB save protection. Thirteen synthetic and controller tests passed. See TEST_RESULTS.md.

## RC1 delta and release gates

The supplied public 7z was verified 14/14 against its manifest. This package restores the intended tools/xctb-workbench layout; shared repository resolver and setup files are still external. The original 82-test suite has now been restored from the separately provided test archive. The bulk builder supports all existing validated common channel fields, with explicit FM/DMR target filters, and excludes Name, raw/unknown fields, and Mode conversions. Bandwidth recognizes the operator-confirmed STR enum pair; other token families remain source-observed. The two exported values are confirmed; validate genuine XCTB open/save/reopen in stock CPS before release. Render the UI on Windows/Linux and exercise preview/back/cancel/apply/undo and Save as. Merge and rerun the restored tests in the full repository before committing. The original 7z remains unchanged in Library.

## Configuration contract (unchanged from repository)

From repo root: `python check_setup.py --format xctb`. Follow the existing setup guide if it reports missing material. The Workbench reads `XCTB_SEED_HEX` from the existing shared resolver when available in the repository layout, otherwise from the same user-local file through its standalone fallback. It never supplies a default or discovers material.

- Windows: `%LOCALAPPDATA%\Tools-for-XCTB\material.json`
- Linux/macOS: `~/.config/tools-for-xctb/material.json`, honoring `XDG_CONFIG_HOME`
- Existing overrides: `XCTB_LOCAL_MATERIAL_FILE`, `XCTB_SEED_HEX` (environment field takes precedence).
- POSIX permissions: 0600 or stricter; Windows: private profile ACL.
- Use your own local material. No valid values are shipped in examples or tests.

Read material lazily when opening a supported archive; the application can launch without a configured value. The document retains the same seed for encryption during its session. The save path verifies the result by reopening before publication; changed or incorrect local material fails rather than publishing an unverified archive.

## Architecture / maintained contract

| Module | Responsibility |
|---|---|
| app.py | Tk UI, open/save/close flow, editable grid, selection, member dialogs |
| editor.py | Validated transactions, XML records, references, undo, verified save |
| grid.py | Search, sorting, masked raw fields, editable cells, CSV projection |
| csv_import.py | CSV template, validation, preview and transactional import |
| xctb_core.py | Archive read/rebuild, preservation and checksum verification, material resolver selection |
| workbench_local_material.py | Standalone fallback for user-supplied local XCTB configuration; no embedded material |
| cli.py | Offline inventory, search, plan application and CSV operations |
| tests/ | Public synthetic/controller tests plus optional locally supplied real-archive regressions |

Programming behavior preserves the v0.4.4 baseline plus the RC2 changes: editable channels, contacts/systems, general alias/ID, zone membership and bulk movement/deletion; scan/roam cascade cleanup, 16-slot list limit and Selected handling; IP Site Connect filtering and CSV support; Quick Call II tone edits using observed pairs; search/sort all fields and checked bulk edits; contact persistent A–Z order; CSV preview and explicit save; dirty-state prompt and no source overwrite. Existing configured privacy/RAS references remain supported; key creation and values are outside the editor UI. No live radio control, firmware, licensing, or vendor software is included.

## Run locally

Windows: open `tools/xctb-workbench/start-windows.cmd` (requires Python 3.10+). Linux: install Python Tk, set up a virtual environment, install requirements.txt, then run `python app.py` from this directory. Refer to README.md for CLI usage and exact commands.

Public test run: from this directory, unset any private sample reference and run `python -m unittest discover -s tests -v`. The suite is compatible with the existing root runner, which injects disposable test values. Tests with XCTB_TEST_SOURCE require an operator-supplied compatible test file and correctly configured local material; run those directly from this directory rather than through the root synthetic runner. Some tests expect a representative VHF codeplug with populated digital and analog channels, contacts, Quick Call II, scan and roam lists. See TEST_RESULTS.md for actual verification and limitations.

## Continuation instructions

Treat this as an integration release candidate, not a new codec or a production-ready radio-programming release. Keep existing behavior and dependencies unless there is a documented requirement to change them. Follow the repository setup contract; do not embed archive material. For each change, review the complete open/edit/save/reopen path, test success and failure, compare with the baseline, and record any remaining hardware or stock-CPS validation. Use separate temporary copies for all test outputs. Do not silently reduce required functionality.
