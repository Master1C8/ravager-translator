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

To run the translator, supply the original Ravager 7.0.0a and follow the [player guide](../translator/USER-GUIDE.html). The retained original on this workstation is `~/Downloads/Ravager-7.0.0a-mac.zip`. Verify it against the intake hash in the manifest before extracting it. [Ravager by 4MinuteWarning](https://4minutewarning.itch.io/ravager)

The [screenshot index](screenshot-index.json) connects each original PNG to the published gallery file. The [caption source](screenshot-source.json) and [localized captions](screenshot-translations.json) remain editable. They preserve the earlier native and hosted review states. For gameplay and published download evidence, see [HANDOFF.md](../HANDOFF.md).

## Recovery verification

On December 23, 2026, the documented GitHub CLI command restored all three draft release assets. Their hashes, both ZIPs' build provenance, and the exact bytes of all 186 PNGs matched the manifest and index. The restored and freshly built Windows and macOS ZIPs passed the packaged loopback tests.

The normal build ran on macOS 27.3 on Apple silicon from synchronized commit `d91c9694d6f2df5b9a8ca315e2586405c97a2e85`. The old build, distribution, and installed game directories were outside the build paths. The build fetched and checked the pinned dependencies and generated both distributions. The source suite passed all 34 tests with the original game directory available. With the game removed from the build path, 32 passed and the two optional game-layout checks skipped. The retained Mac ZIP matched its SHA-256 and its extracted script archive passed the static launcher identity check.

The recovery check exercised packaging and the loopback helper. Gameplay and live provider behavior have the verification boundaries recorded in [HANDOFF.md](../HANDOFF.md). Full manual screenshot review is recorded as pending in the [screenshot index](screenshot-index.json).
