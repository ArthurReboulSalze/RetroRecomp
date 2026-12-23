#!/bin/bash
# source.sh <branch> (the bench's user): a shallow copy of the branch for the phone, and the converter's window cross-compiled for ARM64.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; . ~/.cargo/env; D=$B/phone/source; branch=${1:?a branch}; mkdir -p $B/phone
rm -rf $D; git clone -q --depth 1 --single-branch --branch "$branch" "file://${RR_ARM64_REPOSITORY:-$TOP}" $D; git -C $D remote remove origin; git -C $D log -1 --oneline
export CARGO_TARGET_DIR=$B/gui-target CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_LINKER=aarch64-linux-gnu-gcc-14
(cd $D/gui; nice -n 15 cargo build --locked --release -j 3 --target aarch64-unknown-linux-gnu 2>&1 | tail -4)
cp $CARGO_TARGET_DIR/aarch64-unknown-linux-gnu/release/RetroRecomp-gui $D/RetroRecomp-gui; [ "$(od -An -tu2 -j18 -N2 $D/RetroRecomp-gui | tr -d ' ')" = 183 ]; git -C $D status --short; echo SOURCE-OK
