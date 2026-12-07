// Lead D1, gate D2. PL-only bench decoder: AXI4-Lite slave, shot buffer, pacer, bd_top, sequencer and latency
// capture. Hand-written. One clock (s_axi_aclk); synchronous active-high reset taken from s_axi_aresetn.
// LS21 W1 (2026-11-29), copy of rtl/d1/d1_pl.v: real layers keep CADENCE; after the final real layer is
// accepted, padding layers go one per clock, and a padding layer that closes a 21-layer period (it dispatches an
// A window) waits until bd_top.ready (A core idle, B queue empty). Padding layers are fed as zero words
// (they carry no detectors). VERSION 0xD1F00001. RESULT_DELAY (default 0) delays the window outputs by that many
// clocks; it exists only for the latency harness control and is 0 in the build.
//
// Register map (32-bit, byte offsets; writes need WSTRB = 4'hF, otherwise SLVERR and no effect):
//   0x000 CTRL           W   bit 0 start shot, bit 1 soft reset (wins over start)
//   0x004 STATUS         R   bit 0 busy, bit 1 done, bit 2 overrun, bit 3 error
//   0x008 NLAYERS        RW  NL', a multiple of 21 from 21 to 252
//   0x00C FINAL_IDX      RW  index of the final real layer (raises the strobe); must be < NLAYERS
//   0x010 SHOT_ID        RW  echoed in RESULT_SHOT
//   0x014 CADENCE        RW  clocks per real layer, default 137, minimum 4
//   0x018 PULSE_WIDTH    RW  clocks, default 125 (0 behaves as 1)
//   0x01C BASIS          RW  bit 0: 0 = Z observable, 1 = X observable
//   0x020 RESULT_FRAME   R   bit 0
//   0x024 RESULT_LATENCY R   clocks from the strobe rise to the pulse rise (0 if no pulse)
//   0x028 RESULT_WINDOWS R   window outputs seen in this shot
//   0x02C RESULT_SHOT    R   SHOT_ID of the last finished shot
//   0x030 VERSION        R   0xD1F00001
//   0x1000 + 8 i         W   LAYER_LO[i], bits 31:0 of word i, i = 0..255 (ignored while busy; reads return 0)
//   0x1004 + 8 i         W   LAYER_HI[i], bits 47:32 of word i
// Configuration is latched at start. A start while busy is ignored. A start with a bad NLAYERS, FINAL_IDX or
// CADENCE sets error and done and runs nothing. done rises when the result pulse falls, or at an overrun.
`default_nettype none
module d1_pl #(parameter RESULT_DELAY = 0) (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 s_axi_aclk CLK" *)
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF s_axi, ASSOCIATED_RESET s_axi_aresetn" *)
    input  wire        s_axi_aclk,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 s_axi_aresetn RST" *)
    (* X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    input  wire        s_axi_aresetn,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWADDR" *)
    (* X_INTERFACE_PARAMETER = "PROTOCOL AXI4LITE, DATA_WIDTH 32, ADDR_WIDTH 13" *)
    input  wire [12:0] s_axi_awaddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWPROT" *)
    input  wire [2:0]  s_axi_awprot,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWVALID" *)
    input  wire        s_axi_awvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWREADY" *)
    output reg         s_axi_awready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WDATA" *)
    input  wire [31:0] s_axi_wdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WSTRB" *)
    input  wire [3:0]  s_axi_wstrb,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WVALID" *)
    input  wire        s_axi_wvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WREADY" *)
    output wire        s_axi_wready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BRESP" *)
    output reg  [1:0]  s_axi_bresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BVALID" *)
    output reg         s_axi_bvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BREADY" *)
    input  wire        s_axi_bready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARADDR" *)
    input  wire [12:0] s_axi_araddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARPROT" *)
    input  wire [2:0]  s_axi_arprot,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARVALID" *)
    input  wire        s_axi_arvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARREADY" *)
    output reg         s_axi_arready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RDATA" *)
    output reg  [31:0] s_axi_rdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RRESP" *)
    output wire [1:0]  s_axi_rresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RVALID" *)
    output reg         s_axi_rvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RREADY" *)
    input  wire        s_axi_rready,
    output wire [3:0]  pmod            // {busy, strobe, pulse1, pulse0}, each a flip-flop output
);
    localparam [31:0] VERSION = 32'hD1F00001;

    reg rst = 1'b1;
    always @(posedge s_axi_aclk) rst <= !s_axi_aresetn;

    // ---------------- AXI4-Lite handshakes (every output is registered) ----------------
    // The write address and data are taken together; awready doubles as wready.
    assign s_axi_wready = s_axi_awready;
    assign s_axi_rresp = 2'b00;
    wire wr_fire = s_axi_awready && s_axi_awvalid && s_axi_wvalid;
    wire rd_fire = s_axi_arready && s_axi_arvalid;
    always @(posedge s_axi_aclk) begin
        if (rst) begin
            s_axi_awready <= 0;
            s_axi_bvalid <= 0;
            s_axi_bresp <= 0;
            s_axi_arready <= 0;
            s_axi_rvalid <= 0;
        end else begin
            s_axi_awready <= !s_axi_awready && s_axi_awvalid && s_axi_wvalid && !s_axi_bvalid;
            if (wr_fire) begin
                s_axi_bvalid <= 1;
                s_axi_bresp <= s_axi_wstrb == 4'hF ? 2'b00 : 2'b10;
            end else if (s_axi_bready) s_axi_bvalid <= 0;
            s_axi_arready <= !s_axi_arready && s_axi_arvalid && !s_axi_rvalid;
            if (rd_fire) s_axi_rvalid <= 1;
            else if (s_axi_rready) s_axi_rvalid <= 0;
        end
    end

    wire wr_ok = wr_fire && s_axi_wstrb == 4'hF;
    wire wr_reg = wr_ok && s_axi_awaddr[12:6] == 7'd0;
    wire [3:0] wr_index = s_axi_awaddr[5:2];
    wire soft_reset = wr_reg && wr_index == 4'd0 && s_axi_wdata[1];
    wire start_request = wr_reg && wr_index == 4'd0 && s_axi_wdata[0] && !s_axi_wdata[1];

    // ---------------- configuration ----------------
    reg [31:0] cfg_nlayers, cfg_final, cfg_shot, cfg_cadence, cfg_pulse;
    reg cfg_basis;
    always @(posedge s_axi_aclk) begin
        if (rst) begin
            cfg_nlayers <= 32'd21;
            cfg_final <= 32'd20;
            cfg_shot <= 0;
            cfg_cadence <= 32'd137;
            cfg_pulse <= 32'd125;
            cfg_basis <= 0;
        end else if (wr_reg) begin
            case (wr_index)
                4'd2: cfg_nlayers <= s_axi_wdata;
                4'd3: cfg_final <= s_axi_wdata;
                4'd4: cfg_shot <= s_axi_wdata;
                4'd5: cfg_cadence <= s_axi_wdata;
                4'd6: cfg_pulse <= s_axi_wdata;
                4'd7: cfg_basis <= s_axi_wdata[0];
                default: ;
            endcase
        end
    end

    reg nlayers_ok;
    always @* begin
        case (cfg_nlayers)
            32'd21, 32'd42, 32'd63, 32'd84, 32'd105, 32'd126,
            32'd147, 32'd168, 32'd189, 32'd210, 32'd231, 32'd252: nlayers_ok = 1;
            default: nlayers_ok = 0;
        endcase
    end
    wire config_ok = nlayers_ok && cfg_final < cfg_nlayers && cfg_cadence >= 32'd4;

    // ---------------- shot state ----------------
    reg busy, done, overrun, error;
    reg pacing, pulsing, strobe, pulse0, pulse1;
    reg layer_valid /*verilator public_flat_rd*/;
    reg bd_rst = 1'b1;
    reg [7:0] shot_nlayers, shot_final, idx;
    reg fast;                            // the final real layer has been accepted: padding one per clock
    reg [4:0] pos;                       // idx mod 21
    wire bd_ready;
    reg shot_basis;
    reg [31:0] shot_id, shot_cadence, shot_pulse;
    reg [31:0] timer, pulse_count, counter, strobe_time;
    reg frame, parity;
    reg [31:0] result_latency, result_windows, result_shot;

    wire start = start_request && !busy && config_ok;
    wire bad_start = start_request && !busy && !config_ok;

    // ---------------- shot buffer, 256 x 48 ----------------
    (* ram_style = "block" *) reg [31:0] buffer_lo [0:255];
    (* ram_style = "block" *) reg [15:0] buffer_hi [0:255];
    wire wr_buffer = wr_ok && s_axi_awaddr[12:11] == 2'b10 && !busy;
    wire [7:0] wr_word = s_axi_awaddr[10:3];
    reg [31:0] read_lo;
    reg [15:0] read_hi;
    reg [47:0] layer_q;                  // output register: the block RAM does not feed the core inputs directly
    always @(posedge s_axi_aclk) begin
        if (wr_buffer && !s_axi_awaddr[2]) buffer_lo[wr_word] <= s_axi_wdata;
        read_lo <= buffer_lo[idx];
    end
    always @(posedge s_axi_aclk) begin
        if (wr_buffer && s_axi_awaddr[2]) buffer_hi[wr_word] <= s_axi_wdata[15:0];
        read_hi <= buffer_hi[idx];
    end
    always @(posedge s_axi_aclk) layer_q <= {read_hi, read_lo};

    // ---------------- decoder ----------------
    wire bd_overrun;
    wire bd_out_valid /*verilator public_flat_rd*/;
    wire [31:0] bd_out_index /*verilator public_flat_rd*/;
    wire bd_out_parity /*verilator public_flat_rd*/;
    wire bd_out_final /*verilator public_flat_rd*/;
    wire raw_valid, raw_parity, raw_final;
    wire [31:0] raw_index;
    always @(posedge s_axi_aclk) bd_rst <= rst || soft_reset || start;
    bd_top bd (
        .clk(s_axi_aclk), .rst(bd_rst), .layer_valid(layer_valid), .layer(idx > shot_final ? 48'd0 : layer_q),
        .nlp(shot_nlayers), .basis(shot_basis),
        .overrun(bd_overrun), .out_valid(raw_valid), .out_index(raw_index),
        .out_parity(raw_parity), .out_final(raw_final), .ready(bd_ready)
    );
    generate
        if (RESULT_DELAY == 0) begin : no_delay
            assign {bd_out_valid, bd_out_index, bd_out_parity, bd_out_final} = {raw_valid, raw_index, raw_parity, raw_final};
        end else begin : result_delay
            reg [34:0] pipe [0:RESULT_DELAY-1];
            integer j;
            always @(posedge s_axi_aclk) begin
                pipe[0] <= {raw_valid, raw_index, raw_parity, raw_final};
                for (j = 1; j < RESULT_DELAY; j = j + 1) pipe[j] <= pipe[j-1];
            end
            assign {bd_out_valid, bd_out_index, bd_out_parity, bd_out_final} = pipe[RESULT_DELAY-1];
        end
    endgenerate

    // ---------------- pacer, sequencer, capture ----------------
    wire fast_now = fast || (layer_valid && idx == shot_final);
    wire [4:0] next_pos = layer_valid ? (pos == 5'd20 ? 5'd0 : pos + 1'b1) : pos;   // position of the next layer
    always @(posedge s_axi_aclk) begin
        if (rst) counter <= 0;
        else counter <= counter + 1'b1;
    end

    always @(posedge s_axi_aclk) begin
        layer_valid <= 0;
        if (rst || soft_reset) begin
            busy <= 0; done <= 0; overrun <= 0; error <= 0;
            pacing <= 0; pulsing <= 0; strobe <= 0; pulse0 <= 0; pulse1 <= 0;
            idx <= 0; frame <= 0; parity <= 0;
            result_latency <= 0; result_windows <= 0; result_shot <= 0;
            if (rst) begin
                shot_nlayers <= 8'd21; shot_final <= 8'd20; shot_basis <= 0;
                shot_id <= 0; shot_cadence <= 32'd137; shot_pulse <= 32'd125;
            end
        end else if (start || bad_start) begin
            busy <= start; done <= bad_start; overrun <= 0; error <= bad_start;
            pacing <= start; pulsing <= 0; strobe <= 0; pulse0 <= 0; pulse1 <= 0;
            idx <= 0; timer <= 32'd3; frame <= 0; parity <= 0; fast <= 0; pos <= 0;
            result_latency <= 0; result_windows <= 0;
            if (bad_start) result_shot <= cfg_shot;
            else begin
                shot_nlayers <= cfg_nlayers[7:0]; shot_final <= cfg_final[7:0]; shot_basis <= cfg_basis;
                shot_id <= cfg_shot; shot_cadence <= cfg_cadence; shot_pulse <= cfg_pulse;
            end
        end else if (busy) begin
            if (pacing) begin
                if (fast_now) begin
                    // Padding: one layer per clock; a layer closing a period waits for bd_top.ready.
                    if (next_pos != 5'd20 || bd_ready) layer_valid <= 1;
                end else if (timer == 0) begin
                    layer_valid <= 1;
                    timer <= shot_cadence - 1'b1;
                end else timer <= timer - 1'b1;
            end
            if (layer_valid) begin
                idx <= idx + 1'b1;
                pos <= next_pos;
                if (idx == shot_final) begin
                    strobe <= 1;
                    strobe_time <= counter;
                    fast <= 1;
                end
                if (idx == shot_nlayers - 1'b1) begin
                    pacing <= 0;
                    layer_valid <= 0;
                end
            end
            if (pulsing) begin
                if (pulse_count == 0) begin
                    pulsing <= 0; pulse0 <= 0; pulse1 <= 0;
                    busy <= 0; done <= 1; result_shot <= shot_id;
                end else pulse_count <= pulse_count - 1'b1;
            end else if (!bd_rst) begin
                if (bd_overrun) begin
                    overrun <= 1; busy <= 0; done <= 1; result_shot <= shot_id;
                    pacing <= 0; layer_valid <= 0; strobe <= 0;
                end else if (bd_out_valid) begin
                    result_windows <= result_windows + 1'b1;
                    parity <= parity ^ bd_out_parity;
                    if (bd_out_final) begin
                        frame <= parity ^ bd_out_parity;
                        pulse0 <= !(parity ^ bd_out_parity);
                        pulse1 <= parity ^ bd_out_parity;
                        pulsing <= 1;
                        pulse_count <= shot_pulse == 0 ? 32'd0 : shot_pulse - 1'b1;
                        strobe <= 0;
                        result_latency <= counter - strobe_time;
                    end
                end
            end
        end
    end

    assign pmod = {busy, strobe, pulse1, pulse0};

    // ---------------- register reads ----------------
    reg [31:0] read_value;
    always @* begin
        read_value = 32'd0;
        if (s_axi_araddr[12:6] == 7'd0) begin
            case (s_axi_araddr[5:2])
                4'd1: read_value = {28'd0, error, overrun, done, busy};
                4'd2: read_value = cfg_nlayers;
                4'd3: read_value = cfg_final;
                4'd4: read_value = cfg_shot;
                4'd5: read_value = cfg_cadence;
                4'd6: read_value = cfg_pulse;
                4'd7: read_value = {31'd0, cfg_basis};
                4'd8: read_value = {31'd0, frame};
                4'd9: read_value = result_latency;
                4'd10: read_value = result_windows;
                4'd11: read_value = result_shot;
                4'd12: read_value = VERSION;
                default: read_value = 32'd0;
            endcase
        end
    end
    always @(posedge s_axi_aclk) if (rd_fire) s_axi_rdata <= read_value;
endmodule
`default_nettype wire
