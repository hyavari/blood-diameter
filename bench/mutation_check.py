#!/usr/bin/env python3
"""Break the library on purpose, one check at a time, and see whether the tests notice.

Each mutation is applied to a scratch copy of the repository (never to the working tree) and
`blood test` is run there. A mutation that no test catches is reported as SURVIVED.

  python3 bench/mutation_check.py [output.md]
"""
import os
import shutil
import subprocess
import sys
import tempfile

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
blood = shutil.which("blood") or os.path.expanduser("~/.blood/bin/blood")

# name: (file, text to replace, replacement)
MUTATIONS = {
    "AVP shorter than its header is accepted": ("codec.blood", "alen < hlen || pos + alen > limit", "pos + alen > limit"),
    "AVP may run past its parent": ("codec.blood", "alen < hlen || pos + alen > limit", "alen < hlen"),
    "no limit on group nesting": ("codec.blood", "            if depth >= MAX_DEPTH {\n                fail .TooDeep\n            }\n", ""),
    "Unsigned32 size not checked": ("codec.blood", "if (kind == KIND_U32 || kind == KIND_I32) && data_len != 4 {", "if false {"),
    "Application-Id and Time sizes not checked": ("codec.blood", "if (kind == KIND_TIME || kind == KIND_APPID) && vendor == 0 && data_len != 4 {", "if false {"),
    "group length not required to be a multiple of 4": ("codec.blood", "if kind == KIND_GROUPED && (alen & 3) != 0 {", "if false {"),
    "message longer than the buffer accepted": ("codec.blood", "    if total > buf.len() {\n        fail .Truncated\n    }\n", ""),
    "message longer than the buffer reported as BadLength": ("codec.blood", "    if total > buf.len() {\n        fail .Truncated\n    }", "    if total > buf.len() {\n        fail .BadLength\n    }"),
    "version not checked": ("codec.blood", "if buf[0] != 1 {", "if false {"),
    "empty dictionary slot matched before the empty marker": (
        "api.blood",
        "        let k = DICT_KEYS[i]\n        if k == 0 {\n            return .None\n        }\n        if k == key {\n            return .Some(NAME_TEXT",
        "        let k = DICT_KEYS[i]\n        if k == key {\n            return .Some(NAME_TEXT",
    ),
    "Builder.finish ignores a length overflow": ("api.blood", "    if total > MAX_LEN || b.bad_command {\n        fail .TooLong\n    }\n", ""),
    "Builder.finish ignores a command code above 24 bits": ("api.blood", "total > MAX_LEN || b.bad_command", "total > MAX_LEN"),
    "Builder pads to 8 bytes instead of 4": ("api.blood", "    while ((b.out.len()) & 3) != 0 {", "    while ((b.out.len()) & 7) != 0 {"),
    "encode leaves a partial message when it fails": ("codec.blood", "        out.resize(start, 0)\n", ""),
    "Time and Application-Id sizes also checked for vendor AVPs": ("codec.blood", "&& vendor == 0 && data_len != 4", "&& data_len != 4"),
    "encode drops the vendor id": ("codec.blood", "    out.push_u32_be(a.code)\n    out.push_byte(a.flags)\n    out.push_u24_be(0)\n    if (a.flags & FLAG_VENDOR) != 0 {\n        out.push_u32_be(a.vendor)\n    }", "    out.push_u32_be(a.code)\n    out.push_byte(a.flags)\n    out.push_u24_be(0)"),
}


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else None
    lines = ["# Mutation check", "",
             "Each row breaks one check in a scratch copy and runs `blood test` there.", "",
             "| Mutation | Result | Tests failed |", "|---|---|---|"]
    survived = 0
    for name, (fname, old, new) in MUTATIONS.items():
        path = os.path.join(root, "diameter", fname)
        text = open(path).read()
        if old not in text:
            lines.append(f"| {name} | NOT APPLIED (text not found) | |")
            survived += 1
            continue
        d = tempfile.mkdtemp(prefix="mut-")
        try:
            shutil.copytree(root, d + "/r", ignore=shutil.ignore_patterns(".blood", ".git", "bench", "diameter-bench"))
            with open(os.path.join(d, "r", "workspace.blood"), "w") as f:
                f.write('Workspace { members: ["diameter"] }\n')
            with open(os.path.join(d, "r", "diameter", fname), "w") as f:
                f.write(text.replace(old, new, 1))
            try:
                r = subprocess.run([blood, "test"], cwd=d + "/r", capture_output=True, text=True, timeout=300)
                combined = r.stdout + r.stderr
                summary = [l for l in combined.splitlines() if l.startswith("ok ") or " failed=" in l][-1:]
                failed = summary[0].split("failed=")[1].split()[0] if summary and "failed=" in summary[0] else "?"
                if r.returncode == 0:
                    verdict = "SURVIVED"
                elif failed.isdigit() and int(failed) > 0:
                    verdict = "caught"
                else:
                    verdict = "ERROR (the tests did not run; not counted as caught)"
            except subprocess.TimeoutExpired:
                failed, verdict = "?", "caught (the tests stalled)"
            if verdict != "caught" and not verdict.startswith("caught"):
                survived += 1
            lines.append(f"| {name} | {verdict} | {failed} |")
            print(lines[-1], flush=True)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    lines += ["", f"{len(MUTATIONS) - survived} of {len(MUTATIONS)} mutations caught."]
    text = "\n".join(lines) + "\n"
    if out_path:
        open(out_path, "w").write(text)
    print(text)
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
