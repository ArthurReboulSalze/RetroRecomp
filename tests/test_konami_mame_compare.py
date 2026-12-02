"""The comparison of the Konami boards with MAME (tools/konami_mame_compare.py): the parts that need neither MAME nor a ROM."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import wave

from retrorecomp import konami_catalogue
from tools import konami_mame_compare as compare


class RouteTests(unittest.TestCase):
    def test_the_route_is_the_same_every_time_and_ends_with_released_coins(self):
        game = konami_catalogue.by_set()['tmnt']
        rows = compare.play_events(game, 2400)
        self.assertEqual(rows, compare.play_events(game, 2400))
        self.assertEqual([row[0] for row in rows], sorted(row[0] for row in rows))
        self.assertLessEqual({port for _, port, _ in rows}, set(compare.PORT_ADDRESSES['tmnt'].values()))
        self.assertTrue({'COINS', 'P1', 'P2', 'P3', 'P4'} <= {port for _, port, _ in rows})
        self.assertEqual([value for _, port, value in rows if port == 'COINS'][-1], game['inputs']['COINS']['default'])

    def test_every_compared_board_has_its_width_and_its_ports(self):
        self.assertEqual(set(compare.WIDTHS), set(compare.PORT_ADDRESSES))


@unittest.skipUnless(importlib.util.find_spec('numpy'), 'the sound comparison needs numpy, a maintainer tool dependency')
class SoundTests(unittest.TestCase):
    def test_a_sound_at_half_the_level_reads_minus_six_decibels(self):
        import numpy
        rate = compare.AUDIO_RATE
        tone = (8000 * numpy.sin(2 * numpy.pi * 440 * numpy.arange(3 * rate) / rate)).astype('<i2')
        with tempfile.TemporaryDirectory() as name:
            with wave.open(str(Path(name) / 'mame.wav'), 'wb') as file:
                file.setnchannels(1); file.setsampwidth(2); file.setframerate(rate)
                file.writeframes(tone.tobytes())
            (Path(name) / 'ours.pcm').write_bytes(numpy.repeat((tone // 2).astype('<i2'), 2).tobytes())
            result = compare.compare_sound(Path(name) / 'mame.wav', Path(name) / 'ours.pcm')
        self.assertTrue(result['compared'])
        self.assertAlmostEqual(result['level_median_db'], -6.02, delta=0.05)
        self.assertGreater(result['spectrum_cosine'], 0.999)


if __name__ == '__main__':
    unittest.main()
