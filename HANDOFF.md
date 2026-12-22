# Ravager 7.0.0a real-time translator

- Canonical checkout is the Ravager workspace at `/Users/antonkrutov/Desktop/rava`.
- Application version 0.1.3. Targets native macOS on Intel and Apple silicon and Windows x64.
- Base is the Lustful Desires native Ren’Py translator at `839c90afd1d5af176542d568a7e86e70182e6811`, derived from CoC2 at `3180aa2`. The launcher, provider controls, credentials, scheduling, cache, overlay controls and build layout come from that base.
- Ravager 7.0.0a includes Ren’Py 8.5.3, 1280 × 720 virtual dimensions, a standard say screen and text choices. Its stock engine provides HarfBuzz. The adapter replaces the Lustful Desires image, character-creation, inventory and journal bindings with Ravager’s display-only text path, keeps Ravager’s inline icons and pauses local, and protects the name and title fields found in the original input statements.
- The extracted original macOS app passed the version, executable, engine and RPA options checks. The original script archive SHA-256 is `8a246a7c838041a38274fb9f698248ad3b39a78a4bfff328cafcb2e99eb3e75f`. The Windows discovery test applies the same guard to an emulated directory layout with the known script archive. An original Windows distribution was unavailable in the workspace.
- The snapshot contains the 146 English entries and 4,380 reviewed pairs for all 30 target locales from SiteForMods commit `ff6272358927ba75815558827e257f9ddfc2168e`. English source SHA-256 `d026871bd036d3104f5121266947e8a4263c39e5bf902812144b2437402443f3`. It is the offline glossary fallback for the OpenAI-compatible provider.

## Verification

| Boundary | Result |
| --- | --- |
| Source-level fixture suite | Passed 30 checks. Regressions cover timed dialogue, transient panel registration, and the collapsed panel moving to the screen edge and reopening within bounds. |
| Original macOS folder identity | Passed static launcher resolution against the unpacked 7.0.0a app. |
| Original Windows folder identity | Unrun with a Windows distribution. The directory fixture exercised the Windows branch with the Mac distribution’s script archive. |
| Package checks | Both 0.1.3 ZIPs passed CRC and the extracted helper passed loopback provider, credential fixture and cache tests. The extracted macOS application passed ad hoc signature verification. |
| macOS game launch and panel movement | Launched the extracted 0.1.1 app with the original Ravager 7.0.0a on Apple silicon, using a separate offline profile. The panel moved from `(794, 20)` to `(529, 171)` and persisted the new position. A second drag persisted `(797, 12)`. |
| macOS collapsed panel | Ran the extracted 0.1.3 app against the original game in an offline fixture. Ren'Py's test mouse clicked the live minus button, dragged the plus control from `(797, 12)` to `(557, 152)`, and clicked it to expand in place. The offline settings database recorded the new position. |
| macOS dialogue rendering | Selected the Russian target through the isolated local bridge and observed the bundled app render all three seeded markers in the original game's timed introduction line. The game ran through both timed pauses. The picker opened in the native UI. Selection through the picker was unverified. |
| macOS save/load | With the original 7.0.0a game on Apple silicon and a synthetic scene in an isolated offline profile, clicking an empty native Save slot under 0.1.1 reproduced the `NativeControls` pickling error. Under 0.1.2 the same click created a valid save with the panel open. After changing the scene state, clicking the slot in the native Load menu and confirming restored the saved state with the panel visible. The save payload contained no translator adapter or overlay references. |
| Remaining acceptance | Live external requests, native Windows runtime, Intel macOS runtime, and visual review across all languages are pending. |
| Site upload | Windows and macOS 0.1.3 attached to the public beta card. Both public ZIPs were downloaded and matched their exact local SHA-256 and size. |

Official game resources are distributed separately. The final glossary is in `translator/glossary`. See the [source recovery record](archive/README.md) for the retained original game ZIP, release artifacts, and archival checks.

## Local build receipt

