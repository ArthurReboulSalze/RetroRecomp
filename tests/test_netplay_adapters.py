"""retrorecomp/netplay/adapters.py: what each adapter is, which address comes first, and the room's list that uses them. No packet
leaves the PC: the system's own list is read, and no socket is made unless that list is empty."""
import socket
import sys
import unittest
from unittest import mock

from retrorecomp.netplay import adapters, lan_transport
from retrorecomp.netplay.adapters import HOTSPOT, LAN, LOOPBACK, VIRTUAL, VPN, LocalAddress, by_preference

ROUTES = '''Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT
wlan0\t00000000\t0100A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0
eth0\t00000000\t0100A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0
eth0\t0000A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0
tun0\t00000000\t00000000\t0001\t0\t0\t50\t00000000\t0\t0\t0
a line of another shape
'''


class KindTests(unittest.TestCase):
    def test_windows_adapters(self):
        ethernet, wifi, tunnel, prop_virtual = 6, 71, 131, 53
        for if_type, name, description, address, gateway, kind in (
                (ethernet, 'Ethernet 2', 'Realtek PCIe 2.5GbE Family Controller', '192.168.1.58', True, LAN),
                (wifi, 'Wi-Fi', 'Intel(R) Wi-Fi 6 AX200 160MHz', '192.168.137.52', True, LAN),        # joined a hotspot
                (wifi, 'Local Area Connection* 10', 'Microsoft Wi-Fi Direct Virtual Adapter #2', '192.168.137.1', False, HOTSPOT),
                (ethernet, 'Ethernet', 'Intel(R) Ethernet Controller', '192.168.137.1', False, HOTSPOT),     # shared by cable
                (ethernet, 'Ethernet', 'Intel(R) Ethernet Controller', '10.0.0.5', False, LAN),         # a switch without a box
                (ethernet, 'vEthernet (WSL (Hyper-V firewall))', 'Hyper-V Virtual Ethernet Adapter', '172.25.224.1', False, VIRTUAL),
                (ethernet, 'vEthernet (External)', 'Hyper-V Virtual Ethernet Adapter #2', '192.168.1.20', True, LAN),
                (ethernet, 'VirtualBox Host-Only Network', 'VirtualBox Host-Only Ethernet Adapter', '192.168.56.1', False, VIRTUAL),
                (prop_virtual, 'Tailscale', 'Tailscale Tunnel', '100.101.102.103', False, VPN),
                (ethernet, 'ZeroTier One [8056c2e21c000001]', 'ZeroTier Virtual Port', '10.147.17.4', False, VPN),
                (ethernet, 'Ethernet 3', 'TAP-Windows Adapter V9', '10.8.0.6', True, VPN),
                (tunnel, 'Office', 'Some Adapter', '10.9.0.2', False, VPN),
                (24, 'Loopback Pseudo-Interface 1', 'Software Loopback Interface 1', '127.0.0.1', False, LOOPBACK)):
            self.assertEqual(adapters.windows_kind(if_type, name, description, address, gateway), kind, name)

    def test_linux_interfaces(self):
        for name, address, gateway, kind in (
                ('eth0', '192.168.1.20', True, LAN), ('wlan0', '10.42.0.57', True, LAN), ('wlan0', '10.42.0.1', False, HOTSPOT),
                ('wlp2s0', '192.168.1.1', True, LAN), ('enp3s0', '169.254.0.1', False, LAN), ('br0', '192.168.1.21', True, LAN),
                ('docker0', '172.17.0.1', False, VIRTUAL), ('virbr0', '192.168.122.1', False, VIRTUAL), ('lo', '127.0.0.1', False, LOOPBACK),
                ('tailscale0', '100.64.1.2', False, VPN), ('wg0', '10.7.0.2', False, VPN), ('ztabcdefgh', '10.147.17.5', False, VPN)):
            self.assertEqual(adapters.linux_kind(name, address, gateway), kind, name)

    def test_default_routes_are_those_through_a_gateway(self):
        self.assertEqual(adapters.default_routes(ROUTES), {'wlan0': 600, 'eth0': 100})
        self.assertEqual(adapters.default_routes(''), {})


