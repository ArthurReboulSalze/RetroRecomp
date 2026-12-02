# m68k-recomp-core, scc68070 profile (four rules of the CD-i's static search)

Four rules of `retrorecomp/cdi_static.py` come from the `profiles/scc68070/function_finder.c` of
[mstan/m68k-recomp-core](https://github.com/mstan/m68k-recomp-core) at `e6673d7c1ae80c6d15a3367988fa41b8e7989ae8`: the callback of an interrupt registered with F$IRQ, the return of an OS-9
library call, the call through a constant in a register, and the run of branches behind an indexed jump. They are written again on our own walk of the modules. No file
of that repository is copied, fetched or compiled, and nothing of it is in a CD-i game.

At that revision its `LICENSE-SCOPE.md` puts every file under the MIT licence below, except four files of `profiles/genesis`, which are not used here.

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
