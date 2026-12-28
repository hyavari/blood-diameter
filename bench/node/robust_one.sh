#!/bin/sh
# Decode message $2 of corpus $1 in a fresh Node process with a 128 MB heap and a 20 s limit.
# Prints: index, exit code, "ok" or "refused" (when it finished), and "oom" when the process ran
# out of memory. Used by run.sh, one process per message, because a crash ends the process.
dir="$(dirname "$0")"
err="$(mktemp)"
out=$(timeout 20 node --max-old-space-size=128 "$dir/one.js" "$1" "$2" 2>"$err")
rc=$?
oom=""
if grep -q "heap out of memory" "$err"; then oom="oom"; fi
rm -f "$err"
echo "$2 $rc ${out%% *} $oom"
