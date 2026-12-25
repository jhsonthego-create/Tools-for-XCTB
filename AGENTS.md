# Maintainer instructions

Read `README.md` and `docs/LLM_HANDOFF.md` first. Never include real codeplugs, decoded inventories, serials, customer identifiers, keys, vendor binaries or generated private HTML. Keep tool-local imports isolated. Do not silently discard channels or list members: report incompatible/unmapped entries. Preserve donor identity and authorization settings. No capacity declaration changes to overcome actual hardware limits. Use synthetic fixtures for public tests. Distinguish static, synthetic, CPS-open and radio-write results. Run `python run_tests.py` after changes. Preserve both HTML explorers and update links/imports when renaming.

Use the shared CPS2 local configuration; never publish actual archive material. See `docs/CPS2_SETUP.md`. Automatic setup is verified only for the exact DLL profile in `cps2_dll_setup.py`. Do not broaden compatibility claims without testing another build.
