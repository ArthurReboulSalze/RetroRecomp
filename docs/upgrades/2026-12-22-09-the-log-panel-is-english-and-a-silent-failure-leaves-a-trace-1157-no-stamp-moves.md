## The log panel is English, and a silent failure leaves a trace (1.15.7, no stamp moves)

- The log panel, the line under Compiled Games when it repeats the log, the conversion log files (`datas/logs/conversions`, what « Report a
  problem » sends) and the lines of a running conversion are English in every interface language; the status line, the dialogs, the tooltips and
  the tables keep the player's language. A sentence shown in both is formatted twice: `Bridge.log_tr` on the converter's side, `Ui::log_tr`
  (fed by `strings_en`, the English catalogue the converter sends when the language is not English) on the window's. The lines batch.py and core.py write in
  French go through `i18n.log_text(text, 'en')`; `tests/test_log_english.py` fails on a French sentence of the core with no English entry, and on a new
  `self.log(self.tr(` or its Rust equivalent. The command line keeps `--language`.
- `datas/logs/bridge.log` is written on Windows and Linux, from the source and from the exe, by one helper (`game_logs.record_failure`): the failure's line,
  its place and a short traceback, cut at the start of the converter, e-mail addresses and tokens removed, at most five lines per place and a few
  hundred per run (a failure at each frame or each file leaves a few lines, then one that says the rest is not written). It is also on stderr when there is one.
  The broad excepts of the converter that passed in silence now use it, except the ones whose failure is an ordinary answer (offline, a file in use)
  and the stamped ones (`core.py`, `neogeo_knowledge.py`, `delivery_evidence.py`, `systems/scummvm.py`, `anvil.py`), left until their stamps move.
