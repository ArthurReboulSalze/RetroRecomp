"""The pinned engine of the CD-i machine and what the converter changes in its copy of it (Retro-Recomp's own code, MIT).

The machine is cdiPC (vs-sr-dev/cdipc, MIT, Samuele Voltan): a Mono-I player in C (the SCC68070, the MCD212, the CDIC, the slave processor, the
battery memory). It is fetched at its pinned revision when a conversion needs it and never changed: a conversion compiles an adapted copy, whose
edits are the text replacements below, each found exactly as often as it says or the conversion stops.

Compiled: the machine only. Its disc containers and decoders, its window and its serial port are not: the disc is read by our own provider
(native/cdi_machine/cdi_disc.c). Its model of the Digital Video cartridge with the MPEG decoders is compiled only into a game whose disc holds
MPEG video, with the player's own cartridge ROM (cdi_dvc.py); every other game has an empty slot (cdi_dvc_absent.c).

What the edits do: no host clock (the player's clock is a start date and the machine's own time) and no floating point in the sound (a table of
integers, so that Windows and Linux mix the same samples). Nothing of CD-RTOS is replaced: the player's own system boots, and the disc is started
by a press on its PLAY CD-I button (`cdi_conversion.PLAY`, the same for every disc).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import cdi_dvc
from .cdi_codegen import handlers
from .conversion_common import replace_counted, write_if_changed
from .core import ASSETS, ROOT, ConversionError, follow_pin, serialized_setup

ENGINE_URL = 'https://github.com/vs-sr-dev/cdipc.git'
ENGINE_REV = 'e1f57c9d40fa52ea97e05ef66d17086137ae92fa'

# The engine's files, below its src/.
SOURCES = ('m68k.c', 'scc68070.c', 'cdi.c', 'mcd212.c', 'slave.c', 'cdic.c', 'cdifs.c', 'os9trace.c')
HEADERS = ('m68k.h', 'scc68070.h', 'cdi.h', 'mcd212.h', 'slave.h', 'cdic.h', 'cdifs.h', 'os9trace.h', 'dvc.h', 'disc.h', 'os.h')
# Ours, below native/cdi_machine/.
OWN_SOURCES = ('cdi_machine.c', 'cdi_disc.c', 'cdi_dvc_absent.c', 'cdi_steps.c')
OWN_HEADERS = ('cdi_machine.h', 'cdi_access.inc', 'cdi_steps.h', 'cdi_regions.h', 'cdi_regions.inc')

# (file, text of the engine, text of the copy, occurrences).
EDITS = (
    # The player's clock: the machine's own time.
    ('cdi.c', '#include <time.h>\n', '#include "cdi_machine.h"\n', 1),
    ('cdi.c', "\tlong long clock_offset;     /* the player's clock minus the host's, in seconds */\n",
     '\tlong long clock_offset;      /* what the player has changed the clock by, in seconds */\n'
     "\tlong long clock_start;       /* the date the machine's time counts from */\n", 1),
    ('cdi.c', '''	const time_t t = time(NULL) + (time_t)m->clock_offset;
	const struct tm *tm = localtime(&t);
	const int v[7] = { tm->tm_sec, tm->tm_min, tm->tm_hour, tm->tm_wday + 1, tm->tm_mday, tm->tm_mon + 1, tm->tm_year % 100 };
''', '''	int v[7];
	rr_cdi_civil(m->clock_start + m->clock / CDI_CLOCK + m->clock_offset, v);
''', 1),
    ('cdi.c', '''	struct tm tm;
	memset(&tm, 0, sizeof(tm));
	tm.tm_sec = unbcd(m->nvram[0x1ff9] & 0x7f);
	tm.tm_min = unbcd(m->nvram[0x1ffa] & 0x7f);
	tm.tm_hour = unbcd(m->nvram[0x1ffb] & 0x3f);
	tm.tm_mday = unbcd(m->nvram[0x1ffd] & 0x3f);
	tm.tm_mon = unbcd(m->nvram[0x1ffe] & 0x1f) - 1;
	tm.tm_year = unbcd(m->nvram[0x1fff]);
	if (tm.tm_year < 70)
		tm.tm_year += 100;      /* 00-69: 2000-2069 */
	tm.tm_isdst = -1;
	const time_t t = mktime(&tm);
	if (t != (time_t)-1)
		m->clock_offset = (long long)t - (long long)time(NULL);
''', '''	const int year = unbcd(m->nvram[0x1fff]), month = unbcd(m->nvram[0x1ffe] & 0x1f);
	m->clock_offset = rr_cdi_seconds(year + (year < 70 ? 2000 : 1900), month < 1 ? 1 : month > 12 ? 12 : month,
		unbcd(m->nvram[0x1ffd] & 0x3f), unbcd(m->nvram[0x1ffb] & 0x3f), unbcd(m->nvram[0x1ffa] & 0x7f),
		unbcd(m->nvram[0x1ff9] & 0x7f)) - m->clock_start - m->clock / CDI_CLOCK;
''', 1),
    # The instructions run by a native step and by the interpreter, counted apart (never part of the machine's state).
    ('m68k.h', '\tint nmi_pending;            /* level 7 is edge-triggered */\n',
     '\tint nmi_pending;            /* level 7 is edge-triggered */\n\tunsigned long long rr_translated, rr_native, rr_interpreted;\n', 1),
    # The translated regions run between two events; what they cannot run goes one instruction at a time, as before.
    ('cdi.c', 'void cdi_run(cdi *m, long long clocks)\n{\n', '#include "cdi_regions.inc"\n\nvoid cdi_run(cdi *m, long long clocks)\n{\n', 1),
    ('cdi.c', '\t\tconst int c = m68k_step(&m->cpu) + m->wait;\n', '\t\tint c = rr_regions_run(m, end);\n\t\tif (!c)\n\t\t\tc = m68k_step(&m->cpu) + m->wait;\n', 1),
    # The slave's command 8A on channel 2 resets the player: CD-RTOS sends it when the title's last process ends, and the player's menu comes back. The engine
    # ignores it (Hotel Mario, after its game over, stopped there for good); what it does is a fact of MAME's cdislavehle.cpp (Reset System).
    ('slave.h', '\tint moved;                  /* the player set the position */\n',
     '\tint moved;                  /* the player set the position */\n\tint reset;                  /* the system asked for the reset of the player */\n', 1),
    ('slave.c', '\t\telse if (c[0] == 0xf0)\n\t\t\ts->nlcd = 0;\n', '\t\telse if (c[0] == 0x8a)\n\t\t\ts->reset = 1;\n\t\telse if (c[0] == 0xf0)\n\t\t\ts->nlcd = 0;\n', 1),
    ('cdi.c', '\t\tm->cpu.ipl = scc_level(&m->scc);\n\t\tm->pc_ring', '\t\tif (m->io.reset)\n\t\t\tcdi_reset(m);\n\t\tm->cpu.ipl = scc_level(&m->scc);\n\t\tm->pc_ring', 1),
    # Bit 0 of the audio control register: the decoder is idle. A start asked of an idle decoder (bit 11 without bit 13) answers it at once, a sound that ends on
    # coding FF sets it, reading clears it. The engine never set it, so the CD driver started every sound map through its fallback: a cyclic alarm, deleted by the first
    # interrupt. CD-RTOS puts a cyclic alarm back in its list after running it, interrupts open; deleted in between, it ended in the list twice and the player stopped
    # (Zelda's Adventure, Pinball). The bit is a fact of MAME's cdicdic.cpp and of the driver itself (42b448 to 42b464 in the 220 F2 ROM).
    ('cdic.c', "\t\tif (c->play == PLAY_DISC)\n\t\t\tc->zbuf &= (uint16_t)~0x0800;\n", "\t\tif (c->play == PLAY_DISC)\n\t\t\tc->zbuf &= (uint16_t)~0x0800;\n\t\tc->zbuf |= 1;\n", 1),
    ('cdic.c', '\tcase 0x3fa: return c->zbuf;\n', '\tcase 0x3fa: v = c->zbuf; c->zbuf &= 0xfffe; return v;\n', 1),
    ('cdic.c', '\t\tc->zbuf = v;\n', '\t\tc->zbuf = (v & 0x2800) == 0x0800 && c->out_ready >= c->out_count ? v | 1 : v;\n', 1),
    # A sector in is announced only while bit 14 of the data buffer register is set: the CD driver's interrupt service does not look at XBUF otherwise (42b04c to 42b068 in the
    # 220 F2 ROM). The engine kept the interrupt of the last sector when the driver stopped a play, so the CPU served it for ever (Link: The Faces of Evil, a press in the
    # first 90 fields of its film). What a write without bit 14 does is a fact of MAME's cdicdic.cpp.
    ('cdic.c', '\t\tif (!(v & 0x4000))\n\t\t\tstop(c);\n', '\t\tif (!(v & 0x4000))\n\t\t{\n\t\t\tstop(c);\n\t\t\tc->xbuf &= 0x7fff;\n\t\t}\n', 1),
    # A change of disc (the tray out and in again, by the game's own eject or by the player's hand). The player's CD driver learns the disc's base from a second
    # request (B1), which it makes only when the status (B0) has bit 6 of its disc byte set; the engine never set it, so after a change the driver kept waiting for a
    # base it had never asked for, for ever (Creature Shock, the disc 1 to disc 2 prompt: a black screen). Bit 6 is that bit in both the 220 F2's driver (42d41c to
    # 42d42e) and the driver the game loads. It is set from the first tray closing on, so a game that never changes disc runs exactly as before.
    ('slave.h', '\tuint8_t status[3];          /* the last status reported */\n',
     '\tuint8_t status[3];          /* the last status reported */\n\tint fresh;                  /* a tray closed: the status asks for the disc base (bit 6) */\n\tint swapped;                /* the tray just closed (the CDIC takes it once) */\n', 1),
    ('slave.c', '\t\tb[1] = (uint8_t)s->disc;\n', '\t\tb[1] = (uint8_t)(s->disc | (s->fresh ? 0x40 : 0));\n', 1),
    ('slave.c', '\t\ts->tray = s->tray == SLAVE_TRAY_OPENING ? SLAVE_TRAY_OPEN : SLAVE_TRAY_CLOSED;\n\t\treport_status(s);\n',
     '\t\ts->tray = s->tray == SLAVE_TRAY_OPENING ? SLAVE_TRAY_OPEN : SLAVE_TRAY_CLOSED;\n\t\tif (s->tray == SLAVE_TRAY_CLOSED)\n\t\t\ts->fresh = s->swapped = 1;\n\t\treport_status(s);\n', 1),
    ('slave.c', '\ts->sent_x = s->sent_y = -1;\n\ts->tray = SLAVE_TRAY_CLOSED;\n}\n', '\ts->sent_x = s->sent_y = -1;\n\ts->tray = SLAVE_TRAY_CLOSED;\n\ts->fresh = s->swapped = 0;\n}\n', 1),
    # A drawer closing is still a drawer open to the CD driver: it takes the status 2 for a disc ready and read the label before the disc was in.
    ('slave.c', '\tcase SLAVE_TRAY_CLOSING: b[2] = MECH_BUSY; break;\n', '\tcase SLAVE_TRAY_CLOSING: b[2] = MECH_OPEN; break;\n', 1),
    # The driver keeps the data buffer's turn (bit 0 of the data buffer register) at each sector in, and when the next one has the same turn it takes it for a sector it
    # missed and reads the other buffer (42d4c0, 7d0f0 in the driver the game loads). The engine started every read on buffer 1, whatever the turn of the last sector
    # before it: the first read after a change of disc, which interrupts a film in the middle, then read the wrong buffer and the file system refused the disc's
    # label (E$BTyp). The first read after a change now starts on the turn after the last sector's, as the drive's own alternation does.
    ('cdic.h', '\tint play_started;           /* a buffer has been played (the next one frees it) */\n',
     '\tint play_started;           /* a buffer has been played (the next one frees it) */\n\tint swapped;                /* a disc was changed: the next read starts on the turn after the last sector\'s */\n\tint last_buf;               /* the turn (bit 0 of the data buffer register) of the last sector in */\n', 1),
    ('cdic.c', '\tc->data_next ^= 1;\n\tuint8_t *b = c->ram + (c->dbuf & 5) * 0xa00;\n', '\tc->last_buf = c->dbuf & 1;\n\tc->data_next ^= 1;\n\tuint8_t *b = c->ram + (c->dbuf & 5) * 0xa00;\n', 1),
    ('cdic.c', '\t\tc->dbuf = v;\n\t\tc->data_next = !(v & 1);\n',
     '\t\tc->data_next = c->swapped && (v & 0x8000) ? !c->last_buf : !(v & 1);\n\t\tif (v & 0x8000)\n\t\t\tc->swapped = 0;\n\t\tc->dbuf = v;\n', 1),
    ('cdi.c', '\t\t\tslave_line(&m->io);\n', '\t\t\tslave_line(&m->io);\n\t\t\tif (m->io.swapped)\n\t\t\t{\n\t\t\t\tm->io.swapped = 0;\n\t\t\t\tm->cd.swapped = 1;\n\t\t\t}\n', 1),
    # The sound: integers only.
    ('cdic.c', '#include <math.h>\n', '#include "cdi_machine.h"\n', 1),
    ('cdic.c', '\tdouble g[4];\n', '\tint64_t g[4];\n', 1),
    ('cdic.c', '0.0 : pow(10.0, -c->atten[i] / 20.0);', '0 : rr_cdi_gain[c->atten[i]];', 1),
    ('cdic.c', '\t\t\tdouble o[2] = { v[0] * g[0] + v[1] * g[3], v[0] * g[1] + v[1] * g[2] };\n',
     '\t\t\tconst int64_t o[2] = { (v[0] * g[0] + v[1] * g[3]) / 32768, (v[0] * g[1] + v[1] * g[2]) / 32768 };\n', 1),
)


def adapted(checkout: Path) -> dict[str, str]:
    """The engine's files as the conversion compiles them."""
    texts = {name: (Path(checkout) / 'src' / name).read_text(encoding='utf-8') for name in (*SOURCES, *HEADERS)}
    for name, old, new, count in EDITS:
        texts[name] = replace_counted(texts[name], old, new, count=count, error=lambda lost, name=name: ConversionError(
            f'The pinned CD-i engine changed: {name} no longer holds {lost.strip()[:80]!r}.'))
    texts['cdi.c'] += '\n#include "cdi_access.inc"\n'
    texts['m68k.c'] = handlers(texts['m68k.c'])
    return texts


