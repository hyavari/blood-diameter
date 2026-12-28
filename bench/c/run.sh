#!/bin/sh
# Build the C library (diameter-c), check a C program against the Node fingerprints, and time it.
#   sh bench/c/run.sh              full run: 5 runs of 2 s per message set (about 3 minutes)
#   QUICK=1 sh bench/c/run.sh      3 runs of 1 s
# Needs blood 0.0.25, node, clang and the corpus (`python3 bench/gen_corpus.py`). Output: bench/results/c-library.jsonl (or $OUT)
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$(dirname "$here")")"
SECS=2; RUNS=5
if [ "${QUICK:-}" = "1" ]; then SECS=1; RUNS=3; fi
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

(cd "$root" && blood build diameter_c --emit cdylib --emit-header "$work/diameter.h" -o "$work/libdiameter.dylib")
case "$(uname)" in Linux) lib="libdiameter.so" ;; *) lib="libdiameter.dylib" ;; esac
[ -f "$work/$lib" ] || mv "$work/libdiameter.dylib" "$work/$lib"
clang -O2 -Wall -o "$work/ctest" "$here/ctest.c" -I"$work" -L"$work" -ldiameter -Wl,-rpath,"$work"

echo "== the C program reads every message as Node does"
for f in cer dwr ulr ula ula_big ccr unknown64k; do
  node "$root/bench/node/verify.js" "$root/bench/corpus/$f.bin" > "$work/$f.node"
  "$work/ctest" verify "$root/bench/corpus/$f.bin" > "$work/$f.c"
  cmp -s "$work/$f.node" "$work/$f.c" || { echo "C and Node differ on $f" >&2; exit 1; }
  "$work/ctest" roundtrip "$root/bench/corpus/$f.bin" | python3 -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['identical'] == d['messages'] else 1)" || { echo "diam_encode does not give back every $f message" >&2; exit 1; }
  echo "   $f ok (decode matches, encode gives back identical bytes)"
done

echo "== hostile input"
"$work/ctest" fuzz "$root/bench/corpus/ula.bin" 200000
"$work/ctest" fuzz "$root/bench/corpus/ccr.bin" 200000
"$work/ctest" robust "$root/bench/corpus/malformed.bin"

echo "== timing"
out="${OUT:-$root/bench/results}/c-library.jsonl"
mkdir -p "$(dirname "$out")"
# Write to a temporary file and move it into place only when every run finished, so a failed run keeps the old results.
tmp="$work/c-library.jsonl"
: > "$tmp"
for f in cer dwr ulr ula ula_big ccr unknown64k; do
  "$work/ctest" bench "$root/bench/corpus/$f.bin" "$SECS" "$RUNS" | tee -a "$tmp"
done
mv "$tmp" "$out"
