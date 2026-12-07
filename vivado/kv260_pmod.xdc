# The only top-level PL I/O of the bench design: four pins of the KV260 Pmod header J2 (debug strobes only; the
# bench does not use them).
#
# Pin source: AMD kria-vitis-platforms, branch xlnx_rel_v2023.1,
#   kv260/platforms/vivado/kv260_bist/xdc/pin.xdc, lines 53-65 ("Digilent PMOD pins", HDA11-HDA18:
#   PMOD_GPIO_tri_io[0..7] = H12 E10 D10 C11 B10 E12 D11 B11, LVCMOS33, SLEW SLOW, DRIVE 4).
#   (sha256 of that file as downloaded: 8b1577f286dc738f7c1341c5a80db06ba87636f2d3379cdaae0b1266a2d89dc2.)
# Cross-check: Vivado 2025.2 board files k26c/1.4/part0_pins.xml (som240_1_a17=H12, d20=E10, d21=D10, d22=C11)
#   and kv260_carrier/1.3/board.xml (LVCMOS33 on d20, d21, d22).
# Connector pin numbers 1-4 for H12, E10, D10, C11 are inferred from the index order and the Pmod I2S2 pinout.
#   No AMD file read here states the numbers: UNVERIFIED, check against the carrier schematic before wiring.

set_property -dict {PACKAGE_PIN H12 IOSTANDARD LVCMOS33 SLEW SLOW DRIVE 4} [get_ports {pmod[0]}]; # J2 pin 1: pulse0
set_property -dict {PACKAGE_PIN E10 IOSTANDARD LVCMOS33 SLEW SLOW DRIVE 4} [get_ports {pmod[1]}]; # J2 pin 2: pulse1
set_property -dict {PACKAGE_PIN D10 IOSTANDARD LVCMOS33 SLEW SLOW DRIVE 4} [get_ports {pmod[2]}]; # J2 pin 3: strobe
set_property -dict {PACKAGE_PIN C11 IOSTANDARD LVCMOS33 SLEW SLOW DRIVE 4} [get_ports {pmod[3]}]; # J2 pin 4: busy

# False path, stated: the four outputs are observed asynchronously by an oscilloscope or logic analyser. No external
# circuit samples them against a clock of this design, so there is no output setup or hold requirement. Each pin is
# driven by its own flip-flop in d1_pl; the skew between the pins is not constrained and is not reported as a result.
set_false_path -to [get_ports {pmod[*]}]
