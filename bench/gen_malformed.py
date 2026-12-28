#!/usr/bin/env python3
"""Seeded malformed corpus: mutations of valid messages from corpus/*.bin plus hand-made hostile cases.
Same file format as the other corpora."""
import os, random, struct
here = os.path.dirname(os.path.abspath(__file__))

def read(name):
    b = open(os.path.join(here, "corpus", name + ".bin"), "rb").read()
    out, off = [], 0
    while off < len(b):
        n = struct.unpack(">I", b[off:off + 4])[0]
        out.append(b[off + 4:off + 4 + n]); off += 4 + n
    return out

r = random.Random("malformed")
base = read("ula")[:40] + read("ccr")[:20] + read("cer")[:20] + read("ulr")[:20]
cases = []
for m in base:
    m = bytearray(m)
    # truncations (header length left alone, and rewritten to match)
    for _ in range(4):
        k = r.randrange(0, len(m))
        cases.append(bytes(m[:k]))
        if k >= 20:
            t = bytearray(m[:k]); t[1:4] = k.to_bytes(3, "big"); cases.append(bytes(t))
    # random byte replacements
    for _ in range(12):
        t = bytearray(m)
        for _ in range(r.randrange(1, 6)):
            t[r.randrange(len(t))] = r.randrange(256)
        cases.append(bytes(t))
    # a lying AVP length somewhere in the body
    for _ in range(6):
        t = bytearray(m)
        p = 20
        offs = []
        while p + 8 <= len(t):
            offs.append(p)
            l = int.from_bytes(t[p + 5:p + 8], "big")
            if l < 8: break
            p += (l + 3) & ~3
        if offs:
            o = r.choice(offs)
            t[o + 5:o + 8] = r.choice([0, 1, 7, 8, 12, 0xFFFFFF, r.randrange(0, 70000)]).to_bytes(3, "big")
            cases.append(bytes(t))

def avp(code, flags, vendor, data):
    hl = 12 if flags & 0x80 else 8
    h = struct.pack(">I", code) + bytes([flags]) + (hl + len(data)).to_bytes(3, "big")
    if flags & 0x80: h += struct.pack(">I", vendor)
    d = h + data
    return d + b"\0" * (-len(d) % 4)

def msg(body):
    return bytes([1]) + (20 + len(body)).to_bytes(3, "big") + bytes([0x80]) + (316).to_bytes(3, "big") + struct.pack(">III", 16777251, 1, 2) + body

# nesting: 1429 (grouped) inside itself N deep, for N in several depths
for depth in (1, 8, 16, 17, 40, 200, 2000):
    cur = avp(1423, 0xC0, 10415, struct.pack(">I", 1))
    for _ in range(depth):
        cur = avp(1429, 0xC0, 10415, cur)
        if len(cur) > 0xFFFFFF: break
    if len(cur) + 20 <= 0xFFFFFF:
        cases.append(msg(cur))
# many tiny AVPs, and many tiny unknown AVPs
cases.append(msg(b"".join(avp(1000 + i % 500, 0x80, 99999, b"") for i in range(30000))))
cases.append(msg(b"".join(avp(263, 0x40, 0, b"a") for _ in range(60000))))
# zero bytes, a header only, header with huge length
cases += [b"", b"\x01", bytes(20), msg(b""), b"\x01\xff\xff\xff" + bytes(16)]
# unknown mandatory AVP
cases.append(msg(avp(4000000, 0x40, 0, b"abcd")))
with open(os.path.join(here, "corpus", "malformed.bin"), "wb") as f:
    for c in cases:
        f.write(struct.pack(">I", len(c)) + c)
print(len(cases), "cases")
