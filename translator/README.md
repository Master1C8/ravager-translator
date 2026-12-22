# Ravager Translator

Real-time in-game translation for Ravager 7.0.0a, Ren’Py 8.5.3, on native macOS and Windows x64. See the [player guide](USER-GUIDE.html).

The native launcher, overlay, provider controls, authenticated loopback transport and cache are adapted from [Lustful Desires Translator at 839c90a](https://github.com/Master1C8/lustful-desires-translator/tree/839c90afd1d5af176542d568a7e86e70182e6811/translator). The shared CoC2 helper and its license remain in `vendor/coc2`. Its locale validation accepts numeric region tags for `es-419`. The launcher stages a temporary Ren’Py search path and removes it after exit. The original game is supplied separately.

The adapter works on a display copy. The original Ren’Py text retains its reveal timing, and the game keeps its own choices and actions. Player-entered names, save labels, text input, and unproven substitutions stay out of translation jobs. Ren’Py 8.5.3 provides HarfBuzz shaping. The app ships CJK and complex-script fonts and a picker-name font. The 146-entry English glossary and all 30 reviewed translations are pinned to [SiteForMods ff627235](https://github.com/Master1C8/SiteForMods/tree/ff6272358927ba75815558827e257f9ddfc2168e/data/games/ravager). The bundled snapshot is the fallback for OpenAI-compatible translation when the public site glossary is unavailable.

## Build on macOS

Install uv, Node.js, Xcode Command Line Tools and MinGW-w64 x86-64. From the clean canonical checkout on `main` with that exact commit on GitHub:

```sh
uv venv --python 3.12 translator/.build/font-env
PY=translator/.build/font-env/bin/python
uv pip install --python "$PY" fonttools==4.69.1 uharfbuzz==0.57.0
"$PY" -B -m unittest discover -s translator/tests -v
"$PY" -B translator/scripts/build.py
```

The build verifies pinned font and runtime inputs, bundles Python for both platforms, signs the macOS app ad hoc, and creates the ZIPs in `translator/dist`. Each includes a provenance manifest. It does not launch either application or publish a release. The macOS runtime uses the [Python Build Standalone 20261215 release](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215).

Use the packaged regression on each ZIP after building:

```sh
version=$(cat translator/VERSION)
python3 -B translator/tests/packaged_panel.py "translator/dist/Ravager-Translator-$version-macOS.zip"
python3 -B translator/tests/packaged_panel.py "translator/dist/Ravager-Translator-$version-Windows.zip"
```

These tests use a disposable profile and loopback provider. They exercise the extracted helper and cache without invoking Ravager, the shipped launcher or a live translation provider. See [HANDOFF.md](../HANDOFF.md) for verification boundaries.
