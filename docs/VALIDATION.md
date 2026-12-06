# Unified release validation

Checks performed on the merged and renamed source tree:

| Check | Result |
|---|---|
| Independent Python unit-test suites | 8/8 passed (62 tests) |
| Root launcher help invocations | 28/28 passed |
| HTML generator linked contact/channel/zone fixture | Both viewers passed |
| Optional local QCII reference | Source-only and reference-supplied modes passed |
| Chromium smoke test | Three generated HTML variants rendered and search accepted input without JavaScript exceptions |
| Public release file-type and literal local-config audit | No findings |
| Bundled CSV schema ZIPs | Six header-only files each; no data rows |

The Chromium smoke test loaded generated synthetic HTML through the browser's content API because local file navigation was restricted in the test environment. This checks rendering and basic JavaScript behavior, not every interactive control or every browser. The static HTML conversion guide is retained; its script-name references have been updated.

One stale test path in the imported CS711 package was corrected to match the actual converter filename. The private paging reference previously embedded in the Foundry viewer is no longer distributed; users can supply an optional local JSON reference instead.

Historical CPS acceptance described in component documents is not a new hardware test. No real radio was contacted, no new CPS GUI or radio-write test was run for the unified release, and no original uploaded repository was overwritten. The Foundry-to-XCTB workflow is not a complete automatic merger. The CPS1 migration backend is currently GEMSTONE-specific; SL300/PARADISE_LIGHT and MATRIX direct conversion implementations are not included as verified general-purpose converters.

Reproduce the offline tests with `python run_tests.py` and the file inventory check with `python audit_public_release.py`. The release audit is a screening aid, not a guarantee of complete redaction. Keep local inputs and outputs outside the repository.

## Local configuration revision

All eight test suites passed (65 tests), including synthetic encrypted XCTB, CTB2 and DBN decoding with disposable test material, wrong-material rejection, local config precedence and read-only inspection. Both existing HTML viewer tests passed. One real, privately supplied XCTB passed verification via all five decoder paths using locally supplied material; its input hash was unchanged. No real CTB2 or DBN archive was available for a new test. No new Chromium test or CPS/radio write test was performed in this revision. The earlier browser results above are historical. Existing conversion routes remain present, but no new full real-data conversion acceptance is claimed.

## Automatic local setup update

The exact reviewed DLL yielded all three expected format values, matching an independent reference byte for byte. The CLI saved a private 0600 configuration outside the checkout, verified a real default-protected XCTB before saving, and refused a second invocation against the existing configuration. No actual vendor binaries, extracted values, or private archive files are test fixtures in this repository. No new physical radio, CPS acceptance, or real CTB2/DBN test was performed.
