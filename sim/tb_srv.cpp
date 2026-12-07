// Verilator register server for the LS21 PL design (rtl/d1_pl.v, rtl/bd_top.v, rtl/core_a.v, rtl/core_b.v).
// board/bench_ls21.py --sim drives it exactly as it drives /dev/mem on the board, one AXI4-Lite access per register
// read or write. Model built by sim/build_sim.sh with --prefix Vpl --top-module d1_pl.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "Vpl.h"
#include "verilated.h"

double sc_time_stamp() { return 0; }

static Vpl* dut;
static unsigned long long cyc = 0;

static void tick() {
    dut->s_axi_aclk = 0;
    dut->eval();
    dut->s_axi_aclk = 1;
    dut->eval();
    cyc++;
}

static void hang() {
    printf("E hang\n");
    fflush(stdout);
    exit(2);
}

static unsigned write(unsigned addr, uint32_t data, unsigned strb) {
    dut->s_axi_awaddr = addr;
    dut->s_axi_wdata = data;
    dut->s_axi_wstrb = strb;
    dut->s_axi_awvalid = 1;
    dut->s_axi_wvalid = 1;
    dut->s_axi_bready = 0;
    int n = 0;
    for (;;) {
        dut->s_axi_aclk = 0;
        dut->eval();
        bool fire = dut->s_axi_awready && dut->s_axi_awvalid && dut->s_axi_wvalid;
        dut->s_axi_aclk = 1;
        dut->eval();
        cyc++;
        if (fire) break;
        if (++n > 64) hang();
    }
    dut->s_axi_awvalid = 0;
    dut->s_axi_wvalid = 0;
    dut->s_axi_bready = 1;
    n = 0;
    unsigned resp;
    for (;;) {
        dut->s_axi_aclk = 0;
        dut->eval();
        bool fire = dut->s_axi_bvalid;
        resp = dut->s_axi_bresp;
        dut->s_axi_aclk = 1;
        dut->eval();
        cyc++;
        if (fire) break;
        if (++n > 64) hang();
    }
    dut->s_axi_bready = 0;
    return resp;
}

static uint32_t read(unsigned addr) {
    dut->s_axi_araddr = addr;
    dut->s_axi_arvalid = 1;
    dut->s_axi_rready = 0;
    int n = 0;
    for (;;) {
        dut->s_axi_aclk = 0;
        dut->eval();
        bool fire = dut->s_axi_arready && dut->s_axi_arvalid;
        dut->s_axi_aclk = 1;
        dut->eval();
        cyc++;
        if (fire) break;
        if (++n > 64) hang();
    }
    dut->s_axi_arvalid = 0;
    dut->s_axi_rready = 1;
    n = 0;
    uint32_t data;
    for (;;) {
        dut->s_axi_aclk = 0;
        dut->eval();
        bool fire = dut->s_axi_rvalid;
        data = dut->s_axi_rdata;
        dut->s_axi_aclk = 1;
        dut->eval();
        cyc++;
        if (fire) break;
        if (++n > 64) hang();
    }
    dut->s_axi_rready = 0;
    return data;
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    dut = new Vpl;
    dut->s_axi_aresetn = 0;
    dut->s_axi_awvalid = dut->s_axi_wvalid = dut->s_axi_bready = 0;
    dut->s_axi_arvalid = dut->s_axi_rready = 0;
    dut->s_axi_awprot = dut->s_axi_arprot = 0;
    for (int i = 0; i < 8; i++) tick();
    dut->s_axi_aresetn = 1;
    for (int i = 0; i < 4; i++) tick();
    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        char op = line[0];
        unsigned long a = 0, b = 0;
        if (op == 'Q') break;
        int got = sscanf(line + 1, "%lx %lx", &a, &b);
        if (op == 'W' && got == 2) printf("B %u %llx\n", write(a, b, 0xF), cyc);
        else if (op == 'P' && got == 2) printf("B %u %llx\n", write(a, b, 0x3), cyc);
        else if (op == 'R' && got == 1) {
            uint32_t d = read(a);
            printf("D %x %llx\n", d, cyc);
        } else if (op == 'I' && got == 1) {
            for (unsigned long i = 0; i < a; i++) tick();
            printf("K %llx\n", cyc);
        } else {
            printf("E bad command\n");
            fflush(stdout);
            return 2;
        }
        fflush(stdout);
    }
    dut->final();
    delete dut;
    return 0;
}
