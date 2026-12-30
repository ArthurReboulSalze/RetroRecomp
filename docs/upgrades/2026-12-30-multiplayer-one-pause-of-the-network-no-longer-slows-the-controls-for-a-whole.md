## Multiplayer: one pause of the network no longer slows the controls for a whole match (1.20.0, no stamp moves)

- **The fault.** The host chooses the input delay (the time between your button and the game) once, from half a second of measures before the first frame. If the Wi-Fi or a PC stood still for a moment just then, a good link was taken for a very slow one, and the match kept up to 10 or 15 frames of delay until its end.
- **Now** one pause during the measure, up to about a second, is seen for what it is and left out. The match then starts after about three seconds instead of one or two.
- **A bad link keeps the delay it needs.** A Wi-Fi that stands still again and again, answers that come late one by one and a link that is slow all along all count, and such a link is measured longer, so it is judged better than before. A calm link starts as fast as before, with the same delay.
- **What it cannot tell:** a link that stands still only once in two or three seconds or more looks like a single pause, and one that happens not to stop in the first half second looks calm, as before.
- **The room log says what was measured** for each match: the times, how many answers were late, the pause left out if there was one, and the delay chosen.
- **With an older version on the other PC** the match plays as before: nothing the PCs send has changed. The host's version is the one that counts.
- **What moves:** no stamp. No game has to be converted again.
