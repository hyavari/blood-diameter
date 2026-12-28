#!/usr/bin/env python3
"""Generate a seeded Diameter message corpus as raw bytes (RFC 6733, 3GPP S6a and Gx).

Each output file holds messages as [u32 big-endian length][message bytes]. The
generator packs bytes itself and uses neither library under test.
"""
import os
import random
import struct
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")
V3GPP = 10415

APP_COMMON, APP_GX, APP_S6A = 0, 16777238, 16777251


def pad4(b):
    return b + b"\0" * (-len(b) % 4)


def avp(code, data, vendor=0, mandatory=True):
    flags = (0x80 if vendor else 0) | (0x40 if mandatory else 0)
    hdr_len = 12 if vendor else 8
    head = struct.pack(">I", code) + bytes([flags]) + (hdr_len + len(data)).to_bytes(3, "big")
    if vendor:
        head += struct.pack(">I", vendor)
    return pad4(head + data)


def u32(code, v, vendor=0, mandatory=True):
    return avp(code, struct.pack(">I", v), vendor, mandatory)


def s(code, text, vendor=0, mandatory=True):
    return avp(code, text.encode("ascii"), vendor, mandatory)


def addr(code, ip, vendor=0, mandatory=True):
    return avp(code, b"\x00\x01" + bytes(ip), vendor, mandatory)


def grouped(code, children, vendor=0, mandatory=True):
    return avp(code, b"".join(children), vendor, mandatory)


def message(cmd, app, request, avps, hbh, e2e):
    body = b"".join(avps)
    flags = (0x80 if request else 0) | 0x40
    return (
        bytes([1])
        + (20 + len(body)).to_bytes(3, "big")
        + bytes([flags])
        + cmd.to_bytes(3, "big")
        + struct.pack(">III", app, hbh, e2e)
        + body
    )


def session_id(r, host):
    return f"{host};{r.randrange(10**9, 10**10)};{r.randrange(1, 10**6)}"


def imsi(r):
    return "302220" + "".join(str(r.randrange(10)) for _ in range(9))


def hosts(r):
    n = r.randrange(1, 99)
    return f"mme{n:02d}.epc.mnc220.mcc302.3gppnetwork.org", "epc.mnc220.mcc302.3gppnetwork.org"


def ids(r):
    return r.randrange(2**32), r.randrange(2**32)


def cer(r):
    host, realm = hosts(r)
    hbh, e2e = ids(r)
    a = [
        s(264, host), s(296, realm),
        addr(257, [10, r.randrange(256), r.randrange(256), r.randrange(1, 255)]),
        u32(266, V3GPP), s(269, "sig-node-" + str(r.randrange(100)), mandatory=False),
        u32(278, r.randrange(2**32)),
        u32(265, V3GPP), u32(265, 0),
        u32(258, APP_S6A), u32(258, APP_GX), u32(258, 4),
        u32(267, r.randrange(10000), mandatory=False),
    ]
    return message(257, APP_COMMON, True, a, hbh, e2e)


def dwr(r):
    host, realm = hosts(r)
    hbh, e2e = ids(r)
    return message(280, APP_COMMON, True, [s(264, host), s(296, realm)], hbh, e2e)


def ulr(r):
    host, realm = hosts(r)
    hbh, e2e = ids(r)
    a = [
        s(263, session_id(r, host)), u32(277, 1), s(264, host), s(296, realm),
        s(283, "epc.mnc001.mcc001.3gppnetwork.org"), s(1, imsi(r)),
        u32(1032, 1004, V3GPP, mandatory=False), u32(1405, 34, V3GPP),
        avp(1407, bytes([0x03, 0x02, 0x22]), V3GPP),
    ]
    return message(316, APP_S6A, True, a, hbh, e2e)


APNS = ["internet", "ims", "mms", "sos", "enterprise.apn", "iot.m2m", "volte", "carrier.data"]


