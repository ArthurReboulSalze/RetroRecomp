# Animated credits and module playback

The Master System and Game Gear cells credit **mstan/smsggrecomp** with the
explicit line “Used with mstan’s permission · noncommercial use”, translated
into all eight interface languages. The project owner confirms having obtained
this permission directly from the author. It concerns that engine and the
project's noncommercial use, as documented in [the third-party notices](../THIRD_PARTY_NOTICES.md);
it is not a general MIT relicense or an authorization for unrelated components.

The credits include a **Sharp X68000** cell marked with its
noncommercial terms. Its clickable repositories credit
hissorii/px68k with the authors of its machine code named in the line itself
(Kenjo for WinX68k/Keropi, NONAKA Kimihiro for xkeropi, cisc for FMGEN), the
Geolith/Musashi CPU baseline (Karl Stenerud's Musashi), GenesisRecomp and
m68k-recomp-core, and PX68k/Libretro as the earlier development reference, no
longer compiled. The machine sources are fetched at their pinned revisions on
first conversion. See [X68000 status](X68000.md) and the
[machine runtime notices](../licenses/x68000-machine.md).

First included in release 1.1.4; the window, and this page with it, were rewritten in Rust for 1.15.0.

The credits are a page of the window (`gui/src/credits.rs`), in the colours of its theme. Behind the text, a small scene is drawn by the
window itself, without the graphics card's 3D functions: a floor running to the horizon, 64 stars that come closer, waves, and two
wireframe cubes that cross the stage and bounce at its edges. It is drawn twenty times a second. A slower PC sheds the costlier
effects by itself, from full to light, then minimal, and the choice is remembered.

The logo stands in the band at the top of the page, with the sound button. The machines have their boxes and links (boards built on the same projects share one), then come what Retro-Recomp
brings itself, its contributors, the Retro-Recomp lettering (it opens the site), the thanks, the links to the notices and to ChipLoom, and last the site's address, which opens it. A component that a licence page names and no box does is in the notices. The list glides by itself, waits at each end and turns back. It stays still while the pointer is on a link or while you drag it, and a wheel turn or an arrow
key moves it by hand before it glides on.

The three supplied ChipLoom compositions are original four-channel `M.K.` MOD
files under `MEDIAS/trackers_chiploom`. A random selection excludes the previous
track, including across application restarts. The sound button's state and the last selection
use a small `datas/settings/credits-player.json`; no updates are written during playback.
The footer shows the track's title and the level of its four channels. The author's name links to the author's GitHub,
and the music's line, near the end, to [ChipLoom](https://github.com/ArthurReboulSalze/ChipLoom).

Playback uses **libxmp-lite 4.7.3**, also used as a reference by ChipLoom, with
**miniaudio 0.11.23** for native device output. Patterns, sample loops, notes and
effects are decoded live at 48 kHz stereo, with spline interpolation. There is no
WAV/MP3 conversion, FFmpeg process, web view, downloaded player or network access
when opening credits. Music has its own native callback, played by the converter beside the window
(`retrorecomp/credits_music.py`): the drawing never fills the audio buffer. An unavailable device leaves the credits usable.
The frame-buffer assembly used to read the levels is checked against the full
reference decoder for identical PCM.

Build the native player with `python tools/build_credits_audio.py`. The script
downloads pinned sources and verifies their SHA-256 values. CMake and a native
C compiler are build dependencies only. Both converter packaging scripts embed
the resulting library and the three MODs. The player, soundtrack and UI modules
are excluded from generated-game compiler inputs. They are never linked into
generated games. The **Bundled licenses and notices** button of
the credits opens every full notice.

Validation: `python -m unittest tests.test_credits tests.test_languages` and
`python tools/credits_selftest.py`. Optional `--reference <libxmp-library>` compares
three minutes of each supplied track byte for byte with the full reference
decoder; `--device` checks native playback/mute/close. These checks do not replace
listening and the user's approval of the animated presentation.
