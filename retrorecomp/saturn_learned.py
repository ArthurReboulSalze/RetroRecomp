"""The sound and DSP programs a Sega Saturn game's preparation run went through.

A game may load one sound driver for its demo and another for its race, and as many effect programs; the memory left at the end of the run
holds the last of each only. The engine's runner writes each one it meets (`--learn-programs`, 11-learn-programs.patch) and this module turns
them into what the engine's build compiles. `learned_programs` is put as it is into the staged engine's title build
(`saturn_engine.ADAPTATIONS`, read with `inspect.getsource`), so it uses nothing outside itself.
"""


def learned_programs(folder, sound_ram):
    """`(spans, scsp, scu)` of the run whose images are in `folder` (`learned-*`): the sound drivers as (address, bytes), and the files of
    the two DSPs' programs. `sound_ram`: the sound RAM at the end, the latest state of the driver it holds, so it replaces that driver's
    earlier image. A driver's span goes from its first instruction to its initial stack, as its reset vectors give them: the engine compiles
    it as a guarded catalog (native only where the words are those seen), so data inside costs build time, never correctness. Vectors that
    are not a plausible driver give no span."""
    spans = {}
    for ram in [path.read_bytes() for path in sorted(folder.glob('learned-sound-*.ram'))] + [sound_ram]:
        stack, start = int.from_bytes(ram[0:4], 'big'), int.from_bytes(ram[4:8], 'big')
        if len(ram) < 8 or start & 1 or not 0x400 <= start < stack <= len(ram) or stack - start > 0x40000 or not any(ram[start:start + 256]):
            continue
        spans[start, ram[start:start + 256]] = (start, ram[start:stack])
    return list(spans.values()), sorted(folder.glob('learned-scsp-*.dsp')), sorted(folder.glob('learned-scu-*.dsp'))
