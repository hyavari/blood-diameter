#!/bin/sh
# Reproduce every number in the README.
#
#   sh bench/run.sh             full run: 5 runs of 2 s per message set (about 20 minutes)
#   QUICK=1 sh bench/run.sh     3 runs of 1 s, shorter robustness run (about 5 minutes)
#   SKIP_ROBUST=1 sh bench/run.sh   leave out the malformed-input comparison
#
# Needs: blood 0.0.25, node 20+, go (tested with 1.26), python3, timeout and xargs (GNU coreutils on macOS), and network access once to fetch the Node and
# Go libraries. It writes the results to bench/results (or to $OUT if set), regenerates
# bench/corpus, and builds into a temporary directory.
set -eu

here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
cd "$here"
OUT="${OUT:-$here/results}"

SECS=2
RUNS=5
if [ "${QUICK:-}" = "1" ]; then SECS=1; RUNS=3; fi
SETS="cer dwr ulr ula ula_big ccr unknown64k"

need() { command -v "$1" >/dev/null 2>&1 || { echo "missing: $1" >&2; exit 1; }; }
need blood; need node; need go; need python3; need npm; need timeout; need xargs

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
diam="$work/diam"
gobench="$work/gobench"

echo "== versions"
blood --version
node --version
go version
python3 --version

echo "== build"
(cd "$root" && blood build diameter_bench.main -o "$diam")
(cd go && GOFLAGS=-mod=mod go build -o "$gobench" .)
if [ ! -d node/node_modules ]; then
  (cd node && npm ci --registry=https://registry.npmjs.org --userconfig /dev/null --no-audit --no-fund)
fi

echo "== corpus"
python3 gen_corpus.py
python3 gen_malformed.py

echo "== check that all three decoders read every message the same way"
mkdir -p "$OUT"; : > "$OUT"/roundtrip-blood.jsonl
for f in $SETS; do
  node node/verify.js "corpus/$f.bin" > "$work/$f.node"
  "$gobench" verify "corpus/$f.bin" > "$work/$f.go"
  "$diam" verify "corpus/$f.bin" > "$work/$f.blood"
  cmp -s "$work/$f.node" "$work/$f.blood" || { echo "Blood and Node differ on $f" >&2; exit 1; }
  cmp -s "$work/$f.node" "$work/$f.go" || { echo "Go and Node differ on $f" >&2; exit 1; }
  "$diam" roundtrip "corpus/$f.bin" >> "$OUT"/roundtrip-blood.jsonl
done

mkdir -p "$OUT"
: > "$OUT"/node.jsonl; : > "$OUT"/go.jsonl; : > "$OUT"/blood.jsonl; : > "$OUT"/blood-copy.jsonl
: > "$OUT"/node-encode.jsonl; : > "$OUT"/go-encode.jsonl; : > "$OUT"/blood-encode.jsonl

echo "== decode"
for f in $SETS; do
  echo "   $f"
  node node/bench.js "corpus/$f.bin" "$SECS" "$RUNS" >> "$OUT"/node.jsonl
  "$gobench" bench "corpus/$f.bin" "$SECS" "$RUNS" >> "$OUT"/go.jsonl
  "$diam" bench "corpus/$f.bin" "$SECS" "$RUNS" >> "$OUT"/blood.jsonl
  "$diam" bench-full "corpus/$f.bin" "$SECS" "$RUNS" >> "$OUT"/blood-copy.jsonl
done

echo "== encode"
for f in $SETS; do
  echo "   $f"
  node node/encode.js "corpus/$f.bin" "$SECS" "$RUNS" >> "$OUT"/node-encode.jsonl
  "$gobench" encode "corpus/$f.bin" "$SECS" "$RUNS" >> "$OUT"/go-encode.jsonl
  "$diam" bench-encode "corpus/$f.bin" "$SECS" "$RUNS" >> "$OUT"/blood-encode.jsonl
done

if [ "${SKIP_ROBUST:-}" != "1" ]; then
  echo "== malformed input"
  "$diam" robust corpus/malformed.bin > "$OUT"/robust-blood.json
  "$gobench" robust corpus/malformed.bin > "$OUT"/robust-go.json
  # Node: one process per message, because a crash ends the process.
  total=$("$diam" robust corpus/malformed.bin | python3 -c "import json,sys; print(json.load(sys.stdin)['messages'])")
  if [ "${QUICK:-}" = "1" ]; then limit=600; else limit=$total; fi
  seq 0 $((limit - 1)) | xargs -P 6 -I{} sh node/robust_one.sh corpus/malformed.bin {} > "$OUT"/robust-node.txt
  echo "   node: $limit of $total messages"
fi

echo "== report"
OUT="$OUT" python3 report.py > "$OUT"/RESULTS.md
cat "$OUT"/RESULTS.md
