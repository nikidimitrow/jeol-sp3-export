# Changelog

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
