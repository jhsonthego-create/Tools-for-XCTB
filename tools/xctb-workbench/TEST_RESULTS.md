# v0.4.5 RC4 mixed-mode bulk change set — 2026-12-25

108 discovered; 58 passed, 50 skipped (private real XCTB source not provided), zero failures. Eight new tests cover all 13 requested digital fields, mode-scoped union and explicit target counts, legacy common-field behavior retained by prior tests, single undo after multi-mode application, non-mutating preview, late-row rollback, missing/unknown layout exclusion, multiple security settings applied together, invalid alias rejection, and mocked widget choices. Actual rendered GUI and genuine stock CPS2 save/reopen remain outstanding. No secret or personal material used or included.

---

# v0.4.5 RC3 standalone correction — 2026-12-25

100 discovered, 50 passed, 50 skipped (private genuine codeplug not provided), zero failures. The eight original material tests now execute in standalone mode using temporary randomized synthetic material; verified round-trip, missing and malformed configuration, invalid hex, permissions, precedence, wrong material, and failed reconstruction cleanup. Additional standalone tests verify shared resolver preference/no error masking, missing comma rejection without echoing secret, and simulated Windows default location. The user’s actual material was never used in the tests or written to this package. Actual Windows launch/GUI and genuine CPS2 validation remain pending. No existing cryptographic algorithm or source-overwrite behavior was changed.

---

# Restored public suite — v0.4.5 RC2 handoff (2026-12-25)

All nine recovered source modules matched the original v0.4.4 handoff before adaptation. Recovered tests use operator-supplied fixtures or generated test records. No real codeplug or production material was supplied to or used by this run.

| Discovery / outcome | Count |
|---|---:|
| Original test cases restored | 82 |
| New test cases (including RC1 and RC2) | 15 |
| Total discovered | 97 |
| Passed | 39 |
| Skipped: no authorized private XCTB fixture | 50 |
| Skipped: shared root resolver missing | 8 |
| Failed/errors | 0 |

Command: python -m unittest discover -s tests -v (private material and fixture environment variables unset). Python compilation and CLI help also passed. An initial unguarded standalone run reported four failures and three errors caused by the absent shared resolver; the eighth material test passed for the wrong reason. The resolver-dependent class now explicitly skips only when that file is absent, and a separate test verifies the standalone fails-closed error. Full-repository integration remains mandatory. The historical rename test was updated to reflect the now-prohibited bulk rename; the replacement rollback test forces a second-row error *after* first-row mutation and checks full restoration. No application source changes were made for this handoff.

The 39 passes are current-run evidence, not a claim that all 97 passed. The previous historical results are retained below. See PUBLIC_RELEASE_AUDIT.md for privacy boundaries.

---

# v0.4.5 RC2 validation — 2026-12-25

Two private operator-provided exports each contain one FM row with STR_12PT5KHZ and one FM row with STR_25KHZ under Raw / CP_CHNLBWDTH. Only these field values were used; no private CSVs are bundled.

13/13 tests passed (7 prior plus 6 new): correct enum projection, single-bandwidth source switching both directions and Undo, unknown encoding rejection, default export no-overwrite, confirmed replacement, simulated locked-file failure preservation and temporary-file cleanup, mocked GUI confirmation/cancel path. Actual Windows native dialog, genuine XCTB Save as/reopen, rendered GUI and stock CPS remain untested. The shared material resolver and archive codec are unchanged.

---

# v0.4.5 RC1 validation — 2026-12-25

New tests executed locally with Python 3.12.16, lxml and cryptography: **7/7 passed** using synthetic XML records and the real editor's validation, preview, undo, CSV and grid functions. Verified grid column order, digital read-only bandwidth, analog edits using explicit example tokens, no bulk rename, mixed-mode field intersection, preview without live mutation, all-or-nothing rejection of invalid edits, single undo and CSV application. Python compilation and CLI help also passed. These example tokens are synthetic, not verified Motorola enum mappings.

