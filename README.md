# A surface-code decoder on an AMD Kria KV260, measured on Google Willow data

This repository holds the Verilog, the bitstream and the board results of a union-find decoder for the distance-7
surface code, running in the programmable logic (PL) of an AMD Kria KV260 at 124.998749 MHz. On 1,008 recorded
Willow d = 7 memory shots (Acharya et al. 2024, CC-BY-4.0), fed into the decoder at one syndrome round every
137 clocks (1.096 µs), the board returned every shot's logical answer a mean of 7.59 µs after the shot's final
round (median 6.96 µs, p99 16.86 µs, worst 20.58 µs), with no input overrun. Each latency, counted in PL clocks,
equals the Verilator simulation of the same RTL to the clock on all 1,008 shots, and each decoded frame equals the
reference model's. In Verilator the same RTL keeps the 1.096 µs cadence on 28,000 shots (mean 7.57 µs, worst
34.64 µs). The decoder is less accurate than PyMatching on the same shots (31.6% against 27.2% logical failures
per shot), and no machine-checked proof covers this RTL.

![Latency histogram, board and Verilator](figures/latency_histogram.png)

## Live run

[![Final frame of the live run: 1,008 of 1,008 shots PASS](media/kv260_live_demo_final.png)](media/kv260_live_demo.mp4)

A 51-second recording of the board running the decoder on 7 December 2026 ([`media/kv260_live_demo.mp4`](media/kv260_live_demo.mp4)).
The bitstream is checked and loaded, all 1,008 shots stream through the decoder at full speed, and the measured
per-shot results are then replayed on screen next to the cycle-accurate simulation. `demo/DEMO.md` shows how to run it.
The board itself is in [`media/kv260_board.jpg`](media/kv260_board.jpg).

## What the numbers mean

