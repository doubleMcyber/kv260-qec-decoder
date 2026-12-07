# Results

## board_2026-12-03

The KV260 run of 2026-12-03, copied unchanged from the board. The times of day in the logs come from the board's
clock, which was not set to network time; the dates in this repository come from the run records.

| File | What it is |
|---|---|
| `run_ls.log` | Loader log: bitstream SHA-256, `xmutil loadapp`, the `pl0` clock read from the kernel, then the bench. It also contains runs of two earlier designs (`ls15`, `ls16`) from the same session; they are not part of this repository. |
| `ls21_bench.log` | Output of `board/bench_ls21.py` for the 1,008 shots, ending in the PASS line |
| `ls21_results.csv` | One row per shot (columns below) |
| `ls21_control_inject.log`, `ls21_control_inject.csv` | The negative control: the same run with the expected frame of shot 500 flipped (`--inject 500`). Ends in FAIL with `mismatches=1`. |

Columns of the CSV files written by the bench:

| Column | Meaning |
|---|---|
| `n` | shot number in the vector file, 0 to 1,007 |
| `basis`, `r`, `shot` | Willow directory (basis X or Z, r rounds) and shot index in it |
| `NL`, `NLp` | detector layers in the shot (r + 1) and after padding to a multiple of 21 |
| `t` | position of the final real layer in its 21-layer period (1 to 21) |
| `expected` | reference frame bit (flipped for the injected shot in the control) |
| `frame` | frame bit returned by the PL |
| `latency_clocks`, `latency_us` | RESULT_LATENCY in PL clocks, and in µs at 124.998749 MHz |
| `expected_latency` | Verilator latency of the same shot, from `board/expected_ls21.tsv` |
| `windows` | decoding windows the PL reports for the shot (must be 2 × NLp / 21 − 1) |
| `overrun`, `error` | status flags |
| `ok` | 1 if frame, latency, windows, shot id and flags are all as expected |

## verilator_28000

`per_shot_all.csv`: the Verilator run of the same RTL on 28,000 shots (shots 0 to 999 of each of the 28 Willow
d = 7 directories), fed at 137 clocks per round. Columns: `basis`, `r`, `shot`, `t` (as above), `L` (latency in
clocks), `frame`, `expected` (reference frame). Mean 946.5 clocks, worst 4,330, frame equal to the reference on
every row. The run's summary reported 0 overruns; the overrun flag is not a column of this file. Shots 0 to 35 of
each directory are the 1,008 board shots, and their latencies here equal the board's on all 1,008.
