#!/bin/bash
# window_tests.sh build (the bench's user) | run (inside the ARM64 root): the window's tests, compiled for ARM64 by the computer's rustc and the cross
# linker, then run under QEMU. No window opens. Tree: suite-arm.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; cd $B/suite-arm/gui; target=aarch64-unknown-linux-gnu
if [ "$1" = build ]; then . ~/.cargo/env
  rustup target list --installed | grep -q $target || rustup target add $target 2>&1 | tail -3
  export CARGO_TARGET_DIR=$B/gui-target CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_LINKER=aarch64-linux-gnu-gcc-14; rustc -V
  nice -n 15 cargo test --locked --no-run -j 3 --target $target 2>&1 | tail -8; exit ${PIPESTATUS[0]}
fi
quiet suite-arm; t=$(ls -t $B/gui-target/$target/debug/deps/RetroRecomp_gui-* | grep -v '\.d$' | head -1); set +e
CARGO_MANIFEST_DIR=$PWD nice -n 15 "$t" --test-threads=3 > $B/gui-tests.txt 2>&1; code=$?; echo "window tests exit $code"
grep -E "FAILED|failed|panicked|test result" $B/gui-tests.txt | head -20; exit $code
