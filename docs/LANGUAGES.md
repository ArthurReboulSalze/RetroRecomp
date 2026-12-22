# Interface and generated-game languages

The converter contains English, French, Italian, Spanish, German,
Simplified Chinese, Japanese and Russian, selected at the foot of its left panel or in Options › General. Generated
games carry the five Latin-script languages (English, French, Italian, Spanish,
German) and cycle through them with **F7**, without opening a selection menu.
A converter set to Chinese, Japanese or Russian generates games that start in
English; their glyph tables made every game larger and read poorly in the
small menus. Game menus draw plain ASCII: accents are dropped (German umlauts
become ae/oe/ue), so games carry no glyph table.

So there are two counts, both intended: **eight languages in the converter's
interface, five in the exported games.** The three other scripts would need
glyph tables (and character conversion) in every exported executable, adding
weight to each game for menus that read poorly at that size. A conversion report's
`ui_languages` lists the five languages of the game (`GAME_LANGUAGES`).

The choice is saved in each machine folder's `datas/Retro-Recomp.ini`, under
`[Interface] language`, using the stable IDs `en/fr/it/es/de` (`zh/ja/ru`
remain converter-only IDs; a game reading one falls back to English).
Game Boy exports of 1.6.2 and before also retained their runtime preferences in
`datas/Retro-Recomp-GameBoy.ini`; since 1.6.3 that file is only read (its language applies until the common setting exists)
and F7 writes the common one. Display settings, bindings and other entries are preserved.
These options translate Retro-Recomp's menus, not a cartridge's dialogue.
Window execution labels remain English (`Native code` / `Interpreter fallback`).

Translation sources are `retrorecomp/interface_strings/strings_<area>.py` for the converter's EN/FR
strings (one line each, in the file of their area; `retrorecomp/i18n.py` joins them) and `assets/locales/*.json` for additional converter/runtime text. The
locale files are sorted by key: add a string anywhere, then run
`python -B tools/build_languages.py --sort` (a full run sorts them too).
All runtime adapters use the shared catalogue and ASCII drawing service in
`native/retro_menu.c`; stray accented Latin-1 letters fall back to their base
letter and other characters to `?`. Existing language IDs 0/1 remain EN/FR; new IDs append
without changing controller settings. Format placeholders are checked before
the generated catalogue is accepted.

The converter's window draws with its own fonts on every system: two renamed Noto subsets (the Chinese one first when Chinese is
chosen) and a fixed-width face for the log. A character they lack is taken from the system's fonts. No system font is
installed or replaced. Exported games contain no Noto glyphs: their menus use
the public-domain X.Org Misc Fixed 10x20 bitmap (printable ASCII, 3,840 bytes),
drawn for the window's scale by area coverage on Windows and Linux alike.
`tools/build_languages.py` regenerates the five-language ASCII game catalogue.
Final executable size also depends on the catalogue, license notice and packing.
See the retained [Noto license](../licenses/Noto.md).

`tools/build_languages.py` regenerates the C catalogue. To also regenerate the
converter's font subsets, install fontTools in a development environment and
pass `--cjk <NotoSansCJK-Regular.ttc>`.
Full source fonts stay outside the public snapshot. Python tests check complete
UI catalogues, placeholders, stable settings and glyph coverage.
`tools/language_selftest.py` compiles and renders an authored eight-language
menu sheet without a commercial ROM. Witnesses on each machine then validate the actual
generated hosts; CPU/reference agreement and physical hardware/latency remain
separate measurements.
