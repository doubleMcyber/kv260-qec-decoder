#!/bin/bash
# Builds the Verilator register server for the LS21 PL design (the RTL of the shipped bitstream).
# usage: sim/build_sim.sh OUTDIR   ->  OUTDIR/obj/tb_srv      (run from any directory; needs Verilator 5, C++17)
set -eu
O=${1:?usage: build_sim.sh OUTDIR}; mkdir -p "$O"; O=$(cd "$O" && pwd)
R=$(cd "$(dirname "$0")/.." && pwd); L=$R/rtl
if command -v sha256sum >/dev/null; then (cd "$L" && sha256sum -c SHA256SUMS); else (cd "$L" && shasum -a 256 -c SHA256SUMS); fi
verilator --cc --exe --build -j 8 -O3 -Wno-fatal --output-split 4000 --output-split-cfuncs 400 \
  -MAKEFLAGS OPT_SLOW=-O0 -MAKEFLAGS OPT_FAST=-O2 --prefix Vpl --top-module d1_pl --Mdir "$O/obj" -CFLAGS -std=c++17 \
  "$L/core_a.v" "$L/core_b.v" "$L/bd_top.v" "$L/d1_pl.v" "$R/sim/tb_srv.cpp" -o tb_srv
