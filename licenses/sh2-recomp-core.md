# sh2-recomp-core (the SH-2 of the Sega 32X)

The two SH-2 of a Sega 32X game run the operations, the interpreter and the models of the cache and on-chip registers of
[mstan/sh2-recomp-core](https://github.com/mstan/sh2-recomp-core) at `2b2c7f9e3fe5`, fetched at that revision when they are needed (no copy in this
repository) and adapted by the replacements listed in `retrorecomp/sh2_core.py`. Its code generators are not used: the native runs are written by
`retrorecomp/sh2_chain.py` and run in `native/sh2_chain/`, both our own (MIT).

Its `LICENSE-SCOPE.md` classes the repository as MIT and names the SH-2 implementation as its author's own contribution.

## Licence

```
MIT License

Copyright (c) 2026 Matthew Stanley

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
```