def machine_sources(cartridge: bool = False) -> tuple[str, ...]:
    """The machine's source files: with the Digital Video cartridge, its own instead of the empty slot's."""
    if cartridge:
        return (*SOURCES, *cdi_dvc.SOURCES, *(name for name in OWN_SOURCES if name != 'cdi_dvc_absent.c'))
    return (*SOURCES, *OWN_SOURCES)


def stage(checkout: Path, target: Path, cartridge: bool = False) -> Path:
    """Write the adapted engine and our own machine files to `target` (a file is only written when its text changes)."""
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for name, text in adapted(checkout).items():
        write_if_changed(target / name, text.encode('utf-8'))
    for name in (*OWN_SOURCES, *OWN_HEADERS):
        write_if_changed(target / name, (ASSETS / 'native/cdi_machine' / name).read_text(encoding='utf-8').encode('utf-8'))
    if cartridge:
        cdi_dvc.stage(checkout, target)
    return target


@serialized_setup
def source(emit: Callable[[str], None] = print) -> Path:
    """The pinned engine under `.deps` (cloned when absent, never reset when it carries edits)."""
    deps = ROOT / '.deps'
    deps.mkdir(exist_ok=True)
    checkout = deps / 'cdipc'
    follow_pin(checkout, ENGINE_URL, ENGINE_REV, deps / 'cdipc-setup.log', emit)
    return checkout


def check_engine(checkout: Path) -> None:
    missing = [name for name in (*SOURCES, *HEADERS) if not (Path(checkout) / 'src' / name).is_file()]
    if missing:
        raise ConversionError(f'The CD-i engine lacks {", ".join(missing)}.')
