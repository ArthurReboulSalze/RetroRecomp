"""Tests that read pinned upstream sources skip, with a reason, when a tree does not have them.

The pinned sources live in `.deps/`, which a bare checkout (the public CI job) never downloads. `needs_smsgg_engine` guards every
file the Z80 chain tests and their self-tests read from the smsggrecomp checkout, so one guard serves them all.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SMSGG_ENGINE = ROOT / '.deps' / 'smsggrecomp'
# Every file of the checkout that the Z80 chain tests, or the tools they run, open (prepare_reference, prepare_cpu_headers,
# the glue and the runtime header); the recompiler folder is copied whole.
SMSGG_ENGINE_NEEDS = ('runner/external/superzazu/z80.h', 'runner/external/superzazu/z80.c', 'runner/glue.c',
                      'external/z80-recomp-core/include/sms_runtime.h', 'recompiler/src')


def smsgg_engine_present() -> bool:
    return all((SMSGG_ENGINE / part).exists() for part in SMSGG_ENGINE_NEEDS)


needs_smsgg_engine = unittest.skipUnless(smsgg_engine_present(), 'the pinned smsggrecomp sources are not downloaded (.deps)')


def generator_changed(machine: str, module: str, pins: str) -> str:
    """What a machine's pin test says when a source of its code generator changed: the rule of docs/AGENTS_GUIDE.md, written once."""
    return (f'A generator source of the {machine} changed. Where the text generated for it may differ, raise {module}.GENERATOR_REVISION (the paths '
            f'qualified by the old code must be validated again), then update {pins}. Where that text is the same, the pin follows without a raise: show '
            'it (the body generated for every operation, before and after) and add a dated line above the revision.')
