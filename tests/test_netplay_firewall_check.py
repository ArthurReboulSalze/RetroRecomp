"""retrorecomp/netplay/firewall_check.py: the verdict on a record of Windows' firewall (no PowerShell here), and the host's
controller saying a blocked room once (a stand-in check, no worker)."""
from pathlib import Path
import tempfile
import unittest
import unittest.mock

from retrorecomp.netplay import adapters, firewall_check as fw
from retrorecomp.netplay.lobby_client import LobbyController, LobbyModel

PROGRAM = r'C:\RetroRecompTest\Python314\python.exe'
OPEN = fw.Verdict(fw.OPEN, network='private')


def record(rules=(), category=1, enabled=True, blockall=False, inbound=0):
    return {'current': 2, 'category': category,
            'profiles': [{'bit': bit, 'enabled': enabled, 'blockall': blockall, 'inbound': inbound} for bit in (1, 2, 4)],
            'rules': list(rules)}


def rule(protocol, app=PROGRAM, ports='*', remote='*', profiles=2, action=1):
    return {'app': app, 'action': action, 'protocol': protocol, 'ports': ports, 'remote': remote, 'profiles': profiles}


class VerdictTests(unittest.TestCase):
    def test_no_rule_for_this_program_is_blocked_for_both_protocols(self):
        state, detail, *_ = fw.evaluate(record([rule(6, app=r'C:\Other\python.exe'), rule(256, app=None, ports=None)]),
                                    PROGRAM, 24611, False)
        self.assertEqual(state, fw.BLOCKED)
        self.assertIn('tcp', detail)
        self.assertIn('udp', detail)

    def test_windows_prompt_rules_open_the_room(self):
        # The rules Windows' own « allow access? » prompt makes: the program, any port, any remote, one per protocol.
        rules = [rule(6, app=PROGRAM.lower()), rule(17, app=PROGRAM.lower())]
        self.assertEqual(fw.evaluate(record(rules), PROGRAM, 24611, True), OPEN)

    def test_port_rule_without_program_counts_and_ranges_are_read(self):
        rules = [rule(256, app=None, ports='24000-25000')]
        self.assertEqual(fw.evaluate(record(rules), PROGRAM, 24611, False), OPEN)
        self.assertEqual(fw.evaluate(record(rules), PROGRAM, 30000, False)[0], fw.BLOCKED)

    def test_a_local_subnet_rule_lets_lan_guests_in_but_not_internet_ones(self):
        rules = [rule(6, ports='24611', remote='LocalSubnet'), rule(17, ports='24611', remote='LocalSubnet')]
        self.assertEqual(fw.evaluate(record(rules), PROGRAM, 24611, False), OPEN)
        state, detail, *_ = fw.evaluate(record(rules), PROGRAM, 24611, True)
        self.assertEqual(state, fw.BLOCKED)
        self.assertIn('local network', detail)

    def test_a_rule_of_another_profile_does_not_count(self):
        rules = [rule(6, profiles=4), rule(17, profiles=4)]           # public only; the room's network is private
        self.assertEqual(fw.evaluate(record(rules), PROGRAM, 24611, False)[0], fw.BLOCKED)

    def test_firewall_off_or_allowing_by_default_is_open_block_all_is_blocked(self):
        self.assertEqual(fw.evaluate(record(enabled=False), PROGRAM, 24611, True), OPEN)
        self.assertEqual(fw.evaluate(record(inbound=1), PROGRAM, 24611, True), OPEN)
        rules = [rule(6), rule(17)]
        state, detail, *_ = fw.evaluate(record(rules, blockall=True), PROGRAM, 24611, False)
        self.assertEqual(state, fw.BLOCKED)
        self.assertIn('every incoming', detail)

    def test_a_block_rule_wins(self):
        rules = [rule(6), rule(17), rule(256, action=0)]
        self.assertEqual(fw.evaluate(record(rules), PROGRAM, 24611, False)[0], fw.BLOCKED)

    def test_one_rule_as_an_object_and_a_broken_record(self):
        one = record()
        one['rules'] = rule(256)                 # ConvertTo-Json writes a list of one as the object itself
        self.assertEqual(fw.evaluate(one, PROGRAM, 24611, False), OPEN)
        self.assertEqual(fw.evaluate({'category': 1, 'profiles': 'x'}, PROGRAM, 24611, False)[0], fw.UNKNOWN)
        self.assertEqual(fw.check(PROGRAM, '192.168.1.20', 24611, False, reader=lambda address: None)[0], fw.UNKNOWN)

    def test_unknown_profile_needs_every_active_profile(self):
        rules = [rule(256, profiles=2)]
        data = record(rules, category=None)
        data['current'] = 6                      # private and public both active, the interface not found
        self.assertEqual(fw.evaluate(data, PROGRAM, 24611, False)[0], fw.BLOCKED)
        data['current'] = 2
        self.assertEqual(fw.evaluate(data, PROGRAM, 24611, False), fw.Verdict(fw.OPEN))

    def test_the_installers_private_rule_does_not_open_a_public_hotspot_and_says_so(self):
        rules = [rule(6, ports='24611'), rule(17, ports='24611')]
        verdict = fw.evaluate(record(rules, category=0), PROGRAM, 24611, False)
        self.assertEqual((verdict.state, verdict.cause, verdict.network), (fw.BLOCKED, 'profile', 'public'))
        self.assertIn('public network (one does on private)', verdict.detail)
        self.assertEqual(fw.evaluate(record(rules), PROGRAM, 24611, False), OPEN)      # the same PC's private network

    def test_each_cause_is_one_the_window_can_say(self):
        for data, internet, cause in (
                (record(), False, 'no_rule'), (record(blockall=True), False, 'block_all'),
                (record([rule(256), rule(6, action=0)]), False, 'block_rule'),
                (record([rule(256, remote='LocalSubnet')]), True, 'remote'),
                (record([rule(256, profiles=4)]), False, 'profile')):
            verdict = fw.evaluate(data, PROGRAM, 24611, internet)
            self.assertEqual((verdict.state, verdict.cause), (fw.BLOCKED, cause))
            self.assertIn(verdict.cause, fw.CAUSES)

    def test_an_adapter_without_a_network_profile_may_count_as_public(self):
        # Seen on Windows 11 on 3 December 2026: WSL's adapter has no network profile, and « public » is then active beside the
        # private network. A hotspot this PC makes may be so too.
        def unnamed(rules):
            return dict(record(rules, category=None), adapter=True, current=6)
        doubt = fw.evaluate(unnamed([rule(256)]), PROGRAM, 24611, False)
        self.assertEqual((doubt.state, doubt.cause, doubt.network), (fw.DOUBT, 'no_profile', ''))
        self.assertEqual(fw.evaluate(dict(unnamed([rule(256)]), current=2), PROGRAM, 24611, False).state, fw.DOUBT)
        self.assertEqual(fw.evaluate(unnamed([rule(256, profiles=6)]), PROGRAM, 24611, False), fw.Verdict(fw.OPEN))
        closed = fw.evaluate(unnamed([]), PROGRAM, 24611, False)
        self.assertEqual((closed.state, closed.cause), (fw.BLOCKED, 'no_rule'))

    def test_a_linux_hotspot_behind_firewalld_is_a_doubt_only_on_that_address(self):
        networks = lambda: [adapters.LocalAddress('10.42.0.1', 'wlan0', adapters.HOTSPOT),
                            adapters.LocalAddress('192.168.1.7', 'eth0', adapters.LAN, gateway=True)]
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(fw.firewalld_hotspot('10.42.0.1', networks, folder))            # no firewalld
            (Path(folder) / 'sys/fs/cgroup/system.slice/firewalld.service').mkdir(parents=True)
            verdict = fw.firewalld_hotspot('10.42.0.1', networks, folder)
            self.assertEqual((verdict.state, verdict.cause), (fw.DOUBT, 'firewalld'))
            self.assertIsNone(fw.firewalld_hotspot('192.168.1.7', networks, folder))

    def test_the_read_changes_nothing_in_windows(self):
        for word in ('.Add(', '.Remove(', 'New-Net', 'Set-Net', 'Remove-Net', 'Enable-Net', 'Disable-Net', 'netsh'):
            self.assertNotIn(word, fw.SCRIPT)


