# Running the bench on a KV260

Files in this folder:

| File | What it is |
|---|---|
| `ls21.bit.bin` | The bitstream (SHA-256 in `SHA256SUMS`: 4861758a...9882). Built from `rtl/` by `vivado/vivado_lat.tcl`, strategy 2. |
| `ls21.dtso` | Device-tree overlay: loads the bitstream and sets `pl_clk0` to 1,499.985 MHz / 12 = 124.998749 MHz |
| `shell.json` | Shell description for `xmutil` |
| `bench_ls21.py` | The bench, Python 3 standard library only. On the board it uses `/dev/mem`; with `--sim` it drives the Verilator model instead. |
| `bench_vectors.txt.gz` | The 1,008 Willow d = 7 test shots (see `data/README.md`) |
| `expected_ls21.tsv` | Per shot, the Verilator latency and frame of the same RTL. On these shots: mean 949.0 clk (7.592 µs), median 869.5 clk, p99 2,108 clk, worst 2,573 clk (20.584 µs). |

## Setup

A KV260 with the stock Ubuntu 22.04 image for Kria, logged in as the default user. `dtc` and `xmutil` come with the
image. Copy this repository to the board, for example as `~/kv260-qec-decoder` (with `git clone`, `scp -r` from
another machine, or a USB stick).

## Load the bitstream

On the board, from the repository folder:

    cd ~/kv260-qec-decoder/board
    sha256sum -c SHA256SUMS
    dtc -@ -I dts -O dtb -o ls21.dtbo ls21.dtso
    sudo mkdir -p /lib/firmware/xilinx/ls21
    sudo cp ls21.bit.bin ls21.dtbo shell.json /lib/firmware/xilinx/ls21/
    sudo xmutil unloadapp
    sudo xmutil loadapp ls21
    sudo grep -E 'pl0' /sys/kernel/debug/clk/clk_summary

The last line must show `pl0_ref` at about 125 MHz (the 2026-12-03 run read 124999999 Hz; the true rate is
124.998749 MHz). If it shows more than 125000000, stop: the design is not timed for a faster clock. Run the bench only
after `loadapp` has succeeded; reading a PL address with no bitstream loaded can hang the board. If `xmutil` is
missing, use `sudo fpgautil -b /lib/firmware/xilinx/ls21/ls21.bit.bin -o /lib/firmware/xilinx/ls21/ls21.dtbo`
instead of the two `xmutil` lines.

## Run

    sudo python3 bench_ls21.py bench_vectors.txt.gz --afi-fs 128 --out results_ls21.csv | tee bench_ls21.log

`--afi-fs 128` sets the processor's PL master port to 128 bits, as in the recorded run. The run takes about 1.2 s.
The last line must read

    LS21 shots=1008/1008 mismatches=0 overruns=0 errors=0 bad_window_or_id=0 timeouts=0 latency_differs=0 mean=949.0 median=869.5 p99=2108 worst=2573 clk mean_us=7.592 worst_us=20.584 wall=... s -> PASS

PASS needs all 1,008 shots run, every frame equal to the reference, every latency equal to `expected_ls21.tsv`, and
no overrun, error flag, bad window count or shot id, or timeout.

The negative control flips the expected frame of one shot and must end in FAIL with `mismatches=1`:

    sudo python3 bench_ls21.py bench_vectors.txt.gz --afi-fs 128 --inject 500 --out control_inject.csv | tee control_inject.log

The register map is at the top of `rtl/d1_pl.v`. The VERSION register reads 0xD1F00001. An earlier design with the
same register map reads the same value; if it is loaded by mistake, the run ends in FAIL with almost every latency
different (its latencies are about 7,000 clocks).

## Accuracy

Copy `results_ls21.csv` back to a computer with this repository and run

    python3 accuracy/ler.py results_ls21.csv

It counts logical failures of the board frames against Google's recorded observable, next to PyMatching and
correlated PyMatching on the same shots.
