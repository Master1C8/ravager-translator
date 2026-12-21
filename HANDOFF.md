# Ravager 7.0.0a real-time translator

- Canonical checkout is the existing Ravager workspace and the Master1C8 Ravager Translator repository.
- Application version 0.1.0. Targets native macOS on Intel and Apple silicon and Windows x64.
- Base is the Lustful Desires native Ren’Py translator at `839c90afd1d5af176542d568a7e86e70182e6811`, derived from CoC2 at `3180aa2`. The launcher, provider controls, credentials, scheduling, cache, overlay controls and build layout come from that base.
- Ravager 7.0.0a includes Ren’Py 8.5.3, 1280 × 720 virtual dimensions, a standard say screen and text choices. Its stock engine provides HarfBuzz. The adapter replaces the Lustful Desires image, character-creation, inventory and journal bindings with Ravager’s display-only text path, keeps Ravager’s inline icons and pauses local, and protects the name and title fields found in the original input statements.
- The extracted original macOS app passed the version, executable, engine and RPA options checks. The original script archive SHA-256 is `8a246a7c838041a38274fb9f698248ad3b39a78a4bfff328cafcb2e99eb3e75f`. The Windows discovery test applies the same guard to an emulated directory layout with the known script archive. An original Windows distribution was unavailable in the workspace.
- The snapshot contains the 146 English entries and 4,380 reviewed pairs for all 30 target locales from SiteForMods commit `ff6272358927ba75815558827e257f9ddfc2168e`. English source SHA-256 `d026871bd036d3104f5121266947e8a4263c39e5bf902812144b2437402443f3`. It is the offline glossary fallback for the OpenAI-compatible provider.

## Verification

| Boundary | Result |
| --- | --- |
| Source-level fixture suite | Passed 28 checks with dummy credentials, replaced provider and local synthetic text. This covers launcher staging and cleanup, display-copy wiring, private substitutions, all locale glossary fallbacks, authenticated local exchange, settings, stale replies, manual mode and cache replay. |
| Original macOS folder identity | Passed static launcher resolution against the unpacked 7.0.0a app. |
| Original Windows folder identity | Unrun with a Windows distribution. The directory fixture exercised the Windows branch with the Mac distribution’s script archive. |
| Package checks | See the build receipt retained beside each local build. |
| Actual launch and player input | Unrun on macOS and Windows. The original game, launcher entry point, rendered panel, real choices, per-language visual matrix and live provider requests were outside the authorized fixture checks. |
| Site upload | Unrun. |

Official game resources and glossary work files stay outside Git. Keep the exact original inputs until player acceptance is finished. Source-only archival is pending.