Latency is the number of PL clocks from the clock on which the decoder accepts a shot's final detector layer to
the clock on which it sets the shot's logical answer (the frame bit). The PL counts it in hardware and the bench reads
it from a register after each shot, so the processor and Linux play no part in it. This follows the definition
Google used for its real-time decoding result ("the time between the decoding software receiving the final cycle of
syndrome measurements" and "the time when the decoder returns its correction", arXiv:2408.13687, Section V).

Keeping pace is a separate property, throughput. During a shot the PL presents one round every 137 clocks, close
to Willow's 1.1 µs cycle. Rounds are buffered, and each time 21 rounds are complete a window must start on its
decoder core. If the core is still busy, the decoder has fallen behind and the PL raises an overrun flag. The flag
stayed at zero on the board and in simulation. Keeping pace does not mean that each answer comes within one cycle:
the answer for a shot comes several rounds after its final round, as the figure below shows.

![Throughput and latency](figures/timing.png)

The design reason it keeps pace: every 21 rounds each of the two decoder cores (A and B) receives one window of
rounds. A window that has not finished by a fixed deadline returns a fallback answer, so a core is free again within
2,871 clocks, inside the 2,877 clocks (21 × 137) before its next window. At 136 clocks per round the worst case no longer
fits, and simulated streams that hit the deadline overrun, as expected.

![Board against Verilator, per shot](figures/board_vs_verilator.png)

| | Board, 1,008 shots | Verilator, same 1,008 shots | Verilator, 28,000 shots |
|---|---|---|---|
| Mean latency | 949.0 clk = 7.592 µs | 949.0 clk = 7.592 µs | 946.5 clk = 7.572 µs |
| Median | 869.5 clk = 6.956 µs | 869.5 clk = 6.956 µs | 875 clk = 7.000 µs |
| p99 (nearest rank) | 2,108 clk = 16.864 µs | 2,108 clk = 16.864 µs | 2,202 clk = 17.616 µs |
| Worst | 2,573 clk = 20.584 µs | 2,573 clk = 20.584 µs | 4,330 clk = 34.640 µs |
| Overruns | 0 | 0 | 0 |
| Frames equal to the reference model | 1,008 | 1,008 | 28,000 |

The board's worst case is the worst of 1,008 shots, not of the design. The 28,000-shot simulation found a worse
shot (34.64 µs), and no bound on the latency has been proved.

## What is established and what is not

Established, with the evidence in this repository:

- The bitstream `board/ls21.bit.bin` decodes the 1,008 shots on a KV260 with every frame equal to the reference and
  every latency equal to Verilator (`results/board_2026-12-03/`). A control run that flips one expected frame ends
  in FAIL with exactly one mismatch, so the check can fail.
- The build meets timing at 8.000 ns (Vivado 2025.2, worst setup slack +0.017 ns, worst hold slack +0.017 ns,
  87,772 LUTs or 74.94% of the device). See `docs/EVIDENCE.md`.
- Logical failure rate on the same 1,008 shots, against Google's recorded observable: this decoder 318 (31.55%),
  PyMatching 274 (27.18%), correlated PyMatching 198 (19.64%) (`accuracy/ler_ls21_board.log`). The shots run up to
  250 rounds at d = 7, so these are per-shot rates over long experiments.

Not established:

- No machine-checked proof covers this RTL. Correctness here means agreement with a software reference model and
  with simulation, shot by shot, on the shots tested.
- The decoder is not connected to a quantum processor. The syndrome data are recorded Willow shots, written into an
  on-chip buffer and replayed by the PL at the 1.096 µs cadence. Transport from control electronics is not included,
  on either side of the comparison with Google's definition.
- Distance 7 only. Throughput was tested on shots of up to 250 rounds, not on unbounded streams.
- The worst-case latency above is observed, not bounded.

## Reproduce

Everything below runs on a laptop except the board run. Python 3 standard library is enough unless noted.

Recompute the board statistics and the verdict from the logged CSV, and replay the run in the terminal:

    python3 demo/live_demo.py --replay results/board_2026-12-03/ls21_results.csv \
        --log results/board_2026-12-03/ls21_bench.log

Regenerate the figures (needs matplotlib) and the accuracy count:

    python3 scripts/make_figures.py
    python3 accuracy/ler.py results/board_2026-12-03/ls21_results.csv

Reproduce the latencies in simulation (needs Verilator 5 and a C++17 compiler; the build compiles 5.7 MB of
generated Verilog, which took 41 s to 90 s on 8 cores in our runs):

    sim/build_sim.sh build                        # checks rtl/SHA256SUMS, writes build/obj/tb_srv
    python3 board/bench_ls21.py board/bench_vectors.txt.gz --sim build/obj/tb_srv --out sim_results.csv

The simulated bench drives the model exactly as the board bench drives `/dev/mem`, one AXI4-Lite access per
register access, and checks each latency against `board/expected_ls21.tsv`. This is slow: the first 300 shots (the
shorter ones) took 260 s, and all 1,008 take well over 40 minutes on one core. Use `--shots N` for a partial run; it
prints FAIL by design (not every shot ran), so compare `latency_differs=0` and `mismatches=0`. With `--shots 300`
the staged repository gave `latency_differs=0 mismatches=0 overruns=0`.

Run it on a KV260: see `board/README.md`. Rebuild the bitstream: see `vivado/README.md` (needs Vivado 2025.2).

## Hardware

AMD Kria KV260 Vision AI Starter Kit (K26 SOM, Zynq UltraScale+ XCK26), stock Ubuntu 22.04 image. The decoder is
in the PL behind one AXI4-Lite port at 0xA0000000; `pl_clk0` comes from the 1,499.985 MHz IOPLL divided by 12.
Nothing else is attached.

## Contents

| Path | What it is |
|---|---|
| `rtl/` | The Verilog of the shipped build: `d1_pl.v` (AXI4-Lite slave, shot buffer, round pacer, latency counter), `bd_top.v` (window scheduling), `core_a.v`, `core_b.v` (the two union-find cores). `bd_top.v` and the cores are generated Verilog; the generators are not included. |
| `board/` | Bitstream, device-tree overlay, the bench script, the 1,008 test shots and the per-shot Verilator expectations |
| `sim/` | Verilator register server and build script |
| `vivado/` | Build script and constraints, as used for the shipped bitstream (paths adapted to this layout) |
| `results/` | Board logs and CSVs of 2026-12-03, and the 28,000-shot Verilator latencies |
| `accuracy/` | Logical-failure count against Google's recorded observable, with PyMatching references |
| `demo/` | Terminal demo for a screen recording, live on the board or replayed from a CSV |
| `media/` | Recording of the live run on 2026-12-07, its final frame and a photo of the board |
| `data/` | Willow data attribution and a download script for the full dataset |
| `docs/EVIDENCE.md` | Each claim, the file it rests on, and the controls |

## Related work

Other groups have built real-time surface-code decoders, including Google's real-time decoding on Willow (software
on a workstation, d = 5, arXiv:2408.13687), the Helios union-find decoder on FPGA (arXiv:2301.08419), Micro Blossom
for matching on FPGA (arXiv:2502.14787) and Riverlane's Collision Clustering decoder on FPGA and ASIC
(arXiv:2309.05558). They report different quantities (per-round time, average over rounds, end-of-shot latency), at
different distances, on simulated or live data, so their numbers and the ones here are not directly comparable, and
this README does not rank them.

## How this work was done

AI agents designed the decoder, wrote the RTL generators, the testbenches and the scripts, and ran the simulations
and FPGA builds on a university compute cluster, under the author's direction. The board run used the author's
KV260, driven over a serial console by the same scripts. The numbers in this README were checked against the raw
logs when the repository was assembled. No human has reviewed the Verilog line by line. The evidence is the board run
against the simulation and the controls described in `docs/EVIDENCE.md`.

## License and citation

Apache License 2.0, see `LICENSE` and `NOTICE`. Copyright 2026 Marlon Moenius. The Willow-derived files
(`board/bench_vectors.txt.gz`, `accuracy/ler_refs.tsv`) are derived from Google Quantum AI's dataset under
CC-BY-4.0; see `data/README.md`. To cite this repository, use `CITATION.cff`.
