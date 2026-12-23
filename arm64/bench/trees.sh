#!/bin/bash
# trees.sh <branch> [folder...] (the bench's user): puts source trees of the bench at a branch, exactly; local changes there are dropped.
# Default: x64 and arm, the two trees that convert. suite-x64 and suite-arm are the clones of suite.sh, which need no engine.
# RR_ARM64_REPOSITORY: the git repository they are taken from (default: this one). RR_ARM64_SOURCES: a .deps folder checked out on Linux;
# ENGINES names what is copied from it when it is missing.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e
branch=${1:?a branch}; shift; mkdir -p $B
for t in "${@:-x64 arm}"; do for t in $t; do
  [ -d $B/$t/.git ] || git clone -q --no-hardlinks --no-checkout "${RR_ARM64_REPOSITORY:-$TOP}" $B/$t
  git -C $B/$t fetch -q "${RR_ARM64_REPOSITORY:-$TOP}" "$branch"; git -C $B/$t checkout -q -f --detach FETCH_HEAD
  echo "$t $(git -C $B/$t log -1 --format='%h %s') dirty=$(git -C $B/$t status --short | wc -l)"
  case $t in x64|arm) ;; *) continue;; esac
  for e in ${ENGINES:-SDL smsggrecomp}; do D=$B/$t/.deps/$e; mkdir -p $B/$t/.deps
    [ -d $D ] || { cp -a "${RR_ARM64_SOURCES:?a .deps folder with the pinned engines}/$e" $D; rm -rf $D/build*; }
    echo "  $e $(git -C $D rev-parse HEAD) dirty=$(git -C $D status --porcelain | wc -l)"
  done
done; done