class OrderTests(unittest.TestCase):
    def order(self, *found):
        return [item.address for item in by_preference(found)]

    def test_the_players_network_comes_before_a_vpn_wsl_and_hyper_v(self):
        wsl = LocalAddress('172.25.224.1', 'vEthernet (WSL)', VIRTUAL, metric=5)
        vpn = LocalAddress('100.101.102.103', 'Tailscale', VPN, metric=1)
        spare = LocalAddress('10.0.0.5', 'Ethernet 3', LAN, metric=2)
        hotspot = LocalAddress('192.168.137.1', 'Local Area Connection* 10', HOTSPOT, metric=25)
        box = LocalAddress('192.168.1.58', 'Ethernet', LAN, gateway=True, metric=50)
        self.assertEqual(self.order(wsl, vpn, spare, hotspot, box),
                         ['192.168.1.58', '192.168.137.1', '10.0.0.5', '100.101.102.103', '172.25.224.1'])
        self.assertEqual(self.order(wsl, vpn, hotspot)[0], '192.168.137.1')           # no box: the hotspot

    def test_two_networks_follow_the_systems_metric_and_a_dead_one_is_last(self):
        wifi = LocalAddress('192.168.1.60', 'Wi-Fi', LAN, gateway=True, metric=50)
        cable = LocalAddress('192.168.1.61', 'Ethernet', LAN, gateway=True, metric=20)
        unplugged = LocalAddress('192.168.5.2', 'eth1', LAN, up=False)
        self_assigned = LocalAddress('169.254.10.2', 'eth2', LAN)
        self.assertEqual(self.order(unplugged, self_assigned, wifi, cable, cable),
                         ['192.168.1.61', '192.168.1.60', '169.254.10.2', '192.168.5.2'])


class RoomListTests(unittest.TestCase):
    def test_a_hotspot_without_a_default_route_is_listed_without_any_probe(self):
        # The defect: a Linux host that makes a hotspot without Internet. Its name gives 127.0.1.1 and the probes have no route.
        found = [LocalAddress('127.0.0.1', 'lo', LOOPBACK), LocalAddress('10.42.0.1', 'wlan0', HOTSPOT),
                 LocalAddress('10.255.255.254', 'lo', LOOPBACK)]           # as WSL does
        with mock.patch.object(adapters, 'system_addresses', return_value=found), \
                mock.patch.object(socket, 'socket', side_effect=AssertionError('a socket was made')):
            self.assertEqual(lan_transport.local_networks(), [found[1]])
            self.assertEqual(lan_transport.local_addresses(), ['10.42.0.1'])

    def test_an_address_off_the_local_ranges_is_never_offered(self):
        found = [LocalAddress('203.0.113.5', 'ppp0', VPN), LocalAddress('26.1.2.3', 'Radmin VPN', VPN)]
        with mock.patch.object(adapters, 'system_addresses', return_value=found), \
                mock.patch.object(lan_transport, '_probed_addresses', return_value=['203.0.113.5']):
            self.assertEqual(lan_transport.local_networks(), [])

    def test_the_probes_are_used_when_the_system_gives_nothing(self):
        with mock.patch.object(adapters, 'system_addresses', return_value=[]), \
                mock.patch.object(lan_transport, '_probed_addresses', return_value=['127.0.1.1', '192.168.1.7', '8.8.8.8']):
            self.assertEqual(lan_transport.local_networks(), [LocalAddress('192.168.1.7')])
            self.assertEqual(lan_transport.local_addresses(), ['192.168.1.7'])

    def test_a_system_call_that_fails_gives_an_empty_list(self):
        name = '_windows' if sys.platform == 'win32' else '_linux'
        if sys.platform != 'win32' and not sys.platform.startswith('linux'):
            self.skipTest('no system list here')
        with mock.patch.object(adapters, name, side_effect=OSError('no library')):
            self.assertEqual(adapters.system_addresses(), [])

    @unittest.skipUnless(sys.platform == 'win32' or sys.platform.startswith('linux'), 'no system list here')
    def test_this_pcs_own_list_has_its_loopback_with_its_name(self):
        loopback = [item for item in adapters.system_addresses() if item.address == '127.0.0.1']
        self.assertEqual([item.kind for item in loopback], [LOOPBACK])
        self.assertTrue(loopback[0].adapter)


    def test_android_says_what_the_app_gives_and_never_reads_the_system(self):
        wifi = LocalAddress('192.168.1.27', 'wlan0', LAN, True, 1)
        with mock.patch.object(sys, 'platform', 'android'), mock.patch.object(adapters, '_linux', side_effect=AssertionError('closed to an app')), \
                mock.patch.object(adapters, '_windows', side_effect=AssertionError('closed to an app')):
            self.assertEqual(adapters.system_addresses(), [])                       # the app set nothing
            with mock.patch.object(adapters, 'given', lambda: iter((wifi,))):
                self.assertEqual(adapters.system_addresses(), [wifi])
            with mock.patch.object(adapters, 'given', mock.Mock(side_effect=RuntimeError('the app'))), \
                    mock.patch('retrorecomp.game_logs.record_failure') as said:
                self.assertEqual(adapters.system_addresses(), [])                   # its fault closes no room, and leaves its line
            said.assert_called_once()
        with mock.patch.object(adapters, 'given', mock.Mock(side_effect=AssertionError('Android alone'))):
            adapters.system_addresses()


if __name__ == '__main__':
    unittest.main()
