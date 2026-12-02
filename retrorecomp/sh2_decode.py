"""The SH-2 instruction set as data, written from the SH-1/SH-2 Programming Manual: the planner, the generator and the reports read it.

It is independent of the pinned core's own table (`sh2_core`); tools/sh2_chain_selftest.py compares the two over the 65,536 words.
One row per form: value, mask, name, format. The names are the core's operation names so that both can be compared. Kinds: 'plain', 'mem' (touches
the data bus), 'branch' (changes PC), 'ctl' (interrupts are refused after it), 'sys' (SLEEP, TRAPA)."""
from __future__ import annotations

from dataclasses import dataclass

FORMS = '''
0009 FFFF NOP none plain
0008 FFFF CLRT none plain
0018 FFFF SETT none plain
0028 FFFF CLRMAC none plain
0019 FFFF DIV0U none plain
001B FFFF SLEEP none sys
000B FFFF RTS none branch
002B FFFF RTE none branch
0002 F0FF STC_SR m ctl
0012 F0FF STC_GBR m ctl
0022 F0FF STC_VBR m ctl
0003 F0FF BSRF m branch
0023 F0FF BRAF m branch
0029 F0FF MOVT m plain
000A F0FF STS_MACH m ctl
001A F0FF STS_MACL m ctl
002A F0FF STS_PR m ctl
0004 F00F MOV_B_STORE_INDEX nm mem
0005 F00F MOV_W_STORE_INDEX nm mem
0006 F00F MOV_L_STORE_INDEX nm mem
0007 F00F MUL_L nm plain
000C F00F MOV_B_LOAD_INDEX nm mem
000D F00F MOV_W_LOAD_INDEX nm mem
000E F00F MOV_L_LOAD_INDEX nm mem
000F F00F MAC_L nm mem
1000 F000 MOV_L_STORE_DISP nmd4 mem
2000 F00F MOV_B_STORE nm mem
2001 F00F MOV_W_STORE nm mem
2002 F00F MOV_L_STORE nm mem
2004 F00F MOV_B_PREDEC nm mem
2005 F00F MOV_W_PREDEC nm mem
2006 F00F MOV_L_PREDEC nm mem
2007 F00F DIV0S nm plain
2008 F00F TST_REG nm plain
2009 F00F AND_REG nm plain
200A F00F XOR_REG nm plain
200B F00F OR_REG nm plain
200C F00F CMP_STR nm plain
200D F00F XTRCT nm plain
200E F00F MULU_W nm plain
200F F00F MULS_W nm plain
3000 F00F CMP_EQ_REG nm plain
3002 F00F CMP_HS nm plain
3003 F00F CMP_GE nm plain
3004 F00F DIV1 nm plain
3005 F00F DMULU_L nm plain
3006 F00F CMP_HI nm plain
3007 F00F CMP_GT nm plain
3008 F00F SUB_REG nm plain
300A F00F SUBC nm plain
300B F00F SUBV nm plain
300C F00F ADD_REG nm plain
300D F00F DMULS_L nm plain
300E F00F ADDC nm plain
300F F00F ADDV nm plain
4000 F0FF SHLL m plain
4020 F0FF SHLL m plain
4001 F0FF SHLR m plain
4021 F0FF SHAR m plain
4004 F0FF ROTL m plain
4024 F0FF ROTCL m plain
4005 F0FF ROTR m plain
4025 F0FF ROTCR m plain
4008 F0FF SHLL2 m plain
4018 F0FF SHLL8 m plain
4028 F0FF SHLL16 m plain
4009 F0FF SHLR2 m plain
4019 F0FF SHLR8 m plain
4029 F0FF SHLR16 m plain
4010 F0FF DT m plain
4011 F0FF CMP_PZ m plain
4015 F0FF CMP_PL m plain
401B F0FF TAS_B m mem
400B F0FF JSR m branch
402B F0FF JMP m branch
400E F0FF LDC_SR m ctl
401E F0FF LDC_GBR m ctl
402E F0FF LDC_VBR m ctl
4007 F0FF LDC_L_SR m ctlmem
4017 F0FF LDC_L_GBR m ctlmem
4027 F0FF LDC_L_VBR m ctlmem
4003 F0FF STC_L_SR m ctlmem
4013 F0FF STC_L_GBR m ctlmem
4023 F0FF STC_L_VBR m ctlmem
400A F0FF LDS_MACH m ctl
401A F0FF LDS_MACL m ctl
402A F0FF LDS_PR m ctl
4006 F0FF LDS_L_MACH m ctlmem
4016 F0FF LDS_L_MACL m ctlmem
4026 F0FF LDS_L_PR m ctlmem
4002 F0FF STS_L_MACH m ctlmem
4012 F0FF STS_L_MACL m ctlmem
4022 F0FF STS_L_PR m ctlmem
400F F00F MAC_W nm mem
5000 F000 MOV_L_LOAD_DISP nmd4 mem
6000 F00F MOV_B_LOAD nm mem
6001 F00F MOV_W_LOAD nm mem
6002 F00F MOV_L_LOAD nm mem
6003 F00F MOV_REG nm plain
6004 F00F MOV_B_POSTINC nm mem
6005 F00F MOV_W_POSTINC nm mem
6006 F00F MOV_L_POSTINC nm mem
6007 F00F NOT nm plain
6008 F00F SWAP_B nm plain
6009 F00F SWAP_W nm plain
600A F00F NEGC nm plain
600B F00F NEG nm plain
600C F00F EXTU_B nm plain
600D F00F EXTU_W nm plain
600E F00F EXTS_B nm plain
600F F00F EXTS_W nm plain
7000 F000 ADD_IMM ni plain
8000 FF00 MOV_B_STORE_R0_DISP r0d1 mem
8100 FF00 MOV_W_STORE_R0_DISP r0d2 mem
8400 FF00 MOV_B_LOAD_R0_DISP r0d1m mem
8500 FF00 MOV_W_LOAD_R0_DISP r0d2m mem
8800 FF00 CMP_EQ_IMM i plain
8900 FF00 BT d8 branch
8B00 FF00 BF d8 branch
8D00 FF00 BT_S d8 branch
8F00 FF00 BF_S d8 branch
9000 F000 MOV_W_PC npc2 mem
A000 F000 BRA d12 branch
B000 F000 BSR d12 branch
C000 FF00 MOV_B_STORE_GBR u1 mem
C100 FF00 MOV_W_STORE_GBR u2 mem
C200 FF00 MOV_L_STORE_GBR u4 mem
C300 FF00 TRAPA u sys
C400 FF00 MOV_B_LOAD_GBR u1 mem
C500 FF00 MOV_W_LOAD_GBR u2 mem
C600 FF00 MOV_L_LOAD_GBR u4 mem
C700 FF00 MOVA u4 plain
C800 FF00 TST_IMM u plain
C900 FF00 AND_IMM u plain
CA00 FF00 XOR_IMM u plain
CB00 FF00 OR_IMM u plain
CC00 FF00 TST_B_IMM u mem
CD00 FF00 AND_B_IMM u mem
CE00 FF00 XOR_B_IMM u mem
CF00 FF00 OR_B_IMM u mem
D000 F000 MOV_L_PC npc4 mem
E000 F000 MOV_IMM ni plain
'''
DELAYED = frozenset('RTS RTE BSRF BRAF JSR JMP BT_S BF_S BRA BSR'.split())
ROWS = [(int(v, 16), int(m, 16), n, f, k) for v, m, n, f, k in (line.split() for line in FORMS.strip().splitlines())]
assert len(ROWS) == 142