class SymbolicLinkTests(unittest.TestCase):
    """7 December 2026: the converter started from a folder that is a symbolic link to another drive's,
    and its rule names the real path. Windows matched the file and let the guest in; the room said « blocked »."""

    LINKED = r'E:\Games\Retro-Recomp\Retro-Recomp.exe'
    REAL = r'D:\Games\Retro-Recomp\Retro-Recomp.exe'

    def real(self, path):
        self.read.append(path)
        return path.replace('E:\\Games', 'D:\\Games')

    def setUp(self):
        self.read = []
        patcher = unittest.mock.patch.object(fw, '_real', self.real)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_rule_for_the_real_file_lets_in_the_program_started_through_a_link(self):
        installer = [rule(256, app=self.REAL, ports=None, profiles=0x7fffffff)]
        self.assertEqual(fw.evaluate(record(installer), self.LINKED, 24611, True), OPEN)
        self.assertEqual(fw.evaluate(record([rule(256, app=self.LINKED, ports=None)]), self.REAL, 24611, True), OPEN)

    def test_other_files_are_never_followed_and_other_programs_stay_out(self):
        others = [rule(256, app=rf'C:\Program Files\App{n}\app.exe', ports=None) for n in range(50)]
        state = fw.evaluate(record(others), self.LINKED, 24611, False)[0]
        self.assertEqual(state, fw.BLOCKED)
        self.assertEqual(self.read, [self.LINKED], 'only this program is resolved: a rule for another file name costs no read')
        self.assertFalse(fw._same_program(r'C:\Other\Retro-Recomp.exe', self.LINKED))


