#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""
make_synthetic_sp3.py - build a tiny SYNTHETIC file in the JEOL "2003" record
layout used by JED-2300 .SP3 spectra, for documentation and tests.

It contains no measured data: every value below is made up. Standard library
only (no rosettasciio, no GPL code).

Layout of one record (little-endian):
    0x01 | int32 key_len | key bytes (NUL-terminated) | int32 type | int32 nbytes
         | value (nbytes) | child records ... | 0xFF
The root record has the same layout WITHOUT the leading 0x01 marker.

Usage:  python make_synthetic_sp3.py [out_file]   (default: synthetic.SP3)
"""

import struct
import sys
from pathlib import Path

CONTAINER, U16, I32, F64, I32_ARR, STR = 0, 2, 3, 5, 8, 12


def value_bytes(type_code, value):
    if type_code == CONTAINER:
        return b""
    if type_code == STR:
        return value.encode("ascii") + b"\x00"
    fmt = {U16: "H", I32: "i", F64: "d"}.get(type_code)
    if fmt:
        return struct.pack("<" + fmt, value)
    if type_code == I32_ARR:
        return struct.pack(f"<{len(value)}i", *value)
    raise ValueError(type_code)


def record(key, type_code, value=None, children=(), marker=True):
    k = key.encode("ascii") + b"\x00"
    v = value_bytes(type_code, value)
    head = (b"\x01" if marker else b"") + struct.pack("<i", len(k)) + k + struct.pack("<ii", type_code, len(v)) + v
    return head + b"".join(children) + b"\xff"


def build():
    return record("EDS", CONTAINER, marker=False, children=[
        record("Number", I32, 1),
        record("FileType", STR, "JED2003spc.1"),
        record("CoefA", F64, 0.01),
        record("CoefB", F64, 0.002),
        record("Params", CONTAINER, children=[
            # a value-carrying record WITH children that rosettasciio handles (key ends in PAGEn)
            record("PARAMPAGE1", STR, "EDXRF", children=[record("NumCH", I32, 8)]),
        ]),
        record("RawData", I32_ARR, [0, 3, 17, 40, 22, 9, 4, 1]),
        record("LiveTime", F64, 10.0),
        record("Match", CONTAINER, children=[
            # a value-carrying record WITH children that rosettasciio 0.16.0 does NOT handle
            record("Fe", U16, 26, children=[record("Line", I32, 1)]),
        ]),
    ])


def hexdump(b, start, end):
    out = []
    for p in range(start, end, 16):
        chunk = b[p:min(p + 16, end)]
        hx = " ".join(f"{x:02x}" for x in chunk)
        out.append(f"{p:06x}: {hx:<47}  " + "".join(chr(x) if 32 <= x < 127 else "." for x in chunk))
    return "\n".join(out)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "synthetic.SP3")
    data = build()
    out.write_bytes(data)
    print(f"wrote {out} ({len(data)} bytes)")
    print("root record (16 bytes):")
    print(hexdump(data, 0, 16))
    i = data.index(b"\x01\x03\x00\x00\x00Fe\x00")
    print("Match/Fe record + its child Line:")
    print(hexdump(data, i, len(data)))