Built from the 0.1.3 source changes in the canonical checkout on top of `e64b3c2b559f72ef672be77fb8ea40a21e46291d`. These local builds use the release recipe's platform staging functions. The embedded release manifest requires a verified canonical remote commit.

| File in `translator/dist/` | Bytes | SHA-256 |
| --- | ---: | --- |
| `Ravager-Translator-0.1.3-macOS-local.zip` | 93,031,255 | `a97bd889618228c9fa0a898a024abf62754899ae65b4488bda89575b7a7555d5` |
| `Ravager-Translator-0.1.3-Windows-local.zip` | 66,506,455 | `d1ef45ffbf1f79539e9f34ee3aa9b329c5eff27d6f6e1888555a0ca24e4c397a` |

The ZIPs with a `-local` suffix are the original test artifacts. Generate distributable ZIPs through `translator/scripts/build.py` after pushing the exact canonical source commit. The recipe checks source identity and records it in each archive.

## VN Revival delivery

The published 0.1.3 ZIPs were built from public source commit `5a3c930077b1ecec696210728ba1492bf7cbbf55`. Both release ZIPs passed the extracted-helper fixture covering the local bridge, credentials, and cache. Native game acceptance remains as recorded above for the earlier local build artifacts.

| Platform | VN Revival upload | Bytes | SHA-256 |
| --- | --- | --- | --- |
| Windows | 200 | 66,466,543 | `eadee310e200770b58729c54d7197c6e4a95e6441b508213cf01c9e55312c050` |
| macOS | 201 | 92,851,987 | `3e318e510ff490acc221f76d6e9b0cb88ff72be1c4ae8c40c6fc3c856c26bb54` |

The release evidence is in SiteForMods commit `d011a682e0a1255f5945fa36b9e71d84fe6d3b0a`. The public beta page renders both downloads. Display of the registered checksums and source links in the public evidence panel awaits an application deployment.

## 0.1.4 choice and file-menu repair

Ravager uses `gui.accent_color` and `gui.stat_color` inside Ren'Py color tags. The adapter recognizes only these known GUI substitutions and requires their literal resolved text to match before collecting a fragment. Public save/load navigation, headings, pagination labels, and empty-slot labels can be translated when their original style and text match. Save names, timestamps, editable page names, and input screens stay private. The display copy preserves the original color tags and button actions. Translated game-menu headings use the bundled Noto Sans because the original decorative font has no Cyrillic glyphs.

The first 0.1.4 native run on macOS with the saved Luna profile translated both opening choices and the empty-slot labels. The display lost a separator after an inline color tag, and the navigation stayed English because the real Ren'Py buttons pass Style objects, unlike the original fixture. The rebuilt adapter uses Ren'Py's style-name normalization and keeps the label separator outside provider fragments. The authenticated loopback regression covers both paths and the overlapping case of a save named `Load`.

The rebuilt macOS 0.1.4 ZIP from `df5f414` was run on Apple silicon against the original Ravager 7.0.0a with the player's `gpt-6-luna` profile. The rendered Load screen showed the Russian heading, navigation, empty slots, and Auto/Quick captions. The opening tone selection rendered both choices in Russian with their colons, with successful recorded Luna requests for both choice bodies. The pre-restart manual save in slot 1 was verified byte-for-byte after the run. Windows native verification remains pending.

## 0.1.5 cached dialogue rendering

Ravager 0.1.4 displayed a cached dialogue line in English before the asynchronous exchange returned and the native text reveal completed. The launcher now publishes a read-only view of the current automatic translation cache beside the temporary add-on directory. The adapter can render a fully cached reveal segment before its first translation job reaches the helper. The original text still drives reveal timing, pause transitions, and completion callbacks. Changes to the language, provider, and settings select a new cache scope, and clearing the cache removes its local display copy.

The loopback fixture checks the first visible characters, intermediate reveal, completion, a cache miss, and cache invalidation. Native verification of 0.1.5 remains pending. The player's running game still uses 0.1.4.

### VN Revival delivery for 0.1.5

