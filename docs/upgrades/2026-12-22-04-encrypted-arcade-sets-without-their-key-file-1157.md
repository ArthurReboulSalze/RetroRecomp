## Encrypted arcade sets without their key file (1.15.7)

A CPS-2 set, or a System 16, 18, 24 or X Board set with an encrypted processor, now comes back from its exported game without its key file
(Arthur's choice of 21 December 2026, knowing that these games are converted once more). The game holds what the processor executes, decrypted
at its conversion: the CPS-2's opcode view, the FD1094's image of each state and their table (the end of the board's description), the FD1089's
and the MC-8123's two views. `retrorecomp/taken_keys.py`:

- the romset rebuilt from the game holds every file it gives back, proved by the catalogue's checksums, and a stand-in for the key file (a few
  bytes that are no key) and, on the FD1089 and MC-8123 boards, for the encrypted program the processor reads only through its images;
- the machine's reader takes that romset with the stand-ins' checksums, under the identity the game recorded, and the decryption, asked with
  a stand-in key, answers with the game's own images, exactly the bytes it gave the first conversion. They are used only when the export is
  proved to be the file its conversion published (its receipt, or the program it replayed: `rom_from_export._replayed`);
- all of it lives in the reconversion's process and scratch folder only. The key is never written, kept or logged.

A romset with its key file is read and decrypted as before: the same executable, byte for byte (Final Fight, Super Street Fighter II, Bay Route,
Alien Storm, Crack Down and A.B. Cop converted from the full romset before and after). **Moves:** the game stamps of the CPS-1, CPS-2, System
16, System 18, System 24 and X Board (`tests/stamp_moves.json`): `taken_keys` is read by their romset readers and their decryptions, and the CPS-1
owns the CPS-2's reader and decryption (`cps2.py`, `cps2_crypt.py`: one pipeline, `cps1_conversion`). The Konami boards, the GX400, the System 32
and the Y Board do not move: the shared romset reader (`capcom_sets.py`) is unchanged. Their games are converted once more; nothing else.
