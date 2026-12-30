"""Whether games of the PlayStation's second core, PSXRecomp, may be made for players: the one value that says so, on Arthur's word.

It is alone in this file because nothing is built from it: the file is in no stamp (`stamp_inputs.JUDGE_MODULES`), so the day it changes, no game made before is
taken for an old one. The other half of the switch is `developer_only`, on the core's record in machine_cores.py."""
# The pin (psxr_engine.PSXRECOMP_REV) whose games may be published ('': none). Another pin than this one is read again first (docs/UPSTREAMS.md).
PROVENANCE_CLEARED = 'a7a8041eb18f6962dadd0dc36c76561c0d74777d'
