# SPDX-FileCopyrightText: 2026 nikidimitrow
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end runs on a synthetic session, including one defect at a time."""
import copy
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import parse_jeol_sp3 as ex
import pytest
import rsciio.msa
import synthetic_session as syn
from PIL import Image

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "expectations.example.json"
DETERMINISTIC = ("*.msa", "*.csv", "*.tif", "tree_*.json", "*.diff")
# rows that need outside knowledge; none of them may be PASS without --expect
EXPECT_ONLY = ("vs expected value", "expected X-ray lines", "two strongest", "mean dE", "BMP 8-bit", "markers in",
               "centroid", "Ka1/La1 reference", "PeakTable", "(pt 0")


def digest(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def edited(path, value):
    """Expectations with one value replaced; path like ('acquisition', 'mag')."""
    d = copy.deepcopy(syn.expectations())
    node = d
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = value
    return d


def test_example_file_matches_the_synthetic_session():
    assert json.loads(EXAMPLE.read_text(encoding="utf-8")) == syn.expectations()
    ex.load_expectations(EXAMPLE)


def test_with_expectations(run):
    r = run(syn.expectations())
    assert r.code == 0
    assert r.names("FAIL") == [] and r.names("WARN") == []
    assert r.names("SKIPPED") == ["point markers in a report image vs predicted px"]
    assert len([n for n in r.names("PASS") if "centroid" in n]) == 6
    assert len([n for n in r.names("PASS") if "PeakTable" in n]) == 6
    assert r.meta["expectations"]["schema"] == ex.EXPECT_SCHEMA


def test_without_expectations_they_are_skipped_not_passed(run):
    r = run()
    assert r.code == 0 and r.names("FAIL") == []
    assert r.meta["expectations"] is None
    assert len(r.names("SKIPPED")) == 1 + 1 + 8 + 3 + 3 + 1 + 3
    assert [n for n in r.names("PASS") if any(k in n for k in EXPECT_ONLY)] == []
    passed = " | ".join(r.names("PASS"))
    for k in ("re-serialised", "patched _parsejeol", "scan grid", "Pillow", "scale bar", "sum/LiveTime",
              "DeadTime vs", "rsciio.msa read-back", "Voltage [kV]: .SP3 == .asw", "Magnification: .asw == img.txt"):
        assert k in passed, k


def test_exports_do_not_depend_on_expectations_and_are_reproducible(run):
    a, b = run(out="a").out, run(syn.expectations(), out="b").out
    names = sorted(p.name for pat in DETERMINISTIC for p in a.glob(pat))
    assert len(names) == 3 + 3 + 1 + 4 + 1
    assert all((a / n).read_bytes() == (b / n).read_bytes() for n in names)


def test_export_contents(run, session):
    r = run()
    for fname, (memo, *_rest) in syn.SPECTRA.items():
        want = syn.counts(syn.SPECTRA[fname][2])
        stem = r.out / f"P{memo}_{Path(fname).stem}"
        msa = rsciio.msa.file_reader(str(stem) + ".msa")[0]
        assert msa["data"].tolist() == want
        assert (msa["axes"][0]["scale"], msa["axes"][0]["offset"]) == (syn.COEF_A, syn.COEF_B)
        rows = list(csv.reader(open(str(stem) + ".csv", newline="", encoding="ascii")))
        assert [int(x[2]) for x in rows[1:]] == want
        tree = json.loads((r.out / f"tree_{fname}.json").read_text(encoding="utf-8"))
        assert ex.json_to_bytes(tree) == (session / "SampleA" / "ViewA" / fname).read_bytes()
    with Image.open(r.out / "image.tif") as t, Image.open(session / "SampleA" / "ViewA" / "image.BMP") as b:
        assert np.array_equal(np.array(t), np.array(b))
    px = r.meta["points"][0]["position_px"]
    assert px == pytest.approx([1000 * syn.WIDTH / 4096, 600 * syn.HEIGHT / 3072])


def test_inputs_stay_untouched_and_only_this_runs_files_are_listed(run, session, tmp_path):
    before = digest(session)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "unrelated.txt").write_text("x")
    r = run(syn.expectations())
    assert digest(session) == before
    assert "unrelated.txt" not in r.meta["outputs_sha256"]
    assert {n: hashlib.sha256((r.out / n).read_bytes()).hexdigest() for n in r.meta["outputs_sha256"]} \
        == r.meta["outputs_sha256"]


@pytest.mark.parametrize("sub", [".", "out", "SampleA/ViewA"])
def test_refuses_to_write_inside_the_input(session, sub):
    before = digest(session)
    assert ex.main(["--input", str(session), "--out", str(session / sub)]) == 2
    assert digest(session) == before and not (session / "out").exists()


@pytest.mark.parametrize("path, value, row", [
    (("acquisition", "voltage_kV"), 14.0, "Voltage [kV]"),
    (("acquisition", "wd_mm"), 9, "WD [mm]"),
    (("acquisition", "mag"), 501, "Magnification"),
    (("acquisition", "pixels"), [syn.HEIGHT, syn.WIDTH], "Pixels"),
    (("acquisition", "process_time"), "T9", "Process Time"),
    (("acquisition", "date"), "2001-02-04", "Date"),
    (("acquisition", "instrument"), "other", "Instrument"),
    (("acquisition", "live_time_s"), 20.01, "LT/RT/DT/CR of >= 1 spectrum"),
    (("acquisition", "real_time_s"), 25.02, "LT/RT/DT/CR of >= 1 spectrum"),
    (("acquisition", "dead_time_pct"), 20.2, "LT/RT/DT/CR of >= 1 spectrum"),
    (("acquisition", "count_rate_cps"), 1, "LT/RT/DT/CR of >= 1 spectrum"),
    (("spectra", "S1.SP3", "lines"), ["Ag La"], "S1.SP3: Ag La"),
    (("spectra", "S1.SP3", "two_strongest"), ["V Ka", "Fe Ka"], "S1.SP3: two strongest peaks"),
    (("spectra", "S1.SP3", "quant_mass_pct"), {"V": 63.5, "Cu": 36.4}, "S1.SP3 (pt 001)"),
    (("spectra", "S1.SP3", "quant_mass_pct"), {"V": 63.6}, "S1.SP3 (pt 001)"),
    (("spectra", "S9.SP3"), {"lines": []}, "S9.SP3: spectrum named in the expectations file"),
    (("marker_image",), {"file": "none.png", "window_half_px": 9, "max_offset_px": 3, "max_spread_px": 1},
     "report image none.png (marker_image.file)"),
])
def test_wrong_expectation_fails(run, path, value, row):
    r = run(edited(path, value))
    assert r.code == 1
    assert row in r.names("FAIL")


def test_ka1_deviation_alone_is_only_a_warning(run):
    r = run(edited(("lines", "Cu Ka"), {"ref_keV": syn.CENTROID["Cu Ka"] + 0.025}))
    assert r.code == 0
    assert r.names("WARN") == ["S1.SP3: Cu Ka vs Ka1/La1 reference", "S2.SP3: Cu Ka vs Ka1/La1 reference"]


def replace_sp3(session, **kw):
    (session / "SampleA" / "ViewA" / "S1.SP3").write_bytes(syn.build_sp3("S1.SP3", **kw))


def test_wrong_calibration_fails_centroid(run, session):
    replace_sp3(session, coef_a=syn.COEF_A * 1.005)       # +40 eV at Cu Ka
    r = run(syn.expectations())
    assert r.code == 1 and "S1.SP3: Cu Ka vs Ka1/Ka2 (La1/La2) centroid" in r.names("FAIL")


@pytest.mark.parametrize("shift, code", [(0, 0), (2, 1)])
def test_vendor_peak_position(run, session, shift, code):
    replace_sp3(session, peak_shift_ch=shift)
    r = run(syn.expectations())
    assert r.code == code
    assert ("S1.SP3: V Ka channel vs JEOL PeakTable" in r.names("FAIL")) == bool(code)


@pytest.mark.parametrize("kw, row", [
    ({"rate_factor": 1.15}, "S1.SP3: sum/LiveTime vs CountRate"),
    ({"voltage": 14.0}, "Voltage [kV]: .SP3 == .asw == img.txt"),
])
def test_internal_inconsistency_fails_without_expectations(run, session, kw, row):
    replace_sp3(session, **kw)
    r = run()
    assert r.code == 1 and r.names("FAIL") == [row]


def test_moderate_countrate_drift_warns_not_fails(run, session):
    replace_sp3(session, rate_factor=1.03)
    r = run()
    assert r.code == 0 and r.names("FAIL") == []
    assert "S1.SP3: sum/LiveTime vs CountRate (>2 % drift)" in r.names("WARN")


def test_oxide_quantification_mode(run, session):
    replace_sp3(session, oxide_mode=True)
    r = run()
    assert r.code == 0 and r.names("FAIL") == []
    sp1 = r.meta["spectra"]["S1.SP3"]
    assert sp1["jeol_quant_mode"] == "oxide"
    assert sp1["jeol_quant_mass_pct"] == pytest.approx({"VO": 63.601, "CuO": 36.401})
    assert sp1["jeol_quant_oxide_mass_pct"]["O"] == 0.0


def test_stale_img_txt_micron_marker_warns_when_pnu_matches_standard_bar(run, session):
    # Replace pnu.bmp bar with an exact 50 um bar (50 / (240/642) = 133.75 -> 134 px) while img.txt stays 30 um
    (session / "pnu.bmp").write_bytes(syn.build_bmp(syn.WIDTH, 24, lambda x, y: 255 if 10 <= x < 144 and y == 12 else 0))
    r = run()
    assert r.code == 0 and r.names("FAIL") == []
    assert any("scale bar 50 um in pnu.bmp vs .asw um/px" in n for n in r.names("PASS"))
    assert any("img.txt vs pnu.bmp" in n for n in r.names("WARN"))
    assert r.meta["scale_bar"]["inferred_bar_um"] == 50.0


def test_wrong_field_of_view_fails(run, session):
    (session / "synthetic.asw").write_bytes(syn.build_asw(fov_w=syn.FOV_W * 1.01))
    r = run()
    assert r.code == 1 and r.names("FAIL") == ["FOV width = ScanSize/Mag  vs  View 2003PositionMM[2]"]


def test_wrong_scale_bar_fails(run, session):
    (session / "pnu.bmp").write_bytes(syn.build_bmp(syn.WIDTH, 24, lambda x, y: 255 if x < 90 and y == 12 else 0))
    r = run()
    assert r.code == 1 and any("scale bar" in n for n in r.names("FAIL"))


def test_missing_sidecars_are_skipped(run, session):
    (session / "pnu.bmp").unlink()
    (session / "img.txt").unlink()
    r = run()
    assert r.code == 0 and "scale bar in pnu.bmp vs label in img.txt" in r.names("SKIPPED")


def test_single_point_session(run, session):
    (session / "synthetic.asw").write_bytes(syn.build_asw(files=("S2.SP3",)))
    r = run()
    assert r.code == 0 and "2003Position scan grid (fit of PositionMM vs units)" in r.names("SKIPPED")
    assert r.meta["view"]["scan_grid_units"] == [4096, 3072]


@pytest.mark.parametrize("offset, code", [(0.0, 0), (6.0, 1)])
def test_report_image_markers(run, session, offset, code):
    scale, rgb = 0.5, np.full((syn.HEIGHT // 2, syn.WIDTH // 2, 3), 90, np.uint8)
    for i, (_, units, *_rest) in enumerate(syn.SPECTRA.values()):
        x = round(units[0] * syn.WIDTH / 4096 * scale + (offset if i == 0 else 0))
        y = round(units[1] * syn.HEIGHT / 3072 * scale)
        rgb[y, x - 4:x + 5] = rgb[y - 4:y + 5, x] = (255, 0, 255)
    Image.fromarray(rgb).save(session / "report.png")
    r = run(edited(("marker_image",), {"file": "report.png", "window_half_px": 9, "max_offset_px": 3,
                                       "max_spread_px": 1}))
    assert r.code == code
    assert len([n for n in r.names("FAIL" if code else "PASS") if n.startswith("3 markers in report.png")]) == 1


def test_damaged_spectrum_stops_with_offset(run, session, capsys):
    f = session / "SampleA" / "ViewA" / "S2.SP3"
    buf = bytearray(f.read_bytes())
    pos = buf.index(b"\x01\x08\x00\x00\x00RawData\x00")
    buf[pos] = 0x55
    f.write_bytes(buf)
    r = run()
    assert r.code == 2
    assert f"{pos:#08x}" in r.report and "0x55" in r.report and "RESULT: STOPPED" in r.report


def test_damaged_project_stops_with_offset(run, session, capsys):
    f = session / "synthetic.asw"
    f.write_bytes(f.read_bytes()[:-3])
    assert run().code == 2
    assert "at offset 0x" in capsys.readouterr().out


@pytest.mark.parametrize("defect", ["missing spectrum", "missing image", "reference outside", "no .asw", "no record"])
def test_unusable_session_exits_2(run, session, defect):
    view = session / "SampleA" / "ViewA"
    if defect == "missing spectrum":
        (view / "S3.SP3").unlink()
    elif defect == "missing image":
        (view / "image.BMP").unlink()
    elif defect == "reference outside":
        (session / "synthetic.asw").write_bytes(syn.build_asw(image_ref="\\..\\..\\x.BMP"))
    elif defect == "no .asw":
        (session / "synthetic.asw").unlink()
    else:
        (view / "S1.SP3").write_bytes(syn.rec("EDS", marker=False))
    assert run().code == 2


# Point labels are free text in the .asw file and become part of output file names.
@pytest.mark.parametrize("label", [
    "x\\..\\..\\ESCAPED", "x/../../ESCAPED", "1/2", "1\\2",   # other folders
    "1:hidden",                                              # NTFS alternate data stream
    "1?", "1*", "1|2", "<1>", '"1"', "1\n2", "1\x7f",         # not valid on Windows
    "RN.1",                                                  # P + RN.1 = the device PRN
    "a" * 260,
])
def test_label_that_is_no_file_name_stops_before_writing(run, session, tmp_path, capsys, label):
    (session / "synthetic.asw").write_bytes(syn.build_asw(labels={"S1.SP3": label}))
    before = digest(tmp_path)
    r = run()
    assert r.code == 2
    assert digest(tmp_path) == before                         # nothing written, inside or outside
    out = capsys.readouterr().out
    assert "FATAL" in out and repr(label)[:40] in out and "S1.SP3" in out


@pytest.mark.parametrize("label", ["1", "12.5", "A-3 (rim)", "..", "a_b,c;d"])
def test_ordinary_labels_still_work(run, session, label):
    (session / "synthetic.asw").write_bytes(syn.build_asw(labels={"S1.SP3": label}))
    r = run()
    assert r.code == 0
    assert (r.out / f"P{label}_S1.msa").stat().st_size > 0 and (r.out / f"P{label}_S1.csv").stat().st_size > 0


def msa_fields(path):
    """Header of an .msa file as {keyword: value}; fails if a byte is not ASCII."""
    head = path.read_bytes().decode("ascii").split("#SPECTRUM")[0]
    return {k.strip("# "): v for k, _, v in (ln.partition(": ") for ln in head.splitlines())}


def test_names_that_are_not_ascii(run, session):
    """.msa is an ASCII format: other characters are escaped there and kept as they are everywhere else."""
    folder, label, operator = "試料1\\視野1", "точка 1", "山田"
    (session / "SampleA" / "ViewA").rename(session / "SampleA" / "視野1")
    (session / "SampleA").rename(session / "試料1")
    (session / "試料1" / "視野1" / "S1.SP3").write_bytes(syn.build_sp3("S1.SP3", operator=operator))
    (session / "synthetic.asw").write_bytes(
        syn.build_asw(labels={"S1.SP3": label}, project="鉱石", view_name="視野1", folder=folder))
    r = run(syn.expectations())
    assert r.code == 0 and r.names("FAIL") == []

    f = msa_fields(r.out / f"P{label}_S1.msa")
    assert f["POINT"] == r"\u0442\u043e\u0447\u043a\u0430 1" and f["OWNER"] == r"\u5c71\u7530"
    assert f["TITLE"].startswith(r"\u9271\u77f3 \u8996\u91ce1 point \u0442")
    assert msa_fields(r.out / "P002_S2.msa")["TITLE"] == r"\u9271\u77f3 \u8996\u91ce1 point 002 (S2.SP3)"
    assert (r.out / f"P{label}_S1.csv").stat().st_size > 0

    assert r.meta["points"][0]["memo"] == label and r.meta["points"][0]["file"] == "試料1/視野1/S1.SP3"
    assert r.meta["spectra"]["S1.SP3"]["operator"] == operator
    assert label in r.report


@pytest.mark.parametrize("text, limit, expected", [
    ("SYN ViewA point 001 (S1.SP3)", None, "SYN ViewA point 001 (S1.SP3)"),
    ("a" * 70, 64, "a" * 64),
    ("10 \u00b5m", None, r"10 \xb5m"),
    ("ab\u8996c", 8, r"ab\u8996"),
    ("ab\u8996c", 7, "ab"),                                   # no half escape at the cut
    ("\U00020bb7", None, r"\U00020bb7"),
])
def test_ascii_text(text, limit, expected):
    assert ex.ascii_text(text, limit) == expected


@pytest.mark.parametrize("labels", [None, {"S1.SP3": "A"}])
def test_two_points_with_one_output_file_stop_before_writing(run, session, tmp_path, capsys, labels):
    (session / "synthetic.asw").write_bytes(syn.build_asw(files=("S1.SP3", "S1.SP3", "S2.SP3"), labels=labels))
    before = digest(tmp_path)
    assert run().code == 2
    assert digest(tmp_path) == before and "same output file" in capsys.readouterr().out


def test_output_path_accepts_only_files_directly_in_the_folder(tmp_path):
    assert ex.output_path(tmp_path, "P001_S1.msa") == tmp_path / "P001_S1.msa"
    for name in ("", ".", "..", "../x", "..\\x", "a/b", "C:x", "con", "NUL.txt", "lpt1.tif", "a.", "a "):
        with pytest.raises(ex.OutputNameError):
            ex.output_path(tmp_path, name)


def test_output_path_refuses_a_link_out_of_the_folder(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    try:
        (out / "P001_S1.msa").symlink_to(tmp_path / "elsewhere.msa")
    except OSError:
        pytest.skip("no permission to create symbolic links")
    with pytest.raises(ex.OutputNameError):
        ex.output_path(out, "P001_S1.msa")


@pytest.mark.parametrize("text", [
    "not json", "[]", "{}", '{"schema": "other/1"}',
    '{"schema": "jeol-sp3-export/expect/1", "typo": 1}',
    '{"schema": "jeol-sp3-export/expect/1", "acquisition": {"voltage": 15}}',
    '{"schema": "jeol-sp3-export/expect/1", "acquisition": {"mag": "500"}}',
    '{"schema": "jeol-sp3-export/expect/1", "acquisition": {"date": "3.2.2001"}}',
    '{"schema": "jeol-sp3-export/expect/1", "lines": {"Zz Ka": {"ref_keV": 4.5}}}',
    '{"schema": "jeol-sp3-export/expect/1", "spectra": {"S1.SP3": {"lines": ["Zz Ka"]}}}',
    '{"schema": "jeol-sp3-export/expect/1", "marker_image": {"file": "a.png"}}',
    '{"schema": "jeol-sp3-export/expect/1", "marker_image": {"file": "../a.png", "window_half_px": 9, '
    '"max_offset_px": 3, "max_spread_px": 1}}',
])
def test_invalid_expectations_exit_2(run, text):
    r = run(text)
    assert r.code == 2 and not r.out.exists()


def test_missing_expectations_file_exits_2(session, tmp_path):
    assert ex.main(["--input", str(session), "--out", str(tmp_path / "o"), "--expect", str(tmp_path / "no.json")]) == 2


def test_label_peak_prefers_strong_pair_sum_peak_and_labels_sb():
    # Synthetic pyrite-like strong peaks: S Ka (2.311), Fe Ka (6.398), Fe La (0.704)
    peaks = [
        {"E_keV": 2.311, "net_height": 180000.0},
        {"E_keV": 6.398, "net_height": 36000.0},
        {"E_keV": 0.704, "net_height": 18000.0},
        {"E_keV": 7.052, "net_height": 4800.0},
    ]
    # Weak pile-up S Ka + Fe La (3.015 keV) is 29 eV from Ag La (2.984) -> must be sum peak
    assert ex.label_peak(3.013, peaks, net_height=400.0) == "sum peak"
    # Weak pile-up S Ka + S Ka (4.622 keV) -> sum peak rather than Fe Ka escape (4.664)
    assert ex.label_peak(4.622, peaks, net_height=1100.0) == "sum peak"
    # A real strong Ag La peak is not 10x weaker than two parents -> stays Ag La
    assert ex.label_peak(2.988, [{"E_keV": 2.988, "net_height": 67000.0}, *peaks], net_height=67000.0) == "Ag La"
    # Antimony L lines are in the library
    assert ex.label_peak(3.604, peaks, net_height=1500.0) == "Sb La"
    assert ex.label_peak(3.843, peaks, net_height=400.0) == "Sb Lb1"


def test_citation_version_matches_script():
    text = (Path(__file__).resolve().parents[1] / "CITATION.cff").read_text(encoding="utf-8")
    assert f'version: "{ex.SCRIPT_VERSION}"' in text
