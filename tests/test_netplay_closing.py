"""A match that ended stays ended while it closes (full suite 45, 7 Dec 2026, under heavy load): a guest's game slow to exit
made `SessionGame.finish` raise after the kill, the driver's loop took it for a fault, set « error » and sent BYE_LEFT to the
host after the end, and the host's match ended « seat_left ». Now `finish` never raises, and a fault while closing changes
neither the outcome nor what the other seats were told."""
import subprocess
import unittest
from unittest import mock

from retrorecomp.netplay import LockstepDriver, Settings
from retrorecomp.netplay.session_game import SessionGame


class SlowProcess:
    """A game that does not go: every wait times out, even after the kill."""

    def __init__(self):
        self.killed = False

    def wait(self, timeout=None):
        raise subprocess.TimeoutExpired('game.exe', timeout)

    def kill(self):
        self.killed = True

    def poll(self):
        return None


class FinishTests(unittest.TestCase):
    def test_a_game_that_does_not_go_after_the_kill_gives_none_and_never_raises(self):
        game = SessionGame.__new__(SessionGame)
        game.process, game._write, game._read = SlowProcess(), None, None
        game._lock = mock.MagicMock()
        self.assertIsNone(game.finish(timeout=0.01))
        self.assertTrue(game.process.killed)


class Link:
    def __init__(self):
        self.sent, self.closed = [], False

    def open(self, sink):
        pass

    def send(self, seat, data):
        self.sent.append((seat, data))

    def close(self):
        self.closed = True


class Game:
    def __init__(self, raising):
        self.raising = raising

    def attach(self, callback):
        pass

    def finish(self, timeout=None):
        if self.raising:
            raise subprocess.TimeoutExpired('game.exe', timeout)
        return 0


class ClosingTests(unittest.TestCase):
    def driver(self, raising=True):
        link = Link()
        driver = LockstepDriver(Game(raising), link, Settings(seat=1, seats=2))
        return driver, link

    def test_finalize_closes_the_link_whatever_the_game_did(self):
        driver, link = self.driver()
        driver.outcome = 'ended'
        driver._finalize()
        self.assertEqual((driver.outcome, driver.exit_code, driver._phase, link.closed), ('ended', None, 'done', True))
        self.assertIn('did not close', driver.detail)

    def test_a_fault_while_closing_keeps_the_outcome_and_sends_no_bye(self):
        driver, link = self.driver(raising=False)
        driver.outcome, driver._phase = 'ended', 'closing'
        with mock.patch.object(driver, '_step', side_effect=RuntimeError('late fault')):
            with self.assertRaises(RuntimeError):
                driver._loop()
        self.assertEqual(driver.outcome, 'ended')
        self.assertEqual(link.sent, [], 'the other seats were told already: no BYE after the end')
        self.assertTrue(link.closed)
        self.assertIn('while closing', driver.detail)

    def test_a_fault_before_the_end_still_ends_the_match_for_everyone(self):
        driver, link = self.driver(raising=False)
        driver._phase = 'play'
        with mock.patch.object(driver, '_step', side_effect=RuntimeError('fault')):
            with self.assertRaises(RuntimeError):
                driver._loop()
        self.assertEqual(driver.outcome, 'error')
        self.assertEqual(len(link.sent), 1)
        self.assertTrue(link.closed)


if __name__ == '__main__':
    unittest.main()
