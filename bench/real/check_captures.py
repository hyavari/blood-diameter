#!/usr/bin/env python3
"""Check the decoder against Diameter messages in real captures, with Wireshark's tshark as the reference.

  check_captures.py <diam-binary> <capture>...

For each capture: tshark extracts the Diameter messages (raw bytes) and its own reading of
each one (command, application id, hop-by-hop, end-to-end, AVP codes in order). The
decoder reads the same bytes, and the two readings are compared. Each message must also
encode back to the same bytes.

The captures are not stored in this repository; see fetch.sh.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

TSHARK = os.environ.get("TSHARK", "tshark")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def raw_messages(cap):
    """[(frame_number, bytes)] for every Diameter message in the capture, in order."""
    data = json.loads(run([TSHARK, "-r", cap, "-Y", "diameter", "-T", "json", "-x", "--no-duplicate-keys"]))
    out = []
    for pkt in data:
        layers = pkt["_source"]["layers"]
        frame = int(layers["frame"]["frame.number"])
        raw = layers.get("diameter_raw")
        if raw is None:
            continue
        # One message: [hex, off, len, ...]. Several: a list of such lists.
        items = [raw] if isinstance(raw[0], str) else raw
        for item in items:
            out.append((frame, bytes.fromhex(item[0])))
    return out


def tshark_view(cap):
    """{frame: [(cmd, app, hbh, e2e, [codes])]}: tshark's reading, one tuple per message in the frame."""
    fields = ["frame.number", "diameter.cmd.code", "diameter.applicationId", "diameter.hopbyhopid",
              "diameter.endtoendid", "diameter.avp.code"]
    cmd = [TSHARK, "-r", cap, "-Y", "diameter", "-T", "fields", "-E", "separator=|", "-E", "occurrence=a",
           "-E", "aggregator=,"]
    for f in fields:
        cmd += ["-e", f]
    view = {}
    for line in run(cmd).splitlines():
        p = line.split("|")
        frame = int(p[0])
        cmds = p[1].split(",")
        apps = p[2].split(",")
        hbh = p[3].split(",")
        e2e = p[4].split(",")
        codes = [c for c in p[5].split(",") if c]
        view[frame] = (cmds, apps, hbh, e2e, codes)
    return view


def main():
    binary, caps = sys.argv[1], sys.argv[2:]
    total = ok = bad = not_messages = 0
    full = partial = 0
    for cap in caps:
        try:
            msgs = raw_messages(cap)
            view = tshark_view(cap)
        except subprocess.CalledProcessError as e:
            print(f"{os.path.basename(cap)}: skipped, tshark failed (exit {e.returncode})")
            continue
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            for _, m in msgs:
                f.write(struct.pack(">I", len(m)) + m)
            corpus = f.name
        lines = run([binary, "dump", corpus]).splitlines()
        os.unlink(corpus)
        name = os.path.basename(cap)
        cap_ok = cap_bad = 0
        per_frame = {}
        for (frame, _), line in zip(msgs, lines):
            per_frame.setdefault(frame, []).append(line)
        frame_msgs = {}
        for frame, m in msgs:
            frame_msgs.setdefault(frame, []).append(m)
        for frame, mine in per_frame.items():
            theirs = view.get(frame)
            for idx, line in enumerate(mine):
                raw = frame_msgs[frame][idx]
                total += 1
                problems = []
                if raw[0] != 1 or int.from_bytes(raw[1:4], "big") != len(raw):
                    # Wireshark also dissects bare AVP lists (inside other protocols) as "Diameter".
                    # They are not messages: the decoder must refuse them.
                    not_messages += 1
                    if line != "ERROR":
                        problems.append("not a message, but the decoder accepted it")
                    else:
                        total -= 1
                        continue
                elif line == "ERROR":
                    problems.append("decoder refused it")
                else:
                    cmd, app, hbh, e2e, codes, rt = line.split(" ")
                    if rt != "RT":
                        problems.append("re-encoding changed the bytes")
                    comparable = bool(theirs) and len(mine) == len(theirs[0])
                    if comparable and len(mine) == 1:
                        full += 1
                    else:
                        partial += 1
                    if comparable:
                        tc, ta, th, te, tcodes = theirs
                        if tc[idx] != cmd:
                            problems.append(f"command {cmd} vs tshark {tc[idx]}")
                        if ta[idx] != app:
                            problems.append(f"application {app} vs tshark {ta[idx]}")
                        if int(th[idx], 16) != int(hbh) or int(te[idx], 16) != int(e2e):
                            problems.append("hop-by-hop / end-to-end differ")
                        if len(mine) == 1:
                            mine_codes = [c for c in codes.split(",") if c]
                            if mine_codes != tcodes:
                                problems.append(f"AVP codes differ: {len(mine_codes)} vs tshark {len(tcodes)}")
                if problems:
                    bad += 1
                    cap_bad += 1
                    print(f"  {name} frame {frame}: " + "; ".join(problems))
                else:
                    ok += 1
                    cap_ok += 1
        print(f"{name}: {len(msgs)} messages, {cap_ok} agree with tshark, {cap_bad} differ")
    print(f"total: {total} messages, {ok} agree, {bad} differ; {not_messages} bare AVP lists skipped (not messages, refused by the decoder)")
    print(f"compared on every field including the AVP codes: {full}; compared on command, application and ids only "
          f"(several messages in one frame, or no tshark row): {partial}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
