"""The liveness record of an X68000 route is read from its trace: distinct pictures, audio blocks, RAM states, counters.

The trace is authored (made-up hashes and registers, no game): three frames, two pictures, one repeated audio block.
"""
import tempfile
import unittest
from pathlib import Path

from retrorecomp.route_verdict import verdict
from retrorecomp.x68000_conversion import last_picture_change, route_liveness
from tools.x68000_reference_check import TRACE_COLUMNS


def row(frame, video, pcm, ram, pc):
    registers = ['00000000'] * 18
    registers[0] = pc
    return '\t'.join([str(frame), video * 16, pcm * 16, ram * 16, '735', '768', '512', *registers])


class RouteLivenessTests(unittest.TestCase):
    def test_distinct_pictures_audio_blocks_ram_states_and_counters_are_counted_from_the_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / 'trace.tsv'
            lines = ['\t'.join(TRACE_COLUMNS),
                     row(0, 'a', '1', '1', '00000010'),
                     row(1, 'b', '1', '2', '00000020'),
                     row(2, 'b', '1', '3', '00000020')]
            trace.write_text('\n'.join(lines) + '\n', encoding='ascii', newline='\n')
            result = route_liveness(Path(folder), 3, {'nonblack_frames': 2, 'nonzero_samples': 99})
        self.assertEqual(result, {'frames': 3, 'distinct_pictures': 2, 'distinct_audio_blocks': 1,
                                  'distinct_ram_states': 3, 'distinct_program_counters': 2,
                                  'last_picture_change_frame': 1, 'nonblack_frames': 2, 'nonzero_samples': 99})

    def test_the_last_change_is_the_last_picture_that_is_not_one_of_the_two_before(self):
        self.assertEqual(last_picture_change(''), 0)
        self.assertEqual(last_picture_change('aaaa'), 0)
        self.assertEqual(last_picture_change('abcde'), 4)
        self.assertEqual(last_picture_change('aabbbb'), 2)
        # A still picture shown one field at a time: two hashes in turn, to the end.
        self.assertEqual(last_picture_change('aab' + 'cdcdcdcdcdcd'), 4)
        # A slower alternation (a blinking cursor) is a change: the limit the function states.
        self.assertEqual(last_picture_change('aabbaabb'), 6)

    def test_a_stuck_route_is_still_and_a_playing_one_is_not(self):
        def report(pictures, route='main'):
            return {'route': route, 'frames': len(pictures), 'nonblack_frames': len(pictures),
                    'last_picture_change_frame': last_picture_change(pictures)}
        stuck, interlaced, playing = [*range(30), *[30] * 970], [*range(30), *[30, 31] * 485], list(range(1000))
        for pictures in (stuck, interlaced):
            self.assertEqual(verdict({'liveness': [report(pictures), report(pictures, 'keyboard')]})['kind'], 'still')
            self.assertIsNone(verdict({'liveness': [report(pictures), report(playing, 'keyboard')]}))


if __name__ == '__main__':
    unittest.main()
