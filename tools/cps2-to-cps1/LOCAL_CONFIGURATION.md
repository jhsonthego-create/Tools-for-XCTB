# Local archive configuration

All CPS2 codec paths share the private configuration described in [CPS2 setup](../../docs/CPS2_SETUP.md). For default-protected XCTB configure the local seed; CTB2 and standalone DBN use the same local legacy key and IV variables. No actual format values ship in this revision. The setup checker does not recover them from DLLs. For already-decoded input, no CPS2 archive material is needed.

CPS1 direct archive output separately uses an existing local `codeplug.cfg`, supplied via `--config`. Its `[codeplug]` section and archive/signing configuration must correspond to the original donor. No configuration extraction tool is distributed. The backend checks the donor signature, signer identity and security partition and refuses changes to that partition. No private keys are generated for real radios. Synthetic keys used by tests are ephemeral.

If you already have decoded MatrixRadio or DBNode and donor LTD_CODEPLUG XML, use the XML-only route without archive material. All decoded files and reports remain private.
