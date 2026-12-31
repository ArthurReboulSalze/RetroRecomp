## Sega Saturn: hits from far away in Virtua Fighter Remix (1.20.0)

- **In Virtua Fighter Remix a hit or a push reached a fighter from far away**, and real ones were missed. The game works out its collisions on the SCU's DSP, and the engine lost the address its program gives for the next transfer when the one before was still moving (patch 76, test `tests/system_dsp.c` of
  the engine). On three scripted fights 18 of 19 parts said to be touched were not, and 10 real touches were missed; now 185 are touched, none wrongly, none missed. This is inferred from the game's
  program and from the geometry of its body parts worked out apart: the manual is silent. The programs read are those Virtua Fighter Remix, Sonic R and Quake load on the conversion's route; only the first one's do this, and the two others give the same pictures and sound as before. What they
  load later was not seen. Sega Rally Championship, Die Hard Arcade and Sonic Jam never start that processor on their route: nothing changes for them.
- **What moves:** the Sega Saturn's stamp only. Its games ask to be converted again; quick states of the earlier files are refused, saves are kept.
