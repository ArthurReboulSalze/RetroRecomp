## Sega Saturn and Nintendo 64: a resolution too heavy for this PC is said (1.20.0)

A game that falls behind because it draws above the console's resolution says « Resolution too heavy for this PC: lower it with F2 », once. Only the PlayStation did; the Saturn, which
draws its finer picture on the processor, and the Nintendo 64 now do too. Supersampling counts as the resolution it draws at. At the console's own resolution nothing is watched.

**Checked:** the figure each machine gives for every choice of its page (`tests/test_saturn_adapter.py`, `tools/n64_sticks_selftest.py`); the notice itself is the kit's, unchanged. No slow PC was tried.

**What moves:** the host stamps of the two machines, already moved in this release.
