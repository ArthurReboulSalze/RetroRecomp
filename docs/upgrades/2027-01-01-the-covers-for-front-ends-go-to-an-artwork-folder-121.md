## The covers for front-ends go to an Artwork folder, and gamelist.xml names them (1.21)

With « Write gamelist.xml » on:

- The covers copied for front-ends are now in Retro-Recomp's own `Artwork` folder, beside the default `Games`:
  `Artwork/<machine folder>/covers/<exe name>.png`, no longer `Games/media/…`. The first start of 1.21 moves the pictures
  Retro-Recomp wrote; yours, and the ones you changed, stay where they are.
- `gamelist.xml` now names each cover in `<image>`, for Batocera and RetroBat, unless the entry already has one: yours and a
  scraper's are never changed. An existing file gets it the next time it is written (a conversion, or « Write gamelist.xml
  now »). A games folder on another disk than Retro-Recomp gets none, and so does one whose path would go through a folder
  named after your user account. Games carried elsewhere show no picture: copy `Artwork` beside `Games`, in the same places,
  to keep them.
- Deleting a game, or « Remove the box art », takes our picture and our link with it, once no other game uses the picture.
- A picture that cannot be written no longer stops `gamelist.xml`.
- **Linux:** 1.20.0 cut a game's name at its last dot for the picture (`Super Mario Bros. 3` gave `Super Mario Bros.png`, and
  two such games shared it). The next write of that folder removes the wrongly named picture. Each game's own comes when
  that game is written again: « Write gamelist.xml now » does them all, a conversion only the converted game.
- Pictures 1.20.0 left for games since deleted or renamed are removed at the next write of their folder.

The 1.15.3 note called these covers « ES-DE style », but no front-end showed them by itself. **We have not tried them in
Batocera, RetroBat or ES-DE**: what follows comes from their documentation and source code.
[BOXART.md](BOXART.md#covers-for-front-ends).

**ES-DE** does not read `<image>`. Set *Main menu > Other settings > Game media directory* to the `Artwork` folder (installed
on Windows: `%LOCALAPPDATA%\Programs\Retro-Recomp\Artwork`; on Linux: `~/.local/opt/Retro-Recomp/Artwork`; else beside the
program). It has one media folder for all its systems, and finds ours only for a system named like our folder (`Mega Drive`).

- **What moves:** no stamp.