@dataclass(frozen=True)
class Op:
    name: str
    kind: str
    rn: int = 0
    rm: int = 0
    imm: int = 0
    disp: int = 0
    delayed: bool = False


def _signed(value, bits):
    return value - (1 << bits) if value >> (bits - 1) else value


def _decode(word):
    for value, mask, name, form, kind in ROWS:
        if word & mask == value:
            break
    else:
        return None
    n, m, low = word >> 8 & 15, word >> 4 & 15, word & 255
    f = dict(none={}, m=dict(rm=n), nm=dict(rn=n, rm=m), nmd4=dict(rn=n, rm=m, disp=4 * (word & 15)), ni=dict(rn=n, imm=_signed(low, 8)),
             r0d1=dict(rn=m, disp=word & 15), r0d2=dict(rn=m, disp=2 * (word & 15)), r0d1m=dict(rn=m, disp=word & 15), r0d2m=dict(rn=m, disp=2 * (word & 15)),
             i=dict(imm=_signed(low, 8)), d8=dict(disp=2 * _signed(low, 8)), d12=dict(disp=2 * _signed(word & 0xFFF, 12)),
             npc2=dict(rn=n, disp=2 * low), npc4=dict(rn=n, disp=4 * low), u=dict(imm=low), u1=dict(disp=low), u2=dict(disp=2 * low), u4=dict(disp=4 * low))[form]
    return Op(name, kind, delayed=name in DELAYED, **f)


TABLE = [_decode(word) for word in range(65536)]
decode = TABLE.__getitem__
