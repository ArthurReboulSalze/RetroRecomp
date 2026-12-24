## The 16-bit modules: each owned by its own machines (1.15.7)

Seven small names lived in modules of the Mega Drive and the Super Nintendo, and made other machines own those modules: a fix of the Mega Drive's
converter converted up to 23 machines again. They are now in three modules that name no machine's game code:
`pinned_text.py` (`replace`, `mask_source`, `write_changed`), `m68000_decoder_tool.py` (`decoder_tool`) and `engine_checkouts.py`
(`REPOSITORIES`, `dependencies16`). The generated games are the same: no generated line, no option and no save changes.

From now on `console16.py` moves the Mega Drive, the 32X and the Super Nintendo; `megadrive_codegen.py` the Mega Drive and the 32X; the light
guns' model and hooks (`gun16.c`, `gun16_runtime.py`, `guns16.py`) the Mega Drive, the 32X, the Super Nintendo and the Mega-CD. The build, the
quick states and the profiles of the 16-bit consoles (`console16_optimization.py`, `console16_state.py`, `systems/console16.py`) move the Mega
Drive, the 32X and the Super Nintendo, and no longer the PC Engine, PlayStation, CD-i, Neo Geo, CPS and arcade boards. `pinned_text.py` moves the
machines that adapt an engine with it, not the PC Engine, PC Engine CD, CD-i and PlayStation. A pin in
`engine_checkouts.py` and the rules in `m68000.py` or `megadrive_rules.py` still move every machine that uses them.

**What moves:** one **game stamp** of every machine that owned one of these modules, with the 68000 change above and never alone. New with this
change: Super Nintendo, PC Engine and PC Engine CD; the CD-i, the PlayStation and the System 32 are already converted again in 1.15.7. No host or
build stamp. No quick state is refused for it, and the in-game saves are untouched.
