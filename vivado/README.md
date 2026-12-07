# Rebuilding the bitstream

Needs Vivado 2025.2 with the Kria KV260 board files, `bootgen` (comes with Vivado) and `dtc`. The build was not
rerun for this repository; the shipped `board/ls21.bit.bin` comes from the run described in `docs/EVIDENCE.md`.

`vivado_lat.tcl` builds a block design with the Zynq UltraScale+ PS, `pl_clk0` requested at 125 MHz, and the PL
block `d1_pl` (from `rtl/`) behind one PS master port at 0xA0000000. `kv260_pmod.xdc` holds the pin constraints.

From the repository root:

    XROOT=/path/to/Xilinx/2025.2 vivado -mode batch -source vivado/vivado_lat.tcl -tclargs 1 build_s1
    XROOT=/path/to/Xilinx/2025.2 vivado -mode batch -source vivado/vivado_lat.tcl -tclargs 2 build_s2 build_s1/proj/d1.xpr

Strategy 1 creates the project and runs synthesis and implementation with Vivado's default directives. On this
design it misses timing (worst setup slack about -0.4 ns). Strategy 2 reopens that project, reuses its synthesis and
runs a second implementation with `opt_design ExploreWithRemap`, `place_design ExtraTimingOpt`,
`phys_opt_design Explore` and `route_design NoTimingRelaxation`. The shipped bitstream came from strategy 2. Each run
limits Vivado to 4 threads.

The output folder gets the reports, `result.txt` (timing, utilization and port lines), and `d1.bit`, `d1.xsa`,
`d1.bit.bin` and `d1.dtbo`. The names come from the earlier design this script started from. Rename `d1.bit.bin` to
`ls21.bit.bin` to use it with `board/README.md`. Place and route results can differ between machines and Vivado
patch levels, so a rebuilt bitstream need not match the SHA-256 in `board/SHA256SUMS` byte for byte; check
`result.txt` for met timing and run the bench, which compares every latency with `board/expected_ls21.tsv`.
