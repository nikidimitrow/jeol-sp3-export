# jeol-sp3-export

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25277275.svg)](https://doi.org/10.5281/zenodo.25277275)

Lossless, validating exporter for JEOL SEM-EDS sessions recorded with Analysis Station (JED-2300,
"2003" record layout): one `.asw` project with its `.SP3` point spectra and `.BMP` image.

> Use version 1.1.1 or newer. Version 1.1.0 can write outside the output folder on Windows when an `.asw` file
> contains a crafted point label; see the [changelog](CHANGELOG.md).

It writes open formats (EMSA/MAS `.msa`, CSV, TIFF, JSON) and then checks its own work. It stops when a
file contains something it does not understand, instead of guessing.

**Try it in the browser:** [JEOL SP3 Export](https://huggingface.co/spaces/nikidimitrow/jeol-sp3-export) on Hugging
Face converts a ZIP of one session folder. Uploads go to a public server, so run the program on your own
computer for data you may not share.

**Background**

- Format description, with a small synthetic `.SP3` file and its generator:
  [Reading JEOL JED-2300 `.SP3` EDS spectra](https://huggingface.co/datasets/nikidimitrow/jeol-sp3-synthetic)
- Hugging Face collection grouping the format notes and browser converter:
  [JEOL SEM-EDS (.SP3)](https://hf.co/collections/nikidimitrow/jeol-sem-eds-sp3)
- The rosettasciio bug this works around, and the proposed fix:
  [hyperspy/rosettasciio#501](https://github.com/hyperspy/rosettasciio/issues/501)
- A reader for the exported files that shares no code with this program (Rust, Apache-2.0):
  [semeds-core](https://github.com/nikidimitrow/semeds-core)

## Use

Python 3.11 or newer.

```
python -m pip install -r requirements.txt
python parse_jeol_sp3.py --input SESSION_FOLDER --out OUTPUT_FOLDER [--expect FILE]
```

`SESSION_FOLDER` must contain exactly one `.asw` file. It is opened read-only, its SHA-256 hashes are
compared before and after the run, and the program refuses to write inside it.

To try it without instrument data:

```
python tests/synthetic_session.py synthetic
python parse_jeol_sp3.py --input synthetic --out out --expect examples/expectations.example.json
```

| Output | Content |
|---|---|
| `P<point>_<file>.msa` | spectrum, EMSA/MAS (ISO 22029), with calibration, live/real time and position |
| `P<point>_<file>.csv` | `channel,energy_keV,counts` |
| `<image>.tif` | uncompressed 8-bit greyscale image with its pixel size |
| `tree_<file>.json` | every record of the `.asw` / `.SP3` file; converts back to the original bytes |
| `metadata.json` | all parameters, SHA-256 of inputs and outputs, result of every check |
| `rsciio_parsejeol_value_node_fix.diff` | proposed fix for rosettasciio |
| `report.txt` | the console report |

`metadata.json`, `report.txt`, the record trees and the `.msa` headers include operator, instrument and
file names. Read them before you share an export.

`.msa` is an ASCII format: other characters in a name are written there as escapes, for example `\u70b9` for `点`.
`metadata.json` and the record trees keep the original text.

| Exit code | Meaning |
|---|---|
| 0 | no mandatory check failed (look at the `SKIPPED` and `WARN` lines too) |
| 1 | at least one mandatory check failed |
| 2 | an input could not be decoded or is missing, a point label cannot be used in a file name, or the expectations file is invalid |

## Checks

These always run:

- output names are plain file names inside the output folder, valid on Windows, Linux and macOS, and all different;
  this is checked before anything is written;
- record grammar up to the last byte; unknown tags, markers or type codes stop the run with offset and hexdump;
- tree → bytes and JSON → bytes give the original file;
- the strict parser agrees with rosettasciio's parser (with the fix applied in memory only; the installed
  package is not modified);
- geometry of image, stage and points; image decoding; scale bar, if the SEM side-cars are there;
- counts against live time and count rate; dead time; voltage, WD and magnification between files;
- every export is read back and compared.

These need values from outside the files and are `SKIPPED` without `--expect`: acquisition conditions,
X-ray line energies, strongest peaks, vendor quantification and point markers in a report image.

**Line energies.** An EDS detector does not resolve Kα1 and Kα2, so a peak is compared with their weighted
centroid:

- mandatory: measured energy within ±20 eV of the Kα1/Kα2 (Lα1/Lα2) centroid;
- mandatory: fitted channel within ±1 of the vendor's own peak search (`PeakTable`), if the file has that peak;
- warning only: more than 20 eV from Kα1 (Lα1) itself.

## Expectations file

A JSON file; [`examples/expectations.example.json`](examples/expectations.example.json) is a complete one for
the synthetic session. Every key except `schema` is optional, and unknown keys are rejected.

| Key | Content |
|---|---|
| `schema` | `"jeol-sp3-export/expect/1"` |
| `description` | free text |
| `acquisition` | `voltage_kV`, `wd_mm`, `mag`, `pixels`, `process_time`, `date`, `instrument`, `live_time_s`, `real_time_s`, `dead_time_pct`, `count_rate_cps`; the last four must match at least one spectrum together |
| `spectra.<file>.lines` | lines that must be found, e.g. `["Fe Ka", "Cu Ka"]` |
| `spectra.<file>.two_strongest` | the two strongest peaks, in any order |
| `spectra.<file>.quant_mass_pct` | `{element: mass %}` as printed by the vendor software |
| `lines.<name>.components` | `[[keV, relative intensity], ...]`, Kα1 or Lα1 first; needed for lines that are not built in |
| `lines.<name>.ref_keV` | replaces the Kα1/Lα1 reference of the warning |
| `marker_image` | `file`, `window_half_px`, `max_offset_px`, `max_spread_px`: an image in the session folder with magenta `+` markers at the points |
| `quant_tolerance_pct` | default 0.0051 (values printed with two decimals) |

Built-in lines: Kα of Si, S, Ca, Ti, Cr, Mn, Fe, Co, Ni, Cu, Zn and As; Lα of Ag, Sn, Au and Pb (energies from the
X-Ray Data Booklet, Table 1-2). Keep expectations for real data next to that data;
`*.expect.json` is ignored by git here.

## Limits

- Only the first sample and view of a project are exported, and only point spectra (`.SP3`), not maps.
- The image must be an uncompressed 8-bit greyscale BMP.
- Text in the `.asw` and `.SP3` files is read as UTF-8 or Shift-JIS, as rosettasciio does. Text in another code page
  (for example Windows Cyrillic) stops the run with exit code 2, or gives wrong characters if its bytes are also valid
  Shift-JIS; the record trees still convert back to the original bytes.
- The fix for rosettasciio is tied to version 0.16.0; with another version the run stops if the
  code to replace is not found.
- Developed against files from a single instrument. No measured data is included here; the tests use
  synthetic files only. If a file from another instrument stops with an unknown type code, the
  offset and bytes in the message are what is needed to add it.

## Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest
```

## License

Copyright (C) 2026 nikidimitrow. GPL-3.0-or-later, see [LICENSE](LICENSE). The program imports rosettasciio (GPL-3.0-or-later) and runs a patched
copy of one of its functions. The generators `tests/make_synthetic_sp3.py` (from the dataset linked above)
and `tests/synthetic_session.py` are Apache-2.0, see [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).
