## The shared 68000: what the review of 22 December settled (1.15.7)

An independent review read the chain that every 68000 machine but the Amiga and the Atari ST runs on ([CPU_68000.md](CPU_68000.md)).

- **`NEGX` borrows whenever X is set.** `NEGX` of zero with X set cleared C and X; the 68000 sets both, so a 64-bit negate followed by a third
  limb or a branch on carry went wrong. The arcade boards already had it right; the Mega Drive, 32X, Mega-CD, Neo Geo, CPS-1, CPS-2 and X68000
  now share the same line.
- **A word that is no 68000 instruction is the illegal instruction everywhere.** The pinned decoder also reads some 7,400 words as instructions
  that only a later CPU has, or that none has (a byte operation on an address register, an immediate destination, bit fields, `MOVE` from CCR): the
  Mega Drive ran them so on both of its paths, the Neo Geo, CPS-1, CPS-2 and X68000 in their translated steps only, the
  Mega-CD in its interpreter. They now take vector 4, as on the chip and as Musashi does. The words are written from the manual (`native/md_exception_decode.h`) and equal Musashi's table on all 65,536.
  On the Neo Geo, CPS-1, CPS-2 and the arcade boards, whose program ROM is translated whole, these words (thousands per game, nearly all data) share one
  native body instead of one each, line A and line F with them: fewer step bodies than in 1.15.6, the same behaviour.
- **A branch or a jump to itself ends the slice at once** on the Neo Geo, CPS-1 and CPS-2, as their reference does (the X68000 already did): a
  game that waits for an interrupt that way is woken on the same clock on both paths.
- **Mega Drive, 32X and the Mega-CD's main 68000: `TAS` on memory loses its write, as on the console.** The CD unit's 68000 keeps it. Gargoyles skipped its first level and went straight to the Continue
  screen, and Ex-Mutants lost objects (birds, bonuses, platforms); both now show the scenes MAME shows at the same frames. Nothing
  is stored, in memory or in a register of the console; the write keeps its clocks. The other machines complete the write, as their boards do.

**What moves:** the **game stamp** of every machine that owns a file of the chain; no host or build stamp, and no machine without a 68000. New with
this change: Mega Drive, 32X, Mega-CD, Neo Geo, X68000, Y Board, GX400, the three other Konami boards (Run and Gun, TMNT 2, X-Men) and the Saturn (in
development, offered nowhere). Already converted again in 1.15.7 for another reason: Amiga 500 and 1200, Atari ST, CPS-1, CPS-2, System 16, 18 and 24,
X Board, the first Konami board. The arcade boards' own `NEGX` was right before: their translated text changes on the words that are no instruction, and
`NEG` and `NOT`, which share the pinned body of `NEGX`, carry its new line, which never acts for them (X is not read there).

**Quick states of 1.15.6 that are refused** (« No compatible quick state to load », the file is left as it is; the in-game saves are untouched
and load as before):

- **Mega Drive, 32X and Mega-CD**: the 68000's own files changed, the words that are no instruction and the write `TAS` loses.
- **Neo Geo**: its native 68000 changed (the same words, the branch to itself).
- **CPS-1 and CPS-2**: refused in 1.15.7 already, for the board model of Street Fighter II World 910228; the same change of the 68000 is in it.
- **X68000, Amiga 500 and 1200, Atari ST**: refused in 1.15.7 already, as at every move of one of their stamps (the C64 and the Nintendo 64 too,
  for [the host kit's review](#every-machine-the-host-kits-review-1157), not for this change).

The Super Nintendo, PC Engine, PC Engine CD, GX400, System 16, 18 and 24, X Board and Y Board, and the three other Konami boards keep theirs.
`tests/test_state_keys.py` now fails when a key moves without a declared line (`tests/state_keys.json`).

**Shared paths of the CPS-1, X68000, Mega-CD and Atari ST:** their engine keys move with this change (revisions 20, 3, 5 and 2), so a path qualified by
1.15.6 waits for one conversion again; the Amiga's had moved in 1.15.7 already. The table of instruction lengths a record is read with changes on 2,578
words, none of them an instruction of the 68000: an Atari ST, Amiga 500 or X68000 record that holds one is read otherwise, or refused whole. The keys now also see the decode rules, the step helpers and the shared parts they were built from without saying so; an edit of the
Neo Geo's chained run or of the Mega Drive's prefetch no longer moves them.
