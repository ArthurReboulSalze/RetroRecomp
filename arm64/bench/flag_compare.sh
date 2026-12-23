#!/bin/bash
# flag_compare.sh <before> <after> (Linux x86-64, the bench's user): two branches or commits in turn at one path. Every compiler-shaping command and
# variable of the converter must be the same: a change made for ARM64 must not move an x86-64 game.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; D=$B/flag-compare; rm -rf $D; mkdir -p $D/data; export HOME=$D RETRO_RECOMP_DATA_DIR=$D/data
for t in before after; do rm -rf $D/tree; git clone -q --no-hardlinks --no-checkout "${RR_ARM64_REPOSITORY:-$TOP}" $D/tree
  git -C $D/tree fetch -q "${RR_ARM64_REPOSITORY:-$TOP}" "$1"; git -C $D/tree checkout -q --detach FETCH_HEAD; shift
  mkdir -p $D/tree/.deps $D/tree/.build; ln -s $B/x64/.deps/SDL $D/tree/.deps/SDL; (cd $D/tree; $(python_of x64) -B "$BENCH/flag_compare.py" $D/$t.json)
done
cmp $D/before.json $D/after.json && echo "recorded commands: the same bytes"
