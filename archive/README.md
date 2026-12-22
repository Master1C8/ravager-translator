# Ravager source recovery

The canonical checkout is `~/Desktop/rava` on `main` in [Master1C8/ravager-translator](https://github.com/Master1C8/ravager-translator). The retained GitHub draft release is `storage-recovery-2026-12-23`. It contains the published 0.1.9 Windows and macOS ZIPs and the final 186-frame multilingual screenshot ZIP. [The manifest](manifest.json) records their exact hashes, sizes, and build provenance.

With GitHub CLI authenticated as `Master1C8`, run the following in the canonical checkout. Use a fresh output directory.

```sh
git fetch origin main
git status --short --branch
mkdir -p translator/.build/recovery
gh release download storage-recovery-2026-12-23 \
  --repo Master1C8/ravager-translator --pattern 'Ravager-*.zip' \
  --dir translator/.build/recovery
python3.12 -B archive/verify.py translator/.build/recovery
```

For a fresh macOS build of both platform packages, follow [the normal build and tests](../translator/README.md) from the clean, synchronized checkout. The original game and prior build outputs are independent of packaging. Fresh ZIPs contain the current build revision and can differ in bytes from the archived 0.1.9 ZIPs.

To run the translator, supply the original Ravager 7.0.0a and follow the [player guide](../translator/USER-GUIDE.html). The publisher provides the original game separately. Verify the Mac ZIP against the intake hash in the manifest if using the retained download. [Ravager by 4MinuteWarning](https://4minutewarning.itch.io/ravager)

The [screenshot index](screenshot-index.json) connects each original PNG to the published gallery file. The [caption source](screenshot-source.json) and [localized captions](screenshot-translations.json) remain editable. They preserve the earlier native and hosted review states. For gameplay and published download evidence, see [HANDOFF.md](../HANDOFF.md).
