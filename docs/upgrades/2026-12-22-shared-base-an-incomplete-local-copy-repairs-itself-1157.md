## Shared base: an incomplete local copy repairs itself (1.15.7)

- **The update no longer stays stuck.** When `Retro-Recomp-base.zip` was no longer beside the program, or a file of the local base had been
  deleted, every update of the shared base ended with « the downloaded files did not pass their checks », and so did the next one. The same
  update now fetches the complete base instead, by itself, and ends on the latest number.
- **The log says so** before that download starts, with its size: the complete base is much larger than a difference (about 350 MiB
  against 40 MiB in December 2026). It can be cancelled like any update.
- If the complete base cannot be fetched either, the base already here stays in use and the message says why. A base with nothing missing is
  updated as before, by the small difference alone.
- `doctor` counts the missing entries on its « Shared base » line, and in `doctor.json` (`shared_base.missing`).
- **What moves:** no stamp. No game needs a new conversion.
