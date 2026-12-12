# Spec eye check (by hand, not by program)

Emerson asked for a person to compare the specs on the Lightning tab with NVIDIA's own data sheets. NVIDIA's site may
not be read by a program (see `data/string_sources.json`), so this is done by a person in a browser. Fill in the last
two columns, then fix or remove anything that does not match. Then run `python tools/fill_chips.py` and delete each
checked field from `needs_eye_check` in `data/chips.json`.

Values are left blank here on purpose: copy them from the Lightning tab, not from memory.

| GPU | Which version Wikipedia's row is | Field | On the Lightning tab | On NVIDIA's data sheet | Match? |
|---|---|---|---|---|---|
| T4 | T4 | memory / memory speed / FP16 | | | |
| L4 | L4 | memory / memory speed / FP16 | | | |
| L40S | L40S | memory / memory speed / FP16 | | | |
| A100 | **PCIe** (our list says 40 GB; Azure's price is the 80 GB one) | memory / memory speed / FP16 | | | |
| H100 | **SXM** (Azure's price is the 94 GB NVL) | memory / memory speed / FP16 | | | |
| H200 | SXM | memory / FP16 | | | |
| H200 | SXM | memory speed: **left out**, the page's figure looked wrong. Type NVIDIA's with its link. | blank | | |
| B200 | B200 | memory / memory speed | | | |
| B200 | B200 | FP16: **left out**, the page's figure looked too low. Type NVIDIA's with its link. | blank | | |
| RTX PRO 6000 | not on the page (only desktop versions) | all three: type NVIDIA's server edition figures with the link | blank | | |

What to watch for:
- **FP16 with or without sparsity.** NVIDIA's data sheets often print the "with sparsity" figure, which is twice the
  normal one, sometimes with an asterisk. Our column must be the normal (dense) figure for every GPU, or blank.
- **Which version.** SXM and PCIe (or NVL) versions have different memory speed and compute. The row must match the
  version we mean, and the note must say which.
- **Units.** Memory speed in GB/s (a data sheet may say TB/s: 3.35 TB/s is 3,350 GB/s).
