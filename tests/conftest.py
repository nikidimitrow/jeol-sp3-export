# SPDX-FileCopyrightText: 2026 nikidimitrow
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import parse_jeol_sp3 as exporter  # noqa: E402
import synthetic_session as syn  # noqa: E402


class Result:
    def __init__(self, code, out):
        self.code, self.out = code, out
        meta = out / "metadata.json"
        self.meta = json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else None
        self.report = (out / "report.txt").read_text(encoding="utf-8") if (out / "report.txt").is_file() else ""

    def names(self, status):
        return [c["name"] for c in self.meta["validation"] if c["status"] == status]


@pytest.fixture
def session(tmp_path):
    return syn.write_session(tmp_path / "session")


@pytest.fixture
def run(session, tmp_path):
    def _run(expect=None, out="out"):
        args = ["--input", str(session), "--out", str(tmp_path / out)]
        if expect is not None:
            f = tmp_path / "expect.json"
            f.write_text(expect if isinstance(expect, str) else json.dumps(expect), encoding="utf-8")
            args += ["--expect", str(f)]
        return Result(exporter.main(args), tmp_path / out)
    return _run
