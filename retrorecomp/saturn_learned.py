"""The sound and DSP programs a Sega Saturn game's preparation run went through.

A game may load one sound driver for its demo and another for its race, and as many effect programs; the memory left at the end of the run
holds the last of each only. The engine's runner writes each one it meets (`--learn-programs`, 11-learn-programs.patch) and this module turns
them into what the engine's build compiles. The staged title build imports `learned_programs` from here (`saturn_engine.ADAPTATIONS`).
"""


# A driver whose stack stands far above it, at the end of the sound RAM for instance, has its samples between the two: its first 64 KiB.
SPAN_MAX, SPAN_FAR = 0x40000, 0x10000
# A driver may start inside the vector table, past the vectors it uses (Die Hard Arcade: 120h, after its interrupts).
FIRST_CODE = 0x80


def learned_programs(folder, sound_ram):
    """`(spans, scsp, scu)` of the run whose images are in `folder` (`learned-*`): the sound drivers as (address, bytes), and the files of
    the two DSPs' programs. `sound_ram`: the sound RAM at the end, the latest state of the driver it holds, so it replaces that driver's
    earlier image. A driver's span goes from its first instruction to its initial stack, as its reset vectors give them (SPAN_MAX, SPAN_FAR).
    The engine compiles it as a guarded catalog (native only where the words are those seen), so data inside costs build time, never correctness. Vectors that
    are not a plausible driver give no span."""
    spans = {}
    for ram in [path.read_bytes() for path in sorted(folder.glob('learned-sound-*.ram'))] + [sound_ram]:
        stack, start = int.from_bytes(ram[0:4], 'big'), int.from_bytes(ram[4:8], 'big')
        if len(ram) < 8 or start & 1 or not FIRST_CODE <= start < stack <= len(ram) or not any(ram[start:start + 256]):
            continue
        end = stack if stack - start <= SPAN_MAX else start + SPAN_FAR
        spans[start, ram[start:start + 256]] = (start, ram[start:end])
    return list(spans.values()), sorted(folder.glob('learned-scsp-*.dsp')), sorted(folder.glob('learned-scu-*.dsp'))
