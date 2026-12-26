## Commodore Amiga 1200: the instruction cache a slave asks for is on (1.15.7)

WHDLoad starts a game with the processor's caches off when it does not use an MMU, and a slave turns the instruction cache on with
`resload_SetCPU`. The converter answered that call and did nothing, so these games ran on a 68EC020 without its cache, slower than on the real
machine. Super Stardust could not finish drawing the bonus of a level within its frame: the numbers flickered and fire never led to the next
level. The call now switches the cache (`WCPUF_IC`; `rr_resload.c`), as `resload_SetCACR` already did; both
leave the cache empty, as WHDLoad's do. The modes of an MMU and of larger
processors still do nothing, and the Amiga 500's 68000 has no cache.

With the cache on, a second fault showed: the texts before a mission of Super Stardust and the map of Alien Breed: Tower Assault were garbled.
Such a game starts a blit and asks at once whether the Blitter is busy; the machine's Blitter said so two colour clocks late, so the game went
on and changed the pointers of the blit under way. On the Amiga 1200 the Blitter is now busy from the write that starts it, as it already
was on the CD32 (`amiga_vamiga.py`). An Amiga 500 keeps the delay.

**What moves:** the game stamps of the Amiga and the Amiga 1200, which share the file. An Amiga 500 game computes the same frames. An Amiga 1200
game whose slave asks for the cache runs at another pace: it stays as it was until it is converted again, and its quick states are refused
then, as between any two Amiga builds.
