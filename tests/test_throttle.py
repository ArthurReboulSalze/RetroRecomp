"""The shared progress throttle: the first, a change of key, the last, and the interval (1.15.2 coherence pass, #5)."""
import unittest

from retrorecomp.throttle import Throttle


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class ThrottleTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.throttle = Throttle(0.2, clock=self.clock)

    def test_first_always_goes(self):
        self.assertTrue(self.throttle.due())

    def test_interval(self):
        self.assertTrue(self.throttle.due())
        self.clock.now += 0.19
        self.assertFalse(self.throttle.due())
        self.clock.now += 0.01
        self.assertTrue(self.throttle.due())
        self.clock.now += 0.1
        self.assertFalse(self.throttle.due())      # a refused call records nothing: the period runs from the last one let through

    def test_last_always_goes(self):
        self.assertTrue(self.throttle.due())
        self.assertFalse(self.throttle.due())
        self.assertTrue(self.throttle.due(final=True))

    def test_final_may_be_a_function_asked_last(self):
        asked = []
        self.assertTrue(self.throttle.due('a', final=lambda: asked.append(1) or False))     # the first: not asked
        self.assertFalse(self.throttle.due('a', final=lambda: asked.append(1) or False))
        self.assertTrue(self.throttle.due('a', final=lambda: True))
        self.assertEqual(asked, [1])

    def test_key_change_goes(self):
        self.assertTrue(self.throttle.due('a'))
        self.assertFalse(self.throttle.due('a'))
        self.assertTrue(self.throttle.due('b'))
        self.assertFalse(self.throttle.due('b'))
        self.assertTrue(self.throttle.due('a'))


if __name__ == '__main__':
    unittest.main()
