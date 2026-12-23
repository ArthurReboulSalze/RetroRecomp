#!/bin/bash
# programs.sh (the bench's user): writes the authored programs of programs.txt into the bench's roms folder, from the x86-64 tree.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; quiet x64; mkdir -p $B/roms; PY=$(python_of x64)
$PY "$BENCH/authored_sms.py" $B/roms/authored.sms && $PY "$BENCH/authored_z80.py" $B/x64 $B/roms && $PY "$BENCH/authored_group2.py" $B/x64 $B/roms
