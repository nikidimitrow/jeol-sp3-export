# Changelog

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
