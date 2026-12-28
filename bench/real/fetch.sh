#!/bin/sh
# Download the public Diameter captures used by check_captures.py into ./captures.
# Sources: the Wireshark repository (test/captures) and the nDPI repository (tests), at pinned commits.
set -eu
dir="$(dirname "$0")/captures"
mkdir -p "$dir"
for f in diameter_coverage.pcapng diameter_dup_ids.pcap diameter_null_data.pcap diameter_x509_nesting.pcap; do
  curl -sfL "https://raw.githubusercontent.com/wireshark/wireshark/f1c4ff80b4b514322584c91d8d388b743a7049de/test/captures/$f.gz" | gunzip > "$dir/$f"
done
curl -sfL "https://raw.githubusercontent.com/ntop/nDPI/def6d48348626872a11baad62ccac0dde6b4507e/tests/cfgs/default/pcap/diameter.pcap" -o "$dir/ndpi-diameter.pcap"
ls -l "$dir"
