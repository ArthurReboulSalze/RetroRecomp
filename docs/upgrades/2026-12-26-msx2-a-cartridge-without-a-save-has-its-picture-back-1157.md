## MSX2: a cartridge without a save has its picture back (1.15.7)

- **The fault:** an MSX2 or MSX2+ cartridge that keeps no save (Vampire Killer) showed its left and right halves mixed line by line, on every
  system. The host made its picture's store before it knew the machine's video chip, and read rows of 544 pixels as rows of 272.
- **Now** the store always follows the video chip. The Scale2x filter no longer writes past its buffer in these games.
- Disks, cartridges with a save and MSX1 games were right and stay the same.
- **What moves:** the **host stamp** of the MSX, MSX2 and MSX2+. Convert an affected game again to get the fix.
- **Tried** on Vampire Killer, x86-64 and ARM64, before and after; Nemesis (MSX1) is unchanged. No MSX2+ cartridge was tried.
