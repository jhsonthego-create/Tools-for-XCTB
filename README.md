# Tools for XCTB

A unified, unofficial Motorola MOTOTRBO CPS1/CPS2 and cross-radio programming interoperability toolkit. Includes source tools from five supplied public repositories, plus the prior public CPS2-to-CPS1 donor migration. No vendor affiliation. Work with your own compatible files and keep radio-specific programming private.

## Start here

Python 3.10+ recommended. In a terminal at the repository root:

```sh
python -m pip install -r requirements.txt
python xctb_tools.py --help
python decode.py --help
python check_setup.py --help
```

Use `python3` on Linux/macOS or `py -3` on Windows if needed. The launcher forwards all arguments to the original tools; it does not rewrite inputs or change working directories. Each route's README describes its own required donor, supported variants and CLI.

## XCTB Workbench (offline editor)

[**XCTB Workbench v0.4.4**](tools/xctb-workbench/README.md) is an offline Windows/Linux desktop editor and headless CLI for its documented subset of existing default-protected CPS2 `.xctb` files. It uses the repository’s shared `cps2_local_material.py` configuration; it does not bundle or discover archive material. Read the [Workbench guide](tools/xctb-workbench/README.md) and [CPS2 local setup](docs/CPS2_SETUP.md) before opening a file.

On Windows, launch `tools\xctb-workbench\start-windows.cmd` after installing Python 3.10+. On Linux, install Python Tk support and the Workbench requirements, then run `python app.py` from `tools/xctb-workbench`. The Workbench saves to a new file and verifies the rebuilt archive by reopening it. It is an engineering preview, not a replacement for CPS2; stock-CPS and radio-write validation remain separate.

## Decode CPS2 and Radio Management files

Read [CPS2 local setup](docs/CPS2_SETUP.md) first. All encrypted archive paths now use one shared private local configuration; no vendor archive material is bundled. Configure automatically from the reviewed local CPS/RM DLL using `python check_setup.py --from-dll /path/to/Motorola.CommonCPS.RadioManagement.ConfigManagement.dll`, or use `python check_setup.py --configure` for existing authorized local values. Then run:

```sh
python decode.py radio.xctb --pretty
python decode.py radio.ctb2 --pretty
python decode.py radio.dbn --pretty
```

For user-protected XCTB use `--prompt-password`. No DLLs are required at runtime. Automatic setup is verified for one exact local DLL build. Other builds are rejected by SHA-256; see the setup guide. The already-decoded XML and HTML workflows do not need archive material.

## Conversion routes

| Route | Launcher command | Guide | Status |
|---|---|---|---|
| CPS2 XCTB → CPS1 CTB | `xctb-to-ctb` | [Local setup](tools/cps2-to-cps1/LOCAL_CONFIGURATION.md) | GEMSTONE donor migration; historical CPS16 success, public derivative not CPS-tested |
| XCTB → Connect Systems RDB | `xctb-to-rdb` | [XCTB exporters](tools/xctb/export-xctb/README.md) | CS711/CS811 model-specific donors |
| XCTB → Hytera RCDX | `xctb-to-rcdx` | [XCTB exporters](tools/xctb/export-xctb/README.md) | PD782-format experimental |
| XCTB → Radio Foundry CSV | `xctb-to-foundry` | [XCTB exporters](tools/xctb/export-xctb/README.md) | Six-file CSV schema |
| CPS1 CTB → Connect Systems RDB | `ctb-to-rdb` | [CTB exporters](tools/ctb/export-ctb/README.md) | CS711/CS811 donor-based |
| CPS1 CTB → Hytera RCDX | `ctb-to-rcdx` | [CTB exporters](tools/ctb/export-ctb/README.md) | Model-specific donor |
| CPS1 CTB → Radio Foundry CSV | `ctb-to-foundry` | [CTB exporters](tools/ctb/export-ctb/README.md) | Six-file CSV schema |
| Connect Systems RDB → XCTB | `rdb-to-xctb` or `rdb-to-xctb-complete` | [Standard](tools/connect-systems/rdb-to-xctb/README.md), [complete export](tools/connect-systems/rdb-complete-export/README.md) | Observed CS711 layouts; keep both variants |
| Hytera RCDX → XCTB | `rcdx-to-xctb` | [Hytera](tools/hytera/rcd-rcdx-to-xctb/README.md) | Observed PD782 and matching target |
| Radio Foundry CSV → XCTB | `foundry-preflight`, `xctb-roundtrip`, `foundry-audit` | [Guide](tools/radio-foundry/foundry-to-xctb/README.md) | **Merge specification and support tools, not a complete automated merger** |

Example: `python xctb_tools.py xctb-to-ctb SOURCE.xctb DONOR.ctb --config /path/to/codeplug.cfg --outdir private/converted`. See [local setup](tools/cps2-to-cps1/LOCAL_CONFIGURATION.md) for decoder environment settings. Never distribute your config or decrypted outputs.

## HTML explorers (offline)

```sh
mkdir private
python xctb_tools.py view-radio PRIVATE.DBNode.xml -o private/radio-explorer.html
python xctb_tools.py view-foundry PRIVATE.DBNode.xml -o private/foundry-explorer.html
```

Open the generated local HTML in a browser. The first viewer accepts CPS2 and Radio Management extracted XML; the second accompanies the Foundry migration guide. Both implementations remain separate. The Foundry viewer now accepts an optional private `--qcii-reference` JSON instead of embedding an operator-specific paging table. [Open the bundled HTML conversion guide](tools/radio-foundry/foundry-to-xctb/index.html). Generated HTML embeds radio data: do not publish it or enable GitHub Pages on a private output folder.

## Documentation and maintenance

- [LLM handoff](docs/LLM_HANDOFF.md) and [AGENTS.md](AGENTS.md) for future development.
- [Renamed paths](docs/RENAMED_PATHS.md) for migrating existing commands.
- Run `python audit_public_release.py` before committing; optionally supply `--local-config` pointing outside the repository.
- [Validation](docs/VALIDATION.md) for release checks, distinct from historical CPS results.
- [License inventory](LICENSES.md): original per-component licenses retained.

No operational codeplugs, actual private profiles, CPS executables or DLLs, or locally extracted signing material are included. The CPS2 archive paths require separately supplied local archive configuration; other codec formats retain their original implementation. Conversion and internal validation are not proof of CPS acceptance or actual radio write compatibility. Review all unsupported fields and donor capacity limits before use.
