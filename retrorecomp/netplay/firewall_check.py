"""Does Windows' firewall let a host's room receive? Read-only: the converter never adds, changes or removes a rule.

A host's room listens on one port (TCP for the room, UDP for the frames) in its worker process. When Windows' firewall
blocks new inbound connections and no rule allows that program on that port, every guest gets « no answer » and the host
sees nothing at all. Players (and their own firewall tools, which often hide Windows' « allow access? » prompt) then turn
the whole firewall off. This module reads the firewall's state once per room, so the host is told plainly instead.

    verdict = check(program, address, port, internet)     # state: 'open', 'blocked', 'doubt' or 'unknown'

* Windows (`unknown` elsewhere but for one Linux case below, or when the firewall cannot be read). It runs one PowerShell
  process that reads the firewall policy through its COM object (HNetCfg.FwPolicy2: read access, no administrator needed) and the network profile
  of the interface holding `address`; `evaluate` decides from that record, so a test can give its own.
* `open`: the firewall is off for that profile, it allows new inbound connections by default, or an enabled Allow rule names
  this program (or no program) for this port, TCP and UDP. An Internet room also needs that rule to accept any remote address
  (a rule limited to the local subnet lets LAN guests in, not Internet ones).
* `blocked`: anything else, including « block all incoming connections » and a Block rule for this program. `detail` says
  which part (tcp, udp, remote) in words for a log, `cause` the same in a word the window says in its own language, with the
  kind of network (a rule for private networks only does not open a room on a public one).
* `doubt`: the adapter was found but Windows gives it no network profile (a hotspot this PC makes may be so) and the kinds it
  may count as do not agree; or, on Linux, this PC makes the hotspot and firewalld runs (`firewalld_hotspot`).
* Rules without a program and without a port (Windows' own, tied to services or packages) are not taken as letting the room
  in: they say nothing about this program.
* A program is matched as Windows matches it, by the file it really is: a converter started through a symbolic link (Arthur's
  `K:/Projects/SMS_Recomp` is one to `C:/Projects/SMS_Recomp`) is the program its rule names under the other path. Before
  7 December 2026 the two paths were compared as text: the room said « blocked » while Windows let the guests in.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple

from . import adapters

OPEN, BLOCKED, DOUBT, UNKNOWN = 'open', 'blocked', 'doubt', 'unknown'
# Why a room is closed, the one to say first first; then the two doubts.
CAUSES = ('block_all', 'block_rule', 'profile', 'remote', 'no_rule', 'no_profile', 'firewalld')
TIMEOUT = 12.0                      # seconds for the PowerShell read (about 1 s on the owner's PC with 400 inbound rules)
TCP, UDP, ANY = 6, 17, 256
DOMAIN, PRIVATE, PUBLIC = 1, 2, 4
PROFILE_NAMES = {DOMAIN: 'domain', PRIVATE: 'private', PUBLIC: 'public'}
CATEGORY_BITS = {0: PUBLIC, 1: PRIVATE, 2: DOMAIN}     # Get-NetConnectionProfile's NetworkCategory

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$p = New-Object -ComObject HNetCfg.FwPolicy2
$current = [int]$p.CurrentProfileTypes
$category = $null
$adapter = $false
try {
  $ip = Get-NetIPAddress -IPAddress '__ADDRESS__' -ErrorAction Stop | Select-Object -First 1
  $adapter = $true
  $category = [int](Get-NetConnectionProfile -InterfaceIndex $ip.InterfaceIndex -ErrorAction Stop | Select-Object -First 1).NetworkCategory
} catch { }
$profiles = @()
foreach ($bit in 1, 2, 4) {
  $profiles += [pscustomobject]@{ bit = $bit; enabled = [bool]$p.FirewallEnabled($bit); blockall = [bool]$p.BlockAllInboundTraffic($bit);
                                  inbound = [int]$p.DefaultInboundAction($bit) }
}
$rules = @()
foreach ($r in $p.Rules) {
  if ($r.Direction -ne 1 -or -not $r.Enabled) { continue }
  if ($r.Protocol -ne 6 -and $r.Protocol -ne 17 -and $r.Protocol -ne 256) { continue }
  $rules += [pscustomobject]@{ app = $r.ApplicationName; action = [int]$r.Action; protocol = [int]$r.Protocol; ports = $r.LocalPorts;
                               remote = $r.RemoteAddresses; profiles = [int]$r.Profiles }
}
[pscustomobject]@{ current = $current; category = $category; adapter = $adapter; profiles = $profiles; rules = $rules } | ConvertTo-Json -Depth 4 -Compress
"""


