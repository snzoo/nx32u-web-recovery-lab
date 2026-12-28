"""Strict standard FIP parser/packer. No BL2, flash commands or crypto changes."""
import hashlib
import json
import pathlib
import struct
import sys

OFFICIAL_SHA = "af32223ea6393024eef1c74383f26ce0d9e68dc185ec7af7ad33facc801d805d"
BL31 = bytes.fromhex("47d4086d4cfe98469b952950cbbd5a00")
BL33 = bytes.fromhex("d6d0eea7fcead54b97829934f234b6e4")


def parse(data):
    if len(data) < 136 or struct.unpack_from("<I", data)[0] != 0xAA640001:
        raise ValueError("Not a standard FIP")
    entries = []
    p = 16
    while p + 40 <= len(data):
        uid, off, size, flags = struct.unpack_from("<16sQQQ", data, p)
        p += 40
        if uid == bytes(16):
            break
        if not size or off + size > len(data) or uid in [x[0] for x in entries]:
            raise ValueError("Invalid FIP entry")
        entries.append((uid, off, size, flags))
        if len(entries) > 8:
            raise ValueError("Too many FIP entries")
    else:
        raise ValueError("No FIP terminator")
    spans = sorted((off, off+size) for _, off, size, _ in entries)
    if any(start < p for start, _ in spans) or any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise ValueError("Overlapping FIP payloads/TOC")
    if {x[0] for x in entries} != {BL31, BL33}:
        raise ValueError("Expected exactly BL31 and BL33; refuse other formats")
    return entries


def pack(official, uboot):
    if hashlib.sha256(official).hexdigest() != OFFICIAL_SHA or len(official) != 804596:
        raise ValueError("Official FIP SHA256/size mismatch")
    entries = parse(official)
    if not uboot or len(uboot) > 0x1E0000:
        raise ValueError("BL33 is empty/oversized")
    out = bytearray(official[:16] + bytes(40 * 3))
    for index, (uid, off, size, flags) in enumerate(entries):
        payload = uboot if uid == BL33 else official[off:off+size]
        if uid == BL31 and payload.startswith(b"\xfd7zXZ\x00"):
            raise ValueError("Compressed reference BL31 not supported")
        out.extend(bytes((-len(out)) % 16))
        pos = len(out)
        out.extend(payload)
        struct.pack_into("<16sQQQ", out, 16+index*40, uid, pos, len(payload), flags)
    # Standard terminator records end-of-package.
    struct.pack_into("<16sQQQ", out, 96, bytes(16), len(out), 0, 0)
    if len(out) > 0x200000:
        raise ValueError("FIP exceeds NX32U 2 MiB partition")
    parse(out)
    a = next(x for x in entries if x[0] == BL31)
    b = next(x for x in parse(out) if x[0] == BL31)
    assert official[a[1]:a[1]+a[2]] == out[b[1]:b[1]+b[2]]
    return out


if __name__ == "__main__":
    official, uboot, dest = map(pathlib.Path, sys.argv[1:])
    data = pack(official.read_bytes(), uboot.read_bytes())
    dest.write_bytes(data)
    report = {"status": "EXPERIMENTAL_NOT_FOR_FLASHING", "hardwareValidated": False,
              "oemBl2Compatibility": "UNPROVEN for custom BL33",
              "oemBl2Sha256": "5c182b376db5250fa38ba45473dbaa2c3747354a4f9bf5b0cc3b42404e925772",
              "officialFipSha256": OFFICIAL_SHA,
              "bl31PreservedByteForByte": True, "bl2Generated": False,
              "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
              "components": [{"uuid": u.hex(), "offset": o, "size": s,
                              "sha256": hashlib.sha256(data[o:o+s]).hexdigest()}
                             for u, o, s, _ in parse(data)]}
    dest.with_suffix(".json").write_text(json.dumps(report, indent=2)+"\n")
