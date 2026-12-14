"""Split a generated SH-2 function file into pieces the compiler can take side by side.

The engine's generator writes one C file per module. A whole game mode (500 KB of SH-2 code) gives more than 80 MB of C, which one compiler
process needs a quarter of an hour and 7 GB for. `split_functions` is put as it is into the staged engine's title build
(`saturn_engine.ADAPTATIONS`, read with `inspect.getsource`), so it uses nothing outside itself.
"""


def split_functions(source, symbol, limit=8 << 20, whole=12 << 20):
    """The files that make the module of `source` (itself first): itself when it is not over `whole` bytes, else a copy without the function
    bodies and pieces of at most about `limit` bytes of bodies. The text of every body is unchanged; the functions only lose `static`, their
    names already carry the module's symbol."""
    import re
    parts = source.parent / (source.stem + '-parts')
    if source.stat().st_size <= whole:
        for old in parts.glob('*.c') if parts.is_dir() else ():
            old.unlink()
        return [source]
    text = source.read_text(encoding='ascii')
    start = re.compile(r'^static (Sh2FunctionResult fn_[0-9a-f]{8}\(Sh2FunctionContext \*context\))\n\{\n', re.M)
    bodies = [match.start() for match in start.finditer(text)]
    tail = text.index(f'\nconst Sh2FunctionEntry {symbol}[]', bodies[-1]) + 1
    tables = text.index(f'\nstatic const Sh2Function {symbol}_index[]') + 1
    lookup = next(line for line in text[tables:bodies[0]].splitlines() if line.startswith(f'#define {symbol}_lookup('))

    def public(part):
        return re.sub(r'^static (?=Sh2FunctionResult fn_[0-9a-f]{8}\(Sh2FunctionContext \*context\))', '', part, flags=re.M)

    shared = public(text[:tables]) + f'extern const Sh2FunctionCode {symbol}_image;\n{lookup}\n\n'
    pieces, first = [], bodies[0]
    for at in [*bodies[1:], tail]:
        if at - first >= limit or at == tail:
            pieces.append(shared + public(text[first:at]))
            first = at
    parts.mkdir(exist_ok=True)
    out = []
    for name, piece in [('main', public(text[:bodies[0]] + text[tail:])), *((f'{n:02d}', piece) for n, piece in enumerate(pieces))]:
        path = parts / f'{symbol}-{name}.c'
        if not path.is_file() or path.read_text(encoding='ascii') != piece:     # an unchanged piece is not compiled again
            path.write_text(piece, encoding='ascii', newline='\n')
        out.append(path)
    for old in parts.glob('*.c'):
        if old not in out:
            old.unlink()
    return out
