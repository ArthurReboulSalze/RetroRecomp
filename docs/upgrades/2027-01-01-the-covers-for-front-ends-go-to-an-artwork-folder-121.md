## The covers for front-ends go to an Artwork folder (1.21)

The covers copied for front-ends (option « Write gamelist.xml ») are now in Retro-Recomp's own `Artwork` folder, beside the
default `Games`: `Artwork/<machine folder>/covers/<exe name>.png`, no longer `Games/media/…`. A games folder you chose
elsewhere is no longer given a `media` folder beside it. [BOXART.md](BOXART.md#covers-for-front-ends).

At its first start, 1.21 moves the pictures Retro-Recomp wrote. Your own pictures, and the ones you changed, stay in
`Games/media`. `gamelist.xml` does not change.

**A correction of the 1.15.3 note**, which called these covers « ES-DE style »: a front-end does not show them by itself.
`gamelist.xml` names no picture, which Batocera and RetroBat need, and ES-DE looks under its own system names (`megadrive`),
not our folder names (`Mega Drive`). This comes from their documentation and source code; we have not tried any of the three.

**If you had set ES-DE up to read `Games/media`** (a custom system named like our folder), point it once to the new folder:
*Main menu > Other settings > Game media directory*, then:

- Windows, installed: `Artwork` in `%LOCALAPPDATA%\Programs\Retro-Recomp` (type that in Explorer's address bar to get the full
  path)
- Linux: `~/.local/opt/Retro-Recomp/Artwork`
- Elsewhere: the `Artwork` folder beside the Retro-Recomp program.

ES-DE has one media folder for all its systems: move what else you keep in the old one to the new one too.

- **What moves:** no stamp.
