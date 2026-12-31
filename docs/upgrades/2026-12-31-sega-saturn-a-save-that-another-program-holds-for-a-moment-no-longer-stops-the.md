## Sega Saturn: a save that another program holds for a moment no longer stops the start (1.20.0)

A backup, a synchronised folder or an antivirus can hold a save for a second. The other machines try again for two seconds; the Saturn read its save once, did not start, and asked
the player to move away a save that was good. It now waits like the others (`native/saturn_machine/saturn_game.c`). A save still held after two seconds, or a damaged one, stops the
start as before, with the same words, and is never touched.

**Checked:** `tests/test_saturn_adapter.py`, with a file held for half a second, then for good. No game was started.

**What moves:** the host and game stamps of the Saturn, already moved in this release.
