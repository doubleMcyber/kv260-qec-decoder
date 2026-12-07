# Vivado 2025.2 build of the LS21 design for the KV260 (part xck26-sfvc784-2LV-c): the PL block d1_pl (two decoder
# cores) behind the Zynq UltraScale+ PS, pl_clk0 requested at 125 MHz (8.000 ns), one PS master port at 0xA0000000.
# The shipped bitstream came from strategy 2 (see docs/EVIDENCE.md). Paths are relative to the repository root.
#
# usage: XROOT=<.../Xilinx/2025.2> vivado -mode batch -source vivado/vivado_lat.tcl -tclargs STRATEGY OUTDIR [XPR]
#   STRATEGY 1: new project, Vivado default synthesis and implementation (run impl_1).
#   STRATEGY 2: reopen the strategy-1 project XPR (its synthesis is reused) and run impl_2 with opt_design
#               ExploreWithRemap, place_design ExtraTimingOpt, phys_opt_design Explore,
#               route_design NoTimingRelaxation.
# OUTDIR gets: reports, d1.bit, d1.xsa, d1.bit.bin, d1.dtbo and result.txt (the RESULT lines).

lassign $argv strategy outdir xpr
set cores rtl
if {$strategy ni {1 2}} { puts "ERROR STRATEGY must be 1 or 2"; exit 2 }
set out [file normalize $outdir]; file mkdir $out
set root [file normalize [file join [file dirname [info script]] ..]]
set result [open $out/result.txt w]
proc result {line} { global result; puts "RESULT $line"; puts $result "RESULT $line"; flush $result }
set_param general.maxThreads 4
set_param board.repoPaths [list $::env(XROOT)/data/xhub/boards/XilinxBoardStore/boards/Xilinx]
# Runs are separate Vivado processes, so the thread limit is repeated in a pre-step hook.
set hook $out/threads.tcl
set fh [open $hook w]; puts $fh "set_param general.maxThreads 4"; close $fh

if {$strategy == 1} {
    create_project d1 $out/proj -part xck26-sfvc784-2LV-c -force
    set board none
    set bp [lindex [lsort -dictionary [get_board_parts -quiet *:kv260_som:part0:*]] end]
    set carrier none
    if {$bp ne ""} {
        set_property board_part $bp [current_project]
        set board $bp
        set conn {som240_1_connector xilinx.com:kv260_carrier:som240_1_connector:1.3}
        if {[catch {set_property board_connections $conn [current_project]} msg]} {
            puts "NOTE carrier connection not set: $msg"
        } else { set carrier kv260_carrier:1.3 }
    }
    add_files -norecurse [list $root/$cores/core_a.v $root/$cores/core_b.v $root/rtl/bd_top.v $root/rtl/d1_pl.v]
    add_files -fileset constrs_1 -norecurse $root/vivado/kv260_pmod.xdc
    update_compile_order -fileset sources_1

    create_bd_design d1
    set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:zynq_ultra_ps_e ps]
    if {$board ne "none"} {
        apply_bd_automation -rule xilinx.com:bd_rule:zynq_ultra_ps_e -config {apply_board_preset "1"} $ps
    }
    # M_AXI_GP0 is M_AXI_HPM0_FPD. Its data width stays at the preset value (the board's reset default).
    set_property -dict [list CONFIG.PSU__USE__M_AXI_GP0 {1} CONFIG.PSU__USE__M_AXI_GP1 {0} \
        CONFIG.PSU__USE__M_AXI_GP2 {0} CONFIG.PSU__FPGA_PL0_ENABLE {1} \
        CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ {125}] $ps
    create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset rst0
    set ic [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect ic]
    set_property CONFIG.NUM_MI {1} $ic
    create_bd_cell -type module -reference d1_pl d1_pl_0
    connect_bd_intf_net [get_bd_intf_pins ps/M_AXI_HPM0_FPD] [get_bd_intf_pins ic/S00_AXI]
    connect_bd_intf_net [get_bd_intf_pins ic/M00_AXI] [get_bd_intf_pins d1_pl_0/s_axi]
    connect_bd_net [get_bd_pins ps/pl_clk0] [get_bd_pins ps/maxihpm0_fpd_aclk] \
        [get_bd_pins rst0/slowest_sync_clk] [get_bd_pins ic/ACLK] [get_bd_pins ic/S00_ACLK] \
        [get_bd_pins ic/M00_ACLK] [get_bd_pins d1_pl_0/s_axi_aclk]
    connect_bd_net [get_bd_pins ps/pl_resetn0] [get_bd_pins rst0/ext_reset_in]
    connect_bd_net [get_bd_pins rst0/peripheral_aresetn] [get_bd_pins ic/ARESETN] \
        [get_bd_pins ic/S00_ARESETN] [get_bd_pins ic/M00_ARESETN] [get_bd_pins d1_pl_0/s_axi_aresetn]
    create_bd_port -dir O -from 3 -to 0 pmod
    connect_bd_net [get_bd_ports pmod] [get_bd_pins d1_pl_0/pmod]
    assign_bd_address -offset 0xA0000000 -range 8K \
        -target_address_space [get_bd_addr_spaces ps/Data] \
        [get_bd_addr_segs -of_objects [get_bd_intf_pins d1_pl_0/s_axi]]
    validate_bd_design
    save_bd_design
    foreach seg [get_bd_addr_segs -of_objects [get_bd_addr_spaces ps/Data]] {
        result "address seg=$seg offset=[get_property OFFSET $seg] range=[get_property RANGE $seg]"
    }
    result "ps board_part=$board carrier=$carrier\
        pl0_requested_MHz=[get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ $ps]\
        pl0_actual_MHz=[get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__ACT_FREQMHZ $ps]\
        hpm0_data_width=[get_property CONFIG.PSU__MAXIGP0__DATA_WIDTH $ps]"
    write_bd_tcl -force $out/d1_bd.tcl

    set bd [get_files d1.bd]
    set_property synth_checkpoint_mode None $bd
    generate_target all $bd
    add_files -norecurse [make_wrapper -files $bd -top]
    set_property top d1_wrapper [current_fileset]
    update_compile_order -fileset sources_1

    set_property STEPS.SYNTH_DESIGN.TCL.PRE $hook [get_runs synth_1]
    set_property STEPS.OPT_DESIGN.TCL.PRE $hook [get_runs impl_1]
    launch_runs synth_1
    wait_on_run synth_1
    result "synth status=\"[get_property STATUS [get_runs synth_1]]\"\
        elapsed=[get_property STATS.ELAPSED [get_runs synth_1]]"
    if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { puts "ERROR synthesis failed"; exit 1 }
    set run impl_1
} else {
    open_project $xpr
    set run impl_2
    create_run $run -parent_run synth_1 -flow [get_property FLOW [get_runs impl_1]]
    set r [get_runs $run]
    set_property STEPS.OPT_DESIGN.TCL.PRE $hook $r
    set_property STEPS.OPT_DESIGN.ARGS.DIRECTIVE ExploreWithRemap $r
    set_property STEPS.PLACE_DESIGN.ARGS.DIRECTIVE ExtraTimingOpt $r
    set_property STEPS.PHYS_OPT_DESIGN.IS_ENABLED true $r
    set_property STEPS.PHYS_OPT_DESIGN.ARGS.DIRECTIVE Explore $r
    set_property STEPS.ROUTE_DESIGN.ARGS.DIRECTIVE NoTimingRelaxation $r
}