Not tested: rendered Tk UI (no display available), authentic XCTB save/reopen, stock CPS, physical radio, actual Windows material resolver behavior. Original 82-test suite and resolver absent in provided archive. Prior historical evidence follows unchanged. No repository publication or live radio operations.

---

# Workbench GitHub integration validation — 2026-12-25

## Verified

| Check | Result |
|---|---|
| Base source against original v0.4.4 release ZIP | app, editor, grid, CSV importer, codec, CLI and CSV template matched before adaptation |
| Programming behavior comparison | app.py, editor.py, grid.py, csv_import.py, CSV template, launcher, license and requirements unchanged byte-for-byte |
| Shared setup contract | Provided setup instructions and checker matched the existing repository snapshot exactly; used its unmodified material resolver for tests |
| Public tests | 82 discovered; 32 passed and 50 skipped (requires private archive) |
| Synthetic/local configuration tests | 8 passed: missing/invalid/malformed material, file permissions, precedence, wrong material, round trip, failed verification cleanup |
| Repository runner | Existing run_tests.py discovered Workbench suite; 32 passed, 50 skipped; no failed suites in isolated Workbench integration check |
| Targeted v0.4 after final changes | 7/7: bulk cascade/delete, exact no-op CSV roundtrip, bulk move, zone deletion, CSV update/undo, stale preview rejection, editable-cell roundtrip |
| CLI with genuine local archive | Inventory completed and parsed; output retained only in test process |
| CLI without configuration | Nonzero return and actionable missing-material error, no traceback |
| Prior single-file archive, real-data suites | v0.3: 12/12; v0.4.1: 14/14; v0.4.2: 5/5; v0.4.3: 5/5; v0.4.4: 4/4 (includes controller tests) |

Test environment: Linux, Python 3.12.16, cryptography 50.0.0, lxml 6.1.1. The material was stored in a temporary private configuration outside the checkout for archive tests. The real source, local material, outputs and actual archive logs are not distributed. Public tests require neither a supplied real archive nor valid vendor material.


Not a production-ready claim. No RF or USB operations performed.

## Existing repository integration verification — 2026-12-24

The v0.4.4 handoff was merged into the supplied `Tools-for-XCTB-main` source tree at the documented `tools/xctb-workbench/` path. The existing root `cps2_local_material.py`, `check_setup.py`, and `docs/CPS2_SETUP.md` were retained; the Workbench continues to resolve its seed through the shared root resolver. The root README and license inventory now link the Workbench. The root dependency floor was raised to `cryptography>=42,<48`, matching the Workbench requirement without widening the existing upper bound. The public-release audit allows only the exact Workbench launcher and one-header CSV template paths. A GitHub Actions workflow was added for Windows and Ubuntu on Python 3.10 and 3.12.

| Check | Result |
|---|---|
| Repository test runner (`python run_tests.py`) | All suites passed; 82 Workbench tests discovered, 32 passed and 50 skipped because no operator-supplied real XCTB fixture was provided; no failed suites |
| Public release audit | Passed: 0 findings |
| Workbench CLI help | Passed |
| Python bytecode compilation | Passed for Workbench modules and tests |
| Repository checksum manifest | Regenerated and verified: 160 file entries, no mismatches |
| Shared setup check | Ran without local material; correctly reported `XCTB_SEED_HEX` not ready and exited nonzero. No material was created or bundled. |
| Private-data inventory | No `.xctb`, `.ctb`, `.dbn`, `material.json`, DLL, EXE or log files found in the release tree |

Integration test environment: Linux, Python 3.13.5, cryptography 46.0.4, lxml 6.1.1. The local test runner completed; the GitHub Actions workflow was authored but could not be executed against GitHub from this environment.

Still outstanding: operator-supplied real-archive regression tests, rendered desktop testing on Windows/Linux, stock CPS2 open/save/reopen validation, and physical radio validation. This ZIP is a source integration release, not evidence of those external validations.
