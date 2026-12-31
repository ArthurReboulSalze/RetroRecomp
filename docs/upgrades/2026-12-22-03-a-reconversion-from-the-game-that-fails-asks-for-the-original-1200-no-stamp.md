## A reconversion from the game that fails asks for the original (1.20.0, no stamp moves)

Any failure of a reconversion whose source came from the export (the export refuses, gives nothing, the rebuilt file is refused, or the conversion
from it fails) now marks the game (`retrorecomp/take_back_marks.py`, `datas/settings/take-back-failed.json`) and asks at once for its original's folder,
with the reason, by the prompt of a reconversion's missing ROMs (`rom_export_retry`, eight languages). Every later reconversion asks for the
original instead of trying the export again, until one conversion of the game succeeds, from any source. The published game is never touched by
a failed attempt (it is replaced only after a conversion succeeds), and a report a late failure wrote is put back as it was
(`reconvert_run.Untouched`). The window shows the reason in the prompt (`gui/src/games_app.rs`, `lookup_ask`).