class ControllerTests(unittest.TestCase):
    def controller(self, verdict, tests=False):
        controller = LobbyController(library=None, model=LobbyModel())
        asked = []

        def check(program, address, port, internet):
            asked.append((program, address, port, internet))
            return verdict
        controller.firewall = check
        controller.model.secret = bytes(16)
        controller.model.tests = tests
        return controller, asked

    def test_a_blocked_host_room_says_it_once(self):
        controller, asked = self.controller(fw.Verdict(fw.BLOCKED, 'no rule lets this program receive tcp on port 24611',
                                                       'profile', 'public'))
        controller._firewall('192.168.1.20', 24611)
        self.assertEqual(asked[0][1:], ('192.168.1.20', 24611, False))
        self.assertEqual(controller.model.firewall, fw.BLOCKED)
        self.assertEqual((controller.model.firewall_cause, controller.model.firewall_network), ('profile', 'public'))
        self.assertEqual([notice['code'] for notice in controller.model.notices], ['firewall_blocked'])

    def test_an_open_room_says_nothing_and_a_failing_check_is_unknown(self):
        controller, _asked = self.controller(OPEN)
        controller._firewall('192.168.1.20', 24611)
        self.assertEqual((controller.model.firewall, list(controller.model.notices)), (fw.OPEN, []))

        def broken(*args):
            raise OSError('no powershell')
        controller.firewall = broken
        controller._firewall('192.168.1.20', 24611)
        self.assertEqual(controller.model.firewall, fw.UNKNOWN)

    def test_a_guest_who_gets_in_contradicts_the_warning(self):
        """Never a blocking warning that a successful join contradicts (the lead, 7 December 2026)."""
        model = LobbyModel()
        model.set_firewall(fw.BLOCKED, 'no rule lets this program receive tcp on port 24611', 'no_rule', 'private')
        model.apply({'event': 'joined', 'guest': 1, 'name': 'ThinkPad', 'address': '92.184.109.199', 'version': [1, 15, 0]})
        self.assertEqual(model.firewall, fw.OPEN)
        self.assertEqual([notice['code'] for notice in model.notices], ['firewall_blocked', 'firewall_ok'])
        model.apply({'event': 'joined', 'guest': 2, 'name': 'B', 'address': '92.184.109.200', 'version': [1, 15, 0]})
        self.assertEqual(len(model.notices), 2, 'said once')

    def test_a_guest_from_this_network_does_not_lift_a_local_only_rule(self):
        model = LobbyModel()
        model.set_firewall(fw.BLOCKED, 'tcp from the Internet is limited to the local network', 'remote', 'private')
        model.apply({'event': 'joined', 'guest': 1, 'name': 'A', 'address': '192.168.1.18', 'version': [1, 15, 0]})
        self.assertEqual(model.firewall, fw.BLOCKED)
        model.apply({'event': 'joined', 'guest': 2, 'name': 'B', 'address': '92.184.109.199', 'version': [1, 15, 0]})
        self.assertEqual(model.firewall, fw.OPEN)
        other = LobbyModel()
        other.set_firewall(fw.BLOCKED, 'no rule', 'no_rule', 'private')
        other.apply({'event': 'joined', 'guest': 1, 'name': 'A', 'address': '192.168.1.18', 'version': [1, 15, 0]})
        self.assertEqual(other.firewall, fw.OPEN, 'any guest disproves « no rule »')

    def test_a_blocked_room_is_read_again_until_the_rule_is_there(self):
        """Arthur, 7 Dec 2026: he set his firewall up during the test; the warning was true, then stale. While the room is
        open and the reading says blocked, it is read again (every FIREWALL_RECHECK s, or soon after the window comes back to
        the front); the first open reading clears it and says so once."""
        from retrorecomp.netplay import lobby_client
        verdicts = [fw.Verdict(fw.BLOCKED, 'no rule', 'no_rule', 'private')] * 2 + [OPEN]
        controller, asked = self.controller(None)
        controller.firewall = lambda *args: (asked.append(args), verdicts[min(len(asked), len(verdicts)) - 1])[1]
        clock = {'now': 100.0}
        controller._clock = lambda: clock['now']
        controller._firewall_where = ('192.168.1.20', 24611)
        controller._firewall('192.168.1.20', 24611)
        self.assertEqual(controller.model.firewall, fw.BLOCKED)
        started = []
        with unittest.mock.patch.object(lobby_client.threading, 'Thread',
                                        lambda target, args, **kw: unittest.mock.Mock(start=lambda: started.append(target(*args)))):
            self.assertFalse(controller.recheck_firewall(), 'not before FIREWALL_RECHECK')
            clock['now'] += lobby_client.FIREWALL_SOON
            self.assertTrue(controller.recheck_firewall(soon=True), 'the window came back to the front')
            self.assertEqual(controller.model.firewall, fw.BLOCKED)
            clock['now'] += lobby_client.FIREWALL_RECHECK
            self.assertTrue(controller.recheck_firewall())
            self.assertEqual(controller.model.firewall, fw.OPEN)
            clock['now'] += lobby_client.FIREWALL_RECHECK
            self.assertFalse(controller.recheck_firewall(), 'open: not read again')
        self.assertEqual(len(asked), 3)
        self.assertEqual([notice['code'] for notice in controller.model.notices], ['firewall_blocked', 'firewall_ok'],
                         'said once each: the blocked reading read again says nothing')

    def test_room_open_starts_the_check_for_a_host_only_outside_tests(self):
        controller, asked = self.controller((fw.OPEN, ''), tests=True)
        controller.on_event({'event': 'room_open', 'role': 'host', 'address': '127.0.0.1', 'port': 24611})
        self.assertEqual(asked, [])              # a test room never reads the firewall


if __name__ == '__main__':
    unittest.main()
