# Changelog

## 1.1.4 (2026-12-19)

- **Oxide quantification mode support:** When a JEOL `.SP3` file is saved in oxide mode (`Quant/<El>/ChemWeight == 0`,
  actual mass % in `Quant/<El>/Formula` and `Quant/<El>/Weight`), the exporter now extracts non-zero oxide values into
  `jeol_quant_mass_pct`, records `jeol_quant_mode` (`"element"`, `"oxide"`, or `"none"`), and preserves the full table
  in `jeol_quant_oxide_mass_pct`. Element-mode sessions are unchanged.
- **Scale bar validation against stale `img.txt` labels:** If `img.txt` `$$SM_MICRON_MARKER` is stale while the
  rendered `pnu.bmp` bar matches a standard JEOL 1-2-5 bar length (`0.1–2000 µm`) against `.asw` `um_per_px` within
  `±1.0 px`, the scale check passes, records `inferred_bar_um`, and reports the stale `img.txt` label as a non-mandatory
  `WARN`. Genuinely wrong or corrupted scale bars still fail.
- **Polling-average `CountRate` and `DeadTime` checks:** Compares `sum/LiveTime` against the acquisition mean
  `CountRateSum/CountRateNum` (`±10%` mandatory bound, `>2%` non-mandatory `WARN`) and `1 - LiveTime/RealTime` against
  `DeadTimeSum/DeadTimeNum` (`<2%` mandatory, `>=1%` non-mandatory `WARN`), avoiding false failures from instantaneous
  final-poll drift.
- **`2003Position` float32 scan-grid slope tolerance:** Relaxes the unit-slope check from `0.01` to `0.25` units/FOV
  while keeping the strict `0.1 µm` physical residual check, eliminating false failures from IEEE-754 float32 truncation
  on closely spaced analysis points.
- Added 3 unit tests covering oxide quantification mode, moderate count-rate drift warnings, and stale `img.txt` scale
  bar labels.

## 1.1.3 (2026-12-16)

- Weak pile-up peaks whose energy matches the sum of two much stronger peaks (at least 10× stronger, including K+L
  pairs such as S Kα + Fe Lα at 3.013 keV) closer than any line in the label library are now labeled `sum peak`
  instead of a nearby element line (such as `Ag La` at 2.984 keV).
- Added unambiguous light and ore-mineral lines (`Na Ka`, `Mg Ka`, `K Ka`, `Sn La`, `Sb La`, `Sb Lb1`, `Sb Lb2`,
  `Sb Lg1`, `Te La`) to the peak-label library (`LINE_LIBRARY`).
- Added `CITATION.cff` (CFF 1.2.0) for GitHub citation support and Zenodo archiving, validated in CI.
- Exported spectra, images and record trees are unchanged, apart from the version string and peak labels in
  `metadata.json` / `report.txt`.

## 1.1.2 (2026-12-15)

- A point label, view, project, operator, instrument, folder or file name with characters outside ASCII (for example
  Japanese) no longer stops the export. Before, the run ended with exit code 2 and an unclear `UnicodeEncodeError`,
  and left an incomplete output folder.
- The `.msa` format is ASCII, so such characters are written there as escapes, for example `\u70b9` for `点`. The
  original text is kept in `metadata.json`, in the record trees and in the output file names.
- Not changed: text in the `.asw` and `.SP3` files must be UTF-8 or Shift-JIS (see "Limits" in the README).
- Exports of sessions with ASCII names are unchanged, apart from the version string.

## 1.1.1 (2026-12-15)

**Security fix. Do not use 1.1.0 on files you did not record yourself.**

Version 1.1.0 put the point label from the `.asw` file into the names of the `.msa` and `.csv` files without
checking it. On Windows:

- a label with `..\` made the program write these files outside the output folder, where they could replace
  existing `.msa` and `.csv` files, and still end with exit code 0;
- a label with `:` (for example `12:30`) put the spectrum into an NTFS alternate data stream, so the output looked
  empty, also with exit code 0.

Exports made with 1.1.0 are correct if all point labels are plain text such as `001`.

- Every output name is now checked before the first file is written. A name with a path separator, a colon or
  another character that Windows does not allow, a Windows device name or a name that is too long ends with exit
  code 2 and a message that names the label.
- Two points that would write the same output file also end with exit code 2.
- An existing link in the output folder that leads out of it stops the run instead of being followed.
- The content of the exported files is unchanged, apart from the version string.

## 1.1.0 (2026-12-15)

First public version. It generalises an internal 1.0.0 that was tied to one measurement session.

- Values known from outside the files (acquisition conditions, expected X-ray lines, vendor
  quantification, a report image with point markers) moved from the code into an optional JSON file,
  `--expect FILE`. Without it those checks are reported as `SKIPPED`, never as `PASS`.
- `--input` and `--out` are required; there are no default paths.
- Voltage, working distance, magnification and date are compared between `.SP3`, `.asw` and `img.txt`
  even when there is no expected value.
- Missing SEM side-cars (`img.txt`, `pnu.bmp`) and sessions with a single point are handled.
- A damaged `.asw` is reported with offset and hexdump, like a damaged `.SP3`. A missing record, file or
  an unsupported image ends with exit code 2.
- `outputs_sha256` in `metadata.json` lists only the files written by the run.
- The exported spectra, image and record trees are unchanged; only the version string in the
  `.msa` comment and the TIFF `Software` tag differs.
