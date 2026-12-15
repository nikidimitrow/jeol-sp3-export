# SPDX-FileCopyrightText: 2026 nikidimitrow
# SPDX-License-Identifier: GPL-3.0-or-later
"""Record-tree parser, lossless round-trips and the rosettasciio diagnosis."""
import io
import json
import struct
from pathlib import Path

import make_synthetic_sp3 as tiny
import numpy as np
import parse_jeol_sp3 as ex
import pytest
import rsciio
import synthetic_session as syn
from rsciio.jeol import _api as jeol_api

PATCH = Path(__file__).resolve().parents[1] / "patches" / "rsciio_parsejeol_value_node_fix.diff"
BUFFERS = {"published synthetic .SP3": tiny.build(), "full .SP3": syn.build_sp3("S1.SP3"), ".asw": syn.build_asw()}


@pytest.mark.parametrize("name", BUFFERS)
def test_round_trips(name):
    buf = BUFFERS[name]
    warnings = []
    root = ex.parse_tlv(buf, warnings)
    assert warnings == []
    assert ex.serialize(root) == buf
    assert ex.json_to_bytes(json.loads(json.dumps(ex.node_to_json(root), allow_nan=False))) == buf


def test_values_of_the_published_synthetic_file():
    root = ex.parse_tlv(tiny.build(), [])
    assert root.at("RawData").value.tolist() == [0, 3, 17, 40, 22, 9, 4, 1]
    assert root.at("RawData").value.dtype == np.dtype("<i4")
    assert root.at("Match/Fe").scalar() == 26 and root.at("Match/Fe/Line").scalar() == 1


def test_unknown_marker_reports_offset_and_bytes():
    buf = bytearray(tiny.build())
    pos = buf.index(b"\x01\x06\x00\x00\x00CoefA\x00")
    buf[pos] = 0x7E
    with pytest.raises(ex.TLVFormatError) as e:
        ex.parse_tlv(bytes(buf), [])
    assert e.value.offset == pos
    assert "0x7e" in str(e.value) and f"{pos:#08x}" in str(e.value) and "7e 06 00 00 00" in str(e.value)


def test_unknown_type_code_is_an_error():
    buf = tiny.build()
    good = b"CoefA\x00" + struct.pack("<i", 5)
    assert buf.count(good) == 1
    with pytest.raises(ex.TLVFormatError, match="UNKNOWN value type code 77"):
        ex.parse_tlv(buf.replace(good, b"CoefA\x00" + struct.pack("<i", 77)), [])


@pytest.mark.parametrize("cut", [1, 5, 100, 250])
def test_truncation_is_an_error(cut):
    with pytest.raises(ex.TLVFormatError):
        ex.parse_tlv(tiny.build()[:-cut], [])


def test_trailing_bytes_are_an_error():
    with pytest.raises(ex.TLVFormatError, match="trailing"):
        ex.parse_tlv(tiny.build() + b"\x00", [])


def on_disk(tmp_path, buf):
    f = tmp_path / "x.SP3"
    f.write_bytes(buf)
    fd = open(f, "rb")
    fd.seek(16)
    return fd


def test_installed_rosettasciio_fails_and_the_patch_fixes_it(tmp_path):
    buf = tiny.build()
    with on_disk(tmp_path, buf) as fd, pytest.raises(TypeError):
        jeol_api._parsejeol(fd)
    with on_disk(tmp_path, buf) as fd:
        tree = ex.build_patched_parsejeol()(fd)
        assert fd.tell() == len(buf)
    assert tree["Match"]["Fe"]["value"] == 26 and tree["Match"]["Fe"]["Line"] == 1
    leaves, bad = ex.compare_trees(ex.parse_tlv(buf, []), tree)
    assert leaves > 0 and bad == []


def test_the_patch_is_only_applied_in_memory():
    assert Path(jeol_api.__file__).read_text(encoding="utf-8").count(ex.PATCH_ANCHOR) == 1


@pytest.mark.skipif(rsciio.__version__ != ex.TESTED_RSCIIO, reason="diff was made against another rosettasciio version")
def test_shipped_diff_is_the_generated_one():
    assert ex.patch_diff() == io.TextIOWrapper(io.BytesIO(PATCH.read_bytes()), encoding="utf-8").read()
