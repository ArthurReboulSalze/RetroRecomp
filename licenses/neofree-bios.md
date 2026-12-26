# NeoFree BIOS (the system ROM of a Neo Geo game made without a player's own BIOS)

[NeoFree BIOS](https://github.com/ArthurReboulSalze/NeoFree-BIOS) is a free system ROM for the Neo Geo, written from nothing by its
own project and published under the MIT licence below. It is the only ROM Retro-Recomp holds
([NEOGEO.md](../docs/NEOGEO.md#neofree-bios)).

* **Version.** NeoFree BIOS 0.3, the project's own release file `rom/neofree-bios-0.3.zip`, unchanged:
  `assets/neofree-bios/neofree-bios-0.3.zip`, 525,866 bytes, SHA-256
  `9080eb70c9a96a174f787796c8a4d8dfcd27bbc75982480c60fa7445471b26dd`. `retrorecomp/neogeo_neofree.py` holds the version and both
  checksums, and `tools/prepare_publication.py` refuses any other content under that name, and any other ROM.
* **In the game.** A Neo Geo game made with NeoFree BIOS embeds that archive and this notice. A game made with a player's own BIOS
  holds neither.

## Licence (from the archive's `LICENSE.txt`)

MIT License

Copyright (c) 2026 the NeoFree BIOS contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
