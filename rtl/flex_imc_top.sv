// Reconfigurable in-memory computing array: 256 rows x COLS columns.
//
// Host port: row read/write, only while `idle`. Read data is registered.
// Instruction port: valid/ready, see sequencer.sv for the encoding.
`include "imc_pkg.svh"
`default_nettype none
module flex_imc_top #(
    parameter int COLS = 64
) (
    input  wire              clk,
    input  wire              rst_n,
    input  wire              valid,
    output logic             ready,
    input  wire  [48:0]      instr,
    output logic             idle,
    input  wire              host_we,
    input  wire              host_re,
    input  wire  [7:0]       host_addr,
    input  wire  [COLS-1:0]  host_wdata,
    output logic [COLS-1:0]  host_rdata,
    output logic [COLS-1:0]  tag,
    // activity counters, for energy accounting
    output logic [31:0]      cnt_logic,
    output logic [31:0]      cnt_arith
);
    localparam int ROWS = 256;
    wire        u_en, u_arith, u_we, u_pred, u_pred_inv;
    wire [7:0]  u_a, u_b, u_d;
    wire [4:0]  u_len;
    wire [1:0]  u_sense, u_ci, u_tag;
    wire [3:0]  u_fn;

    sequencer u_seq (.*);
    assign idle = !u_en;

    // Row decoders: one per read port, plus a range decoder for wide Booleans.
    logic [ROWS-1:0] rwl, rwlb;
    always_comb begin
        rwl  = '0;
        rwlb = '0;
        if (u_en) case (u_sense)
            `SN_RANGE: for (int r = 0; r < ROWS; r++)
                if (8'(r) >= u_a && 9'(r) <= {1'b0, u_a} + {4'b0, u_len}) begin
                    rwl[r] = 1'b1; rwlb[r] = 1'b1;
                end
            `SN_JOINT: begin
                rwl[u_a]  = 1'b1; rwl[u_b]  = 1'b1;
                rwlb[u_a] = 1'b1; rwlb[u_b] = 1'b1;
            end
            `SN_SPLIT: begin rwl[u_a] = 1'b1; rwlb[u_b] = 1'b1; end
            default:   rwl[u_a] = 1'b1;
        endcase
        else if (host_re) rwl[host_addr] = 1'b1;
    end

    wire [COLS-1:0] rbl, rblb, result, wmask;
    bitcell_array #(.ROWS(ROWS), .COLS(COLS)) u_array (
        .clk, .rwl, .rwlb, .rbl, .rblb,
        .we   (u_en ? u_we   : host_we),
        .waddr(u_en ? u_d    : host_addr),
        .wmask(u_en ? wmask  : {COLS{1'b1}}),
        .wdata(u_en ? result : host_wdata));

    wire split = u_sense == `SN_SPLIT || u_sense == `SN_AONLY;
    column_peripheral u_col [COLS-1:0] (
        .clk, .rst_n, .en(u_en), .rbl, .rblb, .split, .fn(u_fn), .arith(u_arith),
        .ci_sel(u_ci), .tag_ctl(u_tag), .pred(u_pred), .pred_inv(u_pred_inv),
        .result, .wmask, .tag);

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            cnt_logic <= '0; cnt_arith <= '0; host_rdata <= '0;
        end else begin
            if (u_en && u_arith)  cnt_arith <= cnt_arith + 32'd1;
            if (u_en && !u_arith) cnt_logic <= cnt_logic + 32'd1;
            if (host_re && idle)  host_rdata <= ~rbl;
        end
    end
endmodule
`default_nettype wire
