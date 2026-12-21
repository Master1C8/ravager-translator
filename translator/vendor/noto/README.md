# Font sources

Regular weight, Google Fonts CSS2 text subsets, 2026-12-20. Each query uses
only the native name from the pinned catalog. The corresponding license files
from google/fonts, ofl/notosans<family>/OFL.txt, share SIL OFL 1.1. The
combined notices and license are in OFL.txt. Preserve these exact source
files for offline builds. The derived VN Lust Names font uses a new name.

- zh.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+SC&text=%E4%B8%AD%E6%96%87%EF%BC%88%E7%AE%80%E4%BD%93%EF%BC%89
- ja.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+JP&text=%E6%97%A5%E6%9C%AC%E8%AA%9E
- ko.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+KR&text=%ED%95%9C%EA%B5%AD%EC%96%B4
- zh-TW.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+TC&text=%E4%B8%AD%E6%96%87%EF%BC%88%E7%B9%81%E9%AB%94%EF%BC%89
- th.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+Thai&text=%E0%B9%84%E0%B8%97%E0%B8%A2
- ar.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+Arabic&text=%D8%A7%D9%84%D8%B9%D8%B1%D8%A8%D9%8A%D8%A9
- fa.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+Arabic&text=%D9%81%D8%A7%D8%B1%D8%B3%DB%8C
- hi.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+Devanagari&text=%E0%A4%B9%E0%A4%BF%E0%A4%A8%E0%A5%8D%E0%A4%A6%E0%A5%80
- he.ttf — https://fonts.googleapis.com/css2?family=Noto+Sans+Hebrew&text=%D7%A2%D7%91%D7%A8%D7%99%D7%AA

## Free text

The picker subsets cannot render arbitrary provider results. The build copies
unmodified Noto Sans CJK Regular SC, TC, JP and KR from notofonts/noto-cjk
(Sans2.004), plus Noto Sans Thai and Noto Sans Devanagari variable TTFs from
google/fonts. See package_fonts in scripts/build.py for source URLs, SHA-256
pins and cache filenames in .build/noto-cjk. Verify the upstream notices in
OFL.txt before updating any pin. Both archives include that license.

The two variable fonts are inputs to scripts/shaper.py. The shipped derivatives
are renamed VNLustHI and VNLustTH and add a private cmap entry at U+E000 plus
each nonzero glyph index. Original cmap coverage, glyph order and the shaping
tables are retained. Check each derivative against its own glyph order on
read-back. The game and cached response still contain logical Unicode.
The bundled shaper uses the HarfBuzz 11.5.1 source tarball. The script pins
its SHA-256 and packages the upstream COPYING as HarfBuzz-LICENSE.txt.
