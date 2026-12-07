# Willow data

The test shots come from Google Quantum AI's public dataset for the Willow memory experiments:

> Google Quantum AI, 'Data for "Quantum error correction below the surface code threshold"', version 1.0.0, Zenodo,
> 2024-08-26. https://doi.org/10.5281/zenodo.13273331. License: CC-BY-4.0.

The paper is R. Acharya et al. (Google Quantum AI and Collaborators), "Quantum error correction below the surface
code threshold", Nature 638, 920 to 926 (2025), arXiv:2408.13687.

## What this repository contains, and the changes made

Two files are derived from the dataset file `google_105Q_surface_code_d3_d5_d7.zip`, patch `d7_at_q6_7`, bases X
and Z, rounds r = 10, 13, 30, 50, 70, 90, 110, 130, 150, 170, 190, 210, 230 and 250 (28 directories), shots 0 to 35
of each directory (1,008 shots):

- `board/bench_vectors.txt.gz`: per shot, the detection events from `detection_events.b8`, regrouped into one 48-bit
  word per detector layer (r rounds plus the final data-qubit layer) and padded with zero layers to a multiple of 21,
  with the reference frame of this decoder's software model. Line format:
  `basis r shot NL NLp frame frame_drop w0 .. w_{NLp-1}`. SHA-256 of the unzipped text:
  451ed29152ab6cbc5ece1b933c053c55ca90d594a14064cc8304208ca73d2010.
- `accuracy/ler_refs.tsv`: per shot, the recorded observable flip (`obs_flips_actual.b8`, bit 0), the software
  model's frame, and whether PyMatching 2.4.0 and correlated PyMatching fail on that shot when run with the
  directory's stored SI1000 error model.

The detection events and observables themselves are Google's measurements; nothing in them was changed.

## The full dataset

`data/fetch_willow.sh` downloads the 5.7 GB zip file from Zenodo into a directory you choose and checks its MD5
(21fa6ad35b395d838ebcdbc92e364a12, the value Zenodo lists). It is not needed for anything else in this repository.