def _windows(path: str) -> str:
    """A Windows path, whatever platform reads it: no case, one separator."""
    return path.replace('/', '\\').rstrip('\\').casefold()


def _real(path: str) -> str:
    """The file a path really names (symbolic links and junctions followed, as Windows' firewall does), or the path itself."""
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def _programs(program: str) -> frozenset:
    """This program under each name a rule may give it: the path it was started by, and the file it really is."""
    return frozenset((_windows(program), _windows(_real(program))))


def _same_program(rule_app: str | None, program) -> bool:
    """Whether a rule's program is this one (`program`: a path, or `_programs` of one)."""
    if not rule_app:
        return False
    names = program if isinstance(program, frozenset) else _programs(program)
    expanded = os.path.expandvars(rule_app)
    if _windows(expanded) in names:
        return True
    # another path to the same file: only for a rule whose file name is this program's (the other rules cost no disk read)
    if _windows(expanded).rpartition('\\')[2] not in {name.rpartition('\\')[2] for name in names}:
        return False
    return _windows(_real(expanded)) in names


def _port_in(ports, port: int) -> bool:
    """`LocalPorts` of a rule: '*', '24611', '24000-25000', comma lists; None or '' means any port."""
    if ports in (None, '', '*'):
        return True
    for part in str(ports).split(','):
        part = part.strip()
        if part == '*':
            return True
        if '-' in part:
            low, _, high = part.partition('-')
            if low.strip().isdigit() and high.strip().isdigit() and int(low) <= port <= int(high):
                return True
        elif part.isdigit() and int(part) == port:
            return True
    return False


def _any_remote(remote) -> bool:
    return remote in (None, '', '*')


class Verdict(NamedTuple):
    """`detail`: in words for a log. `cause`: the same in a word for the window (`CAUSES`, '' when there is nothing to say).
    `network`: public, private or domain, as Windows counts the room's network ('' when not read)."""
    state: str
    detail: str = ''
    cause: str = ''
    network: str = ''


def _lets_in(rules: list, program: str, port: int, internet: bool, profile: int, protocol: int) -> str:
    """What the rules of one profile do with this protocol for the room: 'allowed', 'block_rule', 'remote' (only from the local
    network, for an Internet room) or 'no_rule'. A Block rule wins, as in Windows."""
    allowed = remote_only_local = False
    for rule in rules:
        if not int(rule.get('profiles') or 0) & profile:
            continue
        if int(rule.get('protocol') or 0) not in (protocol, ANY):
            continue
        if not _port_in(rule.get('ports'), port):
            continue
        app = rule.get('app')
        if app:
            if not _same_program(app, program):
                continue
        elif rule.get('ports') in (None, '', '*'):
            continue                             # no program and no port: Windows' own rules, nothing about this room
        if int(rule.get('action', 1)) == 0:
            return 'block_rule'
        if internet and not _any_remote(rule.get('remote')):
            remote_only_local = True
        else:
            allowed = True
    return 'allowed' if allowed else 'remote' if remote_only_local else 'no_rule'


def _judge(state: dict, rules: list, program: str, port: int, internet: bool, profile: int) -> list[tuple[str, str]]:
    """Why the room is closed on one profile: (cause, words) pairs, none when it is open."""
    if not state.get('enabled'):
        return []
    if state.get('blockall'):
        return [('block_all', 'every incoming connection is blocked')]
    if int(state.get('inbound', 0)) == 1:
        return []
    reasons = []
    for protocol, word in ((TCP, 'tcp'), (UDP, 'udp')):
        found = _lets_in(rules, program, port, internet, profile, protocol)
        if found == 'block_rule':
            reasons.append((found, f'a rule blocks {word}'))
        elif found == 'remote':
            reasons.append((found, f'{word} from the Internet is limited to the local network'))
        elif found == 'no_rule':
            others = [PROFILE_NAMES[bit] for bit in (DOMAIN, PRIVATE, PUBLIC) if bit != profile
                      and _lets_in(rules, program, port, internet, bit, protocol) == 'allowed']
            words = f'no rule lets this program receive {word} on port {port}'
            # a rule exists, for other kinds of network: the installer's is for private ones, a hotspot often counts as public
            reasons.append(('profile', f'{words} on a {PROFILE_NAMES[profile]} network (one does on {" and ".join(others)})')
                           if others else ('no_rule', words))
    return reasons


