## ROM folders: a machine's folder that is a link is found (1.15.7)

With the machines' folders under the main one made as links to another disk or a network drive (symbolic links or junctions), the ROM folders
sheet showed every machine as « Missing », and a reconversion did not look there (WhizKid87, 1.15.6, a RetroBat folder).

- **A link to a folder is read as the folder it leads to:** in the sheet, in its list of folders, by the button that puts a machine's games in the
  queue, and by a reconversion that looks for its ROM, links inside the machine's folder included.
- **No folder is read twice:** two names of one machine that lead to one folder count once, and a link that leads back up is not entered.
- **A link that leads nowhere** (the network drive is off) stays « Missing », and « Create missing folders » creates nothing through a link.
- **What moves:** no stamp (the converter looks for files; nothing of it goes into a game).