The regular catalog release and the share page were published on December 23, 2026. The public archives match source commit `ad1ddb94ce684a1c2e0f027657e58af4b374de5b`. Both were downloaded in full over HTTPS and matched the SHA-256 and size of the built packages.

| Platform | VN Revival upload | Bytes | SHA-256 |
| --- | --- | --- | --- |
| Windows | 202 | 66,468,937 | `565d7ec35d943ef7dda3222a6034ede8cc72f9a9344a6ace144f49d4bc74deb2` |
| macOS | 203 | 92,854,374 | `0723bab757639bcf819e25895bd31a1211eace613695d43ea603ac01e0bab668` |

All 31 canonical pages showed the intended 0.1.5 changelog description and retained the 0.1.3 entry. All 186 published screenshot positions retained their previous images. The release evidence is in SiteForMods commit `67b315deca7a7f82da7f657198f8f6148bd283e8`. The public release panel will use that registry after an application deployment.

## 0.1.6 dialogue with the default Dragon title

Ravager 7.0.0a initializes `titlepovFangirl` to `Dragon`. The adapter treated that built-in value as player-entered. In a line with an interpolated pause, this blocked the entire dialogue when it contained the literal word “dragon,” including Adeline’s account of the previous dragon in Act I. The built-in title now passes the public-value check. Player-entered titles and names retain the existing privacy guard.

The authenticated loopback regression reproduces the missing translation with a built-in title and checks both sides of the interpolated pause. It also checks that a matching private name in another paused line never reaches the helper. Native verification with Luna remains open.

## 0.1.7 first render of the gameplay toolbar

The Russian translations for all eight reported captions were present in the Luna cache. Ren’Py creates native text buttons with `slow=None` and resolves that value from the style during render. The adapter now uses the same style rule when deciding whether a ready translation can be displayed immediately. The untranslated displayable still runs its first render to initialize the engine’s text state.

The authenticated loopback test exercises the eight desktop captions and the compact Menu label, including newly created buttons with a ready helper response and no immediate disk-cache hit. It reproduced English on the first draw before the fix. Native verification of the packaged toolbar and its layout remains open.

## 0.1.8 gameplay dialogue and toolbar fit

At native 1280×720 geometry, the reported Russian toolbar captions and stock button padding measure about 798 pixels in the original Montserrat font, compared with 499 for the English labels. The original dialogue widget also gives the text 135 pixels below its top position, part of which is covered by the raised toolbar frame. The adapter measures the translated dialogue against the unobstructed height and reduces its display-copy font size when required. It measures the native toolbar row as a group and fits translated captions within the centered frame. The game still owns the buttons, padding, hit testing, and dialogue timing.

The loopback renderer fixture checks the height and width bounds, caption completeness, and preservation of original font sizes. Native visual verification of the rebuilt archives remains open.

## 0.1.9 status-screen translation

Ravager's status rows interpolate stock descriptors, number fields, and interface colors. The previous adapter rejected those interpolations. The status-specific path verifies the native text style and resolves only known status fields. It sends a whole sentence with markers for highlighted phrases and keeps live numeric values local. The helper rejects responses with missing or changed markers before caching. When a statistic changes, the adapter can reuse the translation and insert its new value and color from the current game display.

The renderer fixture covers markup restoration and rejection of unrecognized values. The packaged helper fixture exercises the OpenAI-compatible prompt and markers through a loopback endpoint. Native acceptance with Luna remains open.

### VN Revival delivery for 0.1.9

The visible release at `https://vnrevival.fun/ru/games/ravager` uses Windows upload 204 and macOS upload 205. Both public downloads matched the local ZIPs byte for byte. The new changelog entry matched the reviewed text on all 31 locale pages, and the earlier entries were preserved.

The build source is `5822ceba5a10e7c9bc8a293fdb6097f6ec183c39`. SiteForMods commit `2982bea7` records both archive identities, SHA-256 values, and the all-locale release evidence review. The live release panel will pick up those records with the next application deployment.

The extracted macOS 0.1.9 launcher opened the original game with the saved Russian Luna profile, and its first translation request succeeded. That check covered startup and provider connectivity.
