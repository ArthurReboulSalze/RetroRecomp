"""The bridge's own work: ROM patches handed in by the player, and the workers a batch's Pause and Stop must leave alone (R3).
No ROM and no patch file: rom_patch.apply is replaced."""
from __future__ import annotations

import queue
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import core, rom_patch
from retrorecomp.cover_apply import Outcome
from retrorecomp.cover_requests import CoverApplier
from retrorecomp.i18n import tr
from tests.bridge_host import bridge

ITEM = SimpleNamespace(path=Path('game.sms'), system='sms', title='Game')


def patched(record=None):
    return SimpleNamespace(path=Path('game (patched).sms'), title='Game (patched)',
                           record=record or {'patch': {'checked': True}})


class Patches(unittest.TestCase):
    def host(self, **attributes):
        return bridge(items={'row': ITEM}, patching=False, line=None, **attributes)

    def test_a_row_offers_a_patch_only_when_it_can_take_one(self):
        owner = self.host()
        self.assertFalse(owner.op_patch_offer('gone')['offered'])
        with patch.object(rom_patch, 'offered', return_value=False):
            self.assertFalse(owner.op_patch_offer('row')['offered'])
        with patch.object(rom_patch, 'offered', return_value=True), patch.object(rom_patch, 'has_copier_header', return_value=False):
            offer = owner.op_patch_offer('row')
            self.assertTrue(offer['offered'])
            self.assertTrue(offer['patterns'])
            owner.patching = True
            self.assertFalse(owner.op_patch_offer('row')['offered'], 'one patch at a time')

    def test_a_patch_that_names_another_machine_is_asked_about(self):
        owner = self.host()
        with patch.object(rom_patch, 'suggested_system', return_value='gg'):
            asked = owner.op_patch_suggest('row', 'Game GG2SMS.ips')
        self.assertEqual(asked['system'], 'gg')
        self.assertTrue(asked['machine'] and asked['original'])
        with patch.object(rom_patch, 'suggested_system', return_value=None):
            self.assertEqual(owner.op_patch_suggest('row', 'plain.ips'), {})

    def test_the_patched_copy_is_queued_and_said(self):
        owner = self.host()
        with patch.object(rom_patch, 'apply', return_value=patched()) as apply:
            answer = owner.op_patch_apply('row', ['a.ips'])
        self.assertEqual(answer, {'path': str(patched().path)})
        self.assertEqual(apply.call_args.args, (ITEM.path, [Path('a.ips')]))
        self.assertEqual(len(owner.lines), 2)
        self.assertFalse(owner.patching)

    def test_while_a_batch_runs_the_copy_is_kept_aside(self):
        owner = self.host()
        owner.line = object()
        with patch.object(rom_patch, 'apply', return_value=patched()):
            self.assertEqual(owner.op_patch_apply('row', ['a.ips']), {'path': None})
        self.assertIn(tr('patch_kept_aside', 'en', title='Game (patched)'), owner.lines)

    def test_a_refused_patch_is_a_sentence_and_the_next_one_may_run(self):
        owner = self.host()
        for failure in (rom_patch.PatchError('patch_unreadable', 'bad'), OSError('no access')):
            owner.lines.clear()
            with patch.object(rom_patch, 'apply', side_effect=failure):
                answer = owner.op_patch_apply('row', ['a.ips'])
            self.assertEqual(owner.lines[-1], answer['error'])
            self.assertTrue(answer['error'])
            self.assertFalse(owner.patching)


class WindowWorkers(unittest.TestCase):
    """A paused batch holds the processes conversions start: what the window starts itself must be marked its own, else it is
    frozen with them (27 November 2026)."""

    def test_the_import_scan_runs_as_the_windows_own_work(self):
        seen = queue.Queue()

        def expand(paths, *rest):
            seen.put(core._window_own())
            return [], []
        owner = bridge(scan_cancel=threading.Event(), scanning=False, converting=True, items={}, rows={}, messages=Mock())
        with patch('retrorecomp.ui_bridge.expand_paths', side_effect=expand):
            owner.op_scan(['a.chd'])
            self.assertTrue(seen.get(timeout=30))

    def test_the_cover_worker_too(self):
        seen = queue.Queue()

        class Applier(CoverApplier):
            messages = queue.Queue()

            def tr(self, key, **values):
                return key

            tr_en = tr

        def apply(game, image, work, **kwargs):
            seen.put(core._window_own())
            return Outcome(game, True)
        with patch('retrorecomp.cover_apply.apply_cover', side_effect=apply):
            Applier().start_cover_apply([(SimpleNamespace(title='x'), b'image')])
            self.assertTrue(seen.get(timeout=30))

    def test_a_run_of_covers_says_how_far_it_is_and_that_it_is_over_whatever_ended_it(self):
        class Applier(CoverApplier):
            def __init__(self):
                self.messages = queue.Queue()

            tr = tr_en = staticmethod(lambda key, **values: key)

        jobs = [(SimpleNamespace(title=name), image) for name, image in (('a', b'image'), ('b', None), ('c', b'image'))]
        for fails, steps in ((None, [(0, 3), (1, 3), (2, 3), (3, 3)]), (OSError('gone'), [(0, 3), (3, 3)])):
            owner, told = Applier(), []
            with patch('retrorecomp.cover_apply.apply_cover', side_effect=fails or (lambda game, *_, **__: Outcome(game, True))), \
                    patch('threading.excepthook'):
                owner.start_cover_apply(jobs)
                while not told or told[-1] != (3, 3):
                    kind, *rest = owner.messages.get(timeout=30)
                    if kind == 'covers_writing':
                        told.append(tuple(rest))
            self.assertEqual(told, steps)

    def test_a_machines_long_task_too_and_not_while_converting(self):
        seen = queue.Queue()
        profile = SimpleNamespace(option_keys=[SimpleNamespace(kind='action', name='pack', label='pack')],
                                  run_option_action=lambda name, say: seen.put(core._window_own()) or 'done')
        owner = bridge(converting=True, tr=lambda key, **values: key, tr_en=lambda key, **values: key)
        with patch('retrorecomp.systems.get_profile', return_value=profile):
            self.assertEqual(owner.op_option_action('scummvm', 'pack'), {'started': False})
            owner.converting = False
            self.assertEqual(owner.op_option_action('scummvm', 'pack'), {'started': True})
            self.assertTrue(seen.get(timeout=30))

if __name__ == '__main__':
    unittest.main()
