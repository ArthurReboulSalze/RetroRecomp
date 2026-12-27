## Nintendo NES: old dumps signed by their tool are read (1.15.7)

Many old NES dumps, and the hacks made from them, carry a text in their header where the board's number is now read (« DiskDude! » is the
best known). A plain Super Mario Bros. hack was then taken for a cartridge we do not run, and refused.

- **What happens now.** That text is ignored, and the game converts on its own board. The log says it. Your file is not changed.
- **Nothing else changes:** clean headers and NES 2.0 headers read as they are written. No file is read again in a saved list.
- **Not every such file will convert.** A hack can still fail for a reason of its own, and a few dumps lost the high half of their board's
  number under the text: those need a corrected header ([NES.md](NES.md#old-dumps-with-a-text-in-their-header)).
- **A refusal says why more often.** The images of a Magic Card copier (mappers 6, 8 and 17) and the NHK Gakuen cartridges (mapper 547)
  now get their own sentence whatever their header, instead of the general one about sizes and flags.

**What moves:** the **game stamp** of the NES, which already moves in this release. A game with any other header is built from the same bytes.

**Proof:** `tests/test_nes_old_headers.py`, on authored headers: eight texts on seven mappers, the clean header of all 256 mapper numbers, and NES
2.0 headers. No old dump of that kind was at hand, so three real cartridges were given such a header (Excitebike, Mega Man, and Super Mario
Bros. with an empty trainer). They convert with no interpreted cycle and match the reference interpreter, and their title screens were
seen on pictures drawn without a window. No player's hack was tried.