def evaluate(record: dict, program: str, port: int, internet: bool) -> Verdict:
    """The verdict of one read of the firewall (`SCRIPT`'s record) for a room of `program` on `port`."""
    try:
        program = _programs(program)             # the started path and the real file, read once for every rule
        bit = CATEGORY_BITS.get(record.get('category'))
        current = int(record.get('current') or 0)
        active = [value for value in (DOMAIN, PRIVATE, PUBLIC) if current & value] or [PRIVATE]
        unnamed = bit is None and bool(record.get('adapter'))
        if bit is not None:
            bits = [bit]
        elif unnamed:                            # the adapter exists, Windows gives it no network: it may count as public
            bits = list(dict.fromkeys([PUBLIC] + active))
        else:                                    # the adapter was not found: every active profile must let the room in
            bits = active
        profiles = {int(item['bit']): item for item in record.get('profiles') or []}
        rules = record.get('rules') or []
        if isinstance(rules, dict):              # ConvertTo-Json writes a list of one as the object itself
            rules = [rules]
        judged = {}
        for profile in bits:
            state = profiles.get(profile)
            if state is None:
                return Verdict(UNKNOWN, 'the firewall profile could not be read')
            judged[profile] = _judge(state, rules, program, port, internet, profile)
        network = PROFILE_NAMES[bit] if bit is not None else ''
        reasons = list(dict.fromkeys(reason for found in judged.values() for reason in found))
        if not reasons:
            return Verdict(OPEN, network=network)
        detail = '; '.join(dict.fromkeys(words for _cause, words in reasons))
        if unnamed and not all(judged.values()):
            return Verdict(DOUBT, 'Windows gives this adapter no network profile; ' + detail, 'no_profile')
        causes = {cause for cause, _words in reasons}
        cause = next(cause for cause in CAUSES if cause in causes)
        if cause == 'profile' and not network:   # « profile » names the network's kind: not known here
            cause = 'no_rule'
        return Verdict(BLOCKED, detail, cause, network)
    except (TypeError, ValueError, KeyError, AttributeError):
        return Verdict(UNKNOWN, 'the firewall record is not what it should be')


def firewalld_hotspot(address: str, networks=adapters.system_addresses, root: str = '/') -> Verdict | None:
    """Linux: this PC makes the hotspot (a room on its address) and firewalld runs. NetworkManager puts its hotspots in the zone
    `nm-shared`, which refuses everything to the PC but ICMP, DHCP, DNS and SSH (its zone file). Reading the zone's live rules
    would need firewalld's own service, so this is a doubt, never a verdict. None: nothing to say."""
    if not any(found.address == address and found.kind == adapters.HOTSPOT for found in networks()):
        return None
    if not (Path(root) / 'sys/fs/cgroup/system.slice/firewalld.service').is_dir():       # systemd: the service is running
        return None
    return Verdict(DOUBT, 'this PC makes the hotspot and firewalld runs: its zone nm-shared refuses the room\'s port',
                   'firewalld')


def read(address: str, timeout: float = TIMEOUT) -> dict | None:
    """The firewall's record on Windows (one hidden PowerShell process), or None."""
    if sys.platform != 'win32':
        return None
    try:
        address = str(ipaddress.ip_address(address.strip()))
    except (ValueError, AttributeError):
        address = '0.0.0.0'
    script = SCRIPT.replace('__ADDRESS__', address)
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    try:
        done = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                               '-EncodedCommand', encoded], capture_output=True, timeout=timeout,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    try:
        record = json.loads(done.stdout.decode('utf-8', errors='replace').strip() or 'null')
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def check(program: str, address: str, port: int, internet: bool, reader=read) -> Verdict:
    """Whether a room of `program` bound on `address`:`port` can be reached through this PC's firewall."""
    if sys.platform.startswith('linux') and reader is read:
        return firewalld_hotspot(address) or Verdict(UNKNOWN, 'the firewall is not read on Linux')
    record = reader(address)
    if record is None:
        return Verdict(UNKNOWN, 'the firewall could not be read')
    return evaluate(record, program, int(port), bool(internet))