def apn_config(r, ctx):
    qos = grouped(1431, [
        u32(1028, r.choice([5, 6, 7, 8, 9]), V3GPP),
        grouped(1034, [
            u32(1046, r.randrange(1, 16), V3GPP),
            u32(1047, r.randrange(2), V3GPP),
            u32(1048, r.randrange(2), V3GPP),
        ], V3GPP),
    ], V3GPP)
    return grouped(1430, [
        u32(1423, ctx, V3GPP), u32(1456, r.randrange(3), V3GPP),
        s(493, r.choice(APNS) + f".{ctx}"), qos,
        grouped(1435, [u32(516, r.randrange(10**6, 10**9), V3GPP), u32(515, r.randrange(10**6, 10**9), V3GPP)], V3GPP),
    ], V3GPP)


def ula(r, apns=3):
    host, realm = hosts(r)
    hbh, e2e = ids(r)
    profile = grouped(1429, [u32(1423, 1, V3GPP), u32(1428, 0, V3GPP)]
                      + [apn_config(r, i + 1) for i in range(apns)], V3GPP)
    sub = grouped(1400, [
        u32(1424, 0, V3GPP),
        avp(701, bytes.fromhex("1" + "".join(str(r.randrange(10)) for _ in range(10)) + "f")[:6], V3GPP),
        u32(1417, 2, V3GPP),
        grouped(1435, [u32(516, 50_000_000, V3GPP), u32(515, 100_000_000, V3GPP)], V3GPP),
        profile,
    ], V3GPP)
    a = [
        s(263, session_id(r, host)), u32(268, 2001), u32(277, 1), s(264, host), s(296, realm),
        u32(1406, 1, V3GPP), sub,
    ]
    return message(316, APP_S6A, False, a, hbh, e2e)


def ccr(r):
    host, realm = hosts(r)
    hbh, e2e = ids(r)
    a = [
        s(263, session_id(r, host)), u32(258, APP_GX), s(264, host), s(296, realm),
        s(283, "pcrf.epc.example.org"), u32(416, r.choice([1, 2, 3])), u32(415, r.randrange(100)),
        grouped(443, [u32(450, 1), s(444, imsi(r))]),
        grouped(443, [u32(450, 0), s(444, "1" + "".join(str(r.randrange(10)) for _ in range(10)))]),
        addr(8, [100, 64, r.randrange(256), r.randrange(1, 255)]),
        s(30, r.choice(APNS)),
    ]
    return message(272, APP_GX, True, a, hbh, e2e)


def unknown_big(r, target=64 * 1024 - 64):
    """A request whose body is a long run of AVPs absent from every dictionary
    (vendor 99999, M bit clear): a receiver must keep the bytes and move on."""
    host, realm = hosts(r)
    hbh, e2e = ids(r)
    a = [s(263, session_id(r, host)), s(264, host), s(296, realm)]
    size = sum(len(x) for x in a)
    code = 1
    while size < target:
        n = r.randrange(4, 28)
        x = avp(code, bytes(r.randrange(256) for _ in range(n)), 99999, mandatory=False)
        a.append(x)
        size += len(x)
        code += 1
    return message(316, APP_S6A, True, a, hbh, e2e)


SETS = {
    "cer": (cer, 2000),
    "dwr": (dwr, 2000),
    "ulr": (ulr, 2000),
    "ula": (ula, 2000),
    "ula_big": (lambda r: ula(r, 30), 200),
    "ccr": (ccr, 2000),
    "unknown64k": (unknown_big, 20),
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, (fn, count) in SETS.items():
        r = random.Random(f"diameter-corpus-{name}")
        total = 0
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            for _ in range(count):
                m = fn(r)
                assert int.from_bytes(m[1:4], "big") == len(m)
                f.write(struct.pack(">I", len(m)) + m)
                total += len(m)
        print(f"{name}: {count} messages, avg {total // count} bytes", file=sys.stderr)


if __name__ == "__main__":
    main()
