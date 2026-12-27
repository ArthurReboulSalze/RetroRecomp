## Commodore 64: disks whose program starts by itself are converted (1.15.7)

One player's batch had 46 disks refused with « load"…",8,1 started nothing in 9000 frames ». None of those disks is here; two causes that end in this very
message were found on other original disks, both in how the converter told that a program had started:

- **A menu in BASIC that starts by itself** was on screen, waiting for a key, and never counted as started (World Class Leaderboard's second side). It now is, half
  a second after the drive stops.
- **A small program that loads the whole game through the KERNAL** at the drive's own speed could need more than three minutes. The conversion now waits up to five;
  it also stops waiting as soon as the program starts, so the other games convert a little faster.
- **A program in the RAM under the ROMs** counts as started too, and `RUN` is no longer typed as the answer to a BASIC program's own question.
- **A refusal says more:** where the processor was, the line of the BASIC program, the drive's motor and track, and when the picture last changed. A run that dies
  (« replay failed ») gives its exit code and the last frame it reached.
- **To do for such a disk:** convert it again. If it is still refused, the new message is what a report needs.
- **What does not change:** the frame at which the disks that already converted start, on the seven compared.
- **What moves:** the **game stamp of the Commodore 64** only, already moved in this version.
