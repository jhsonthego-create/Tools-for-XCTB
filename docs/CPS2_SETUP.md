# CPS2 and Radio Management local setup

## What is required

Python 3.10+ and `python -m pip install -r requirements.txt`. The decoder runtime does not load Motorola assemblies or run Motorola executables. This distribution deliberately does not include vendor archive material. An encrypted input requires locally supplied, authorized format configuration. A user-protected XCTB requires its actual archive password; use `--prompt-password`. No password recovery is provided. Already decoded MatrixRadio XML and raw DBNode XML workflows do not require archive material.

| Input | Local material | Decoder |
|---|---|---|
| Default-protected XCTB | `XCTB_SEED_HEX` (nonempty bytes; the historical reference used six bytes) | `python decode.py radio.xctb --pretty` |
| User-protected XCTB | Actual user password; no default seed required by the password-aware decoder | `python decode.py radio.xctb --prompt-password --pretty` |
| CTB2 | `CTB2_KEY_HEX` and `CTB2_IV_HEX` (eight bytes each) | `python decode.py radio.ctb2 --pretty` |
| Standalone RM DBN | Same legacy-format local key/IV configuration as CTB2 in the supported implementation | `python decode.py radio.dbn --pretty` |
| MatrixRadio XML | None | `python decode.py radio.xml --pretty` |
| MatrixRadio XML, extract only DBNode | None | `python xctb_tools.py extract-dbnode radio.xml` |

CPS1 CTB is a different archive format; see `tools/cps2-to-cps1/LOCAL_CONFIGURATION.md` for its donor and local configuration requirements.

## Verified automatic local setup

The reviewed `Motorola.CommonCPS.RadioManagement.ConfigManagement.dll` contains `FileCryptographyConstants`, `FileCryptographyBase`, `BinaryFileDecryptionStrategy`, and `ComputeAesEncryptionKey`. The default archive fields are `ConfigCryptoAesInput`, `ConfigCryptoKey`, and `ConfigCryptoVI`. Static metadata and initializer analysis verified the fields against the independent decoder reference. The exact assembly build is identified by its SHA-256 in `cps2_dll_setup.py`; it is 1,402,640 bytes. The assembly's metadata version is not a reliable CPS release identifier.

Use the DLL from your own lawfully obtained CPS/RM installation. The setup tool does not execute vendor code or require .NET, does not print recovered values, and rejects any unreviewed DLL before extraction. It reads only the three reviewed default format fields. It does not recover user passwords. No DLL or recovered archive values are included in the repository.

```sh
python -m pip install -r requirements.txt
python check_setup.py --from-dll "/path/to/Motorola.CommonCPS.RadioManagement.ConfigManagement.dll"
```

For stronger setup verification, provide a local archive (repeat the option for multiple files):

```sh
python check_setup.py --from-dll "/path/to/Motorola.CommonCPS.RadioManagement.ConfigManagement.dll" --verify-archive radio.xctb
```

Archive verification occurs before creating the private configuration; a failed check leaves the configuration unwritten. Existing configuration is never overwritten. The tool passed extraction from the exact reviewed DLL and read-only verification of a real default-protected XCTB. CTB2 and DBN decoder paths have synthetic test coverage but real files of those formats were unavailable for this test. Other DLL builds require separate review and validation. Keep recovered material outside the repository.

The historical native `Cruncher.PCRCommandCPS.exe` route has not been validated as a decoded programming export. It is not required.

## Alternative: configure existing local values manually

From the repository root:

```sh
python -m pip install -r requirements.txt
python check_setup.py --format all --configure
python check_setup.py --format all
```

The interactive configuration program asks for your existing local values as hex bytes, without echoing them. It creates a new local JSON file outside the checkout. It refuses to overwrite an existing file. You can configure only one format using `--format xctb`, `--format ctb2`, or `--format dbn`; to add another format, retain a secure backup of the existing file and create a complete replacement using `--format all`. The checker displays presence and syntax/length validation only, not values. A successful setup check does not prove decryption correctness.

Default location: Windows `%LOCALAPPDATA%/Tools-for-XCTB/material.json`; Linux/macOS `${XDG_CONFIG_HOME:-$HOME/.config}/tools-for-xctb/material.json`. The POSIX file must have mode 0600 or stricter. On Windows the file inherits the user's profile ACL; confirm other users do not have access. This file contains sensitive material in plaintext, not a password vault. Keep it out of backups or use your normal protected storage. `XCTB_LOCAL_MATERIAL_FILE` can point to another private JSON file. Explicit process environment variables override the corresponding JSON values. No values are included here or in example commands.

## Verify and decode

```sh
python decode.py radio.xctb --verify-only
python decode.py radio.ctb2 --verify-only
python decode.py radio.dbn --verify-only
python decode.py radio.xctb --pretty --outdir private-output
```

`--verify-only` performs archive/embedded XML validation without writing output. `--inspect` on XCTB/CTB2 is header-only and needs no archive material; on DBN it is a full read-only decode and does require legacy material. Use the existing HTML explorer on the extracted DBNode XML. For XCTB/CTB2 the embedded decoder creates a per-source folder; for DBN outputs are directly in the selected output directory. Files and generated HTML may contain sensitive programming, identifiers or credentials. Keep them private.

The original one-shot research script supports three tested XCTB models (2.151.206, 2.153.50, 2.159.125) and the observed legacy CTB2 wrapper. Other decoder variants retain their own model/protection checks. Actual CTB2/DBN retesting with real archives is still outstanding for this release.