set r [get_runs $run]
launch_runs $r -to_step write_bitstream
wait_on_run $r
set status [get_property STATUS $r]
result "impl strategy=$strategy run=$run status=\"$status\" elapsed=[get_property STATS.ELAPSED $r]"
result "directives opt=[get_property STEPS.OPT_DESIGN.ARGS.DIRECTIVE $r]\
    place=[get_property STEPS.PLACE_DESIGN.ARGS.DIRECTIVE $r]\
    phys_opt=[get_property STEPS.PHYS_OPT_DESIGN.IS_ENABLED $r]/[get_property STEPS.PHYS_OPT_DESIGN.ARGS.DIRECTIVE $r]\
    route=[get_property STEPS.ROUTE_DESIGN.ARGS.DIRECTIVE $r]"
if {[get_property PROGRESS $r] ne "100%"} { puts "ERROR implementation did not finish: $status"; exit 1 }
result "timing strategy=$strategy WNS=[get_property STATS.WNS $r] TNS=[get_property STATS.TNS $r]\
    WHS=[get_property STATS.WHS $r] THS=[get_property STATS.THS $r] TPWS=[get_property STATS.TPWS $r]"

open_run $run
report_timing_summary -delay_type min_max -report_unconstrained -file $out/timing_summary.rpt
report_timing -delay_type max -max_paths 10 -sort_by group -file $out/timing_setup_paths.rpt
report_utilization -file $out/utilisation.rpt
report_utilization -hierarchical -hierarchical_depth 4 -file $out/utilisation_hier.rpt
check_timing -verbose -file $out/check_timing.rpt
report_clocks -file $out/clocks.rpt
report_io -file $out/io.rpt
report_exceptions -file $out/exceptions.rpt
report_route_status -file $out/route_status.rpt
report_drc -file $out/drc.rpt
foreach c [get_clocks] { result "clock name=$c period_ns=[get_property PERIOD $c]" }
set setup [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set hold [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
result "paths strategy=$strategy worst_setup=$setup worst_hold=$hold"
set u [report_utilization -return_string]
set line "utilisation strategy=$strategy"
foreach {key pat} {LUT {CLB LUTs} REG {CLB Registers} LUTRAM {LUT as Memory} CARRY8 {CARRY8} BRAM {Block RAM Tile}} {
    if {[regexp "\\|\\s*$pat\\*?\\s*\\|\\s*(\[0-9.\]+)\\s*\\|(?:\[^|\]*\\|){2,3}\\s*(\[<0-9.\]+)\\s*\\|" $u -> n pc]} {
        append line " $key=$n ($pc%)"
    } else { append line " $key=see_report" }
}
result $line
foreach p [lsort [get_ports]] {
    result "port name=$p dir=[get_property DIRECTION $p] pin=[get_property PACKAGE_PIN $p]\
        iostandard=[get_property IOSTANDARD $p]"
}
close_design

set bit [file join [get_property DIRECTORY $r] d1_wrapper.bit]
if {![file exists $bit]} { puts "ERROR no bitstream at $bit"; exit 1 }
file copy -force $bit $out/d1.bit
current_run -implementation $r
if {[catch {write_hw_platform -fixed -include_bit -force -file $out/d1.xsa} msg]} {
    result "xsa FAILED: $msg"
}
set fh [open $out/d1.bif w]; puts $fh "all:\n{\n  $out/d1.bit\n}"; close $fh
catch {exec bootgen -arch zynqmp -process_bitstream bin -image $out/d1.bif -w 2>@1} msg
puts $msg
if {[catch {exec dtc -@ -I dts -O dtb -o $out/d1.dtbo $root/board/ls21.dtso 2>@1} msg]} { puts "NOTE dtc: $msg" }
foreach f {d1.bit d1.xsa d1.bit.bin d1.dtbo} {
    result "file $f [expr {[file exists $out/$f] ? "bytes=[file size $out/$f]" : "MISSING"}]"
}
result "done strategy=$strategy"
close $result
