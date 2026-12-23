// Expands one instruction into bit-serial micro-ops, one per clock.
//
// Instruction word
//   [3:0] op   [7:4] fn   [15:8] d   [23:16] a   [31:24] b
//   [36:32] n-1 (operand bits)   [42:37] w-1 (accumulator bits)
//   [43] pred   [44] pred_inv   [45] cout   [46] write   [48:47] tag_ctl
//
// Operands are bit-sliced: bit i of an operand based at row a sits in row a+i.
// `ready` is high on the last micro-op, so instructions run back to back and
// switching between Boolean and arithmetic costs no cycle.
`include "imc_pkg.svh"
`default_nettype none
module sequencer (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         valid,
    output logic        ready,
    input  wire  [48:0] instr,
    // micro-op
    output logic        u_en,
    output logic [7:0]  u_a, u_b, u_d,
    output logic [4:0]  u_len,        // RANGE: rows - 1
    output logic [1:0]  u_sense,
    output logic [3:0]  u_fn,
    output logic        u_arith,
    output logic [1:0]  u_ci,
    output logic [1:0]  u_tag,
    output logic        u_we,
    output logic        u_pred, u_pred_inv
);
    logic [48:0] ir;
    logic        run;
    logic [5:0]  i;        // bit index inside a pass
    logic [4:0]  j;        // multiplier bit
    logic [1:0]  ph;       // MUL / MACC phase

    wire [3:0] op  = ir[3:0];
    wire [3:0] fn  = ir[7:4];
    wire [7:0] d   = ir[15:8];
    wire [7:0] a   = ir[23:16];
    wire [7:0] b   = ir[31:24];
    wire [4:0] n1  = ir[36:32];
    wire [5:0] w1  = ir[42:37];
    wire       cout = ir[45];

    wire [7:0] i8 = {2'b0, i};
    wire [7:0] j8 = {3'b0, j};
    wire [5:0] n6 = {1'b0, n1};
    wire       in_a = i <= n6;                  // operand A still has bits
    wire       last_n = i == n6;

    localparam logic [1:0] PH_FIRST = 2'd0, PH_CLR = 2'd1, PH_TAG = 2'd2, PH_ADD = 2'd3;

    logic last;
    always_comb begin
        u_en = run;
        u_a = a + i8; u_b = b + i8; u_d = d + i8; u_len = n1;
        u_sense = `SN_JOINT; u_fn = `FN_SUM; u_arith = 1'b0;
        u_ci = (i == 0) ? `CI_ZERO : `CI_LATCH;
        u_tag = `TG_HOLD; u_we = 1'b0; u_pred = ir[43]; u_pred_inv = ir[44];
        last = 1'b1;
        case (op)
            `OP_LOGIC: begin
                u_fn = fn; u_we = ir[46]; u_tag = ir[48:47];
                if (fn == `FN_A || fn == `FN_NOTA || fn == `FN_ANDN) u_sense = `SN_SPLIT;
                last = last_n;
            end
            `OP_RANGE: begin
                u_sense = `SN_RANGE; u_fn = fn; u_we = ir[46]; u_tag = ir[48:47];
            end
            `OP_ADD, `OP_SUB: if (in_a) begin
                u_arith = 1'b1; u_we = 1'b1;
                if (op == `OP_SUB) begin
                    u_sense = `SN_SPLIT;
                    if (i == 0) u_ci = `CI_ONE;
                end
                last = last_n && !cout;
            end else begin                      // carry-out becomes bit n
                u_fn = `FN_CARRY; u_we = 1'b1;
            end
            `OP_ACC: begin                      // D[w] += A[n], w >= n
                u_a = d + i8; u_b = a + i8; u_arith = 1'b1; u_we = 1'b1;
                if (!in_a) u_sense = `SN_AONLY;
                last = i == w1;
            end
            `OP_LTU: begin                      // A - B without writing; borrow -> tag
                u_sense = `SN_SPLIT; u_arith = 1'b1; u_fn = `FN_NCOUT;
                if (i == 0) u_ci = `CI_ONE;
                if (last_n) u_tag = `TG_LOAD;
                last = last_n;
            end
            `OP_EQ: begin
                u_fn = `FN_XNOR; u_tag = (i == 0) ? `TG_LOAD : `TG_AND;
                last = last_n;
            end
            `OP_MUL, `OP_MACC: begin
                u_pred = 1'b0; u_pred_inv = 1'b0;
                last = 1'b0;
                case (ph)
                    PH_FIRST: begin             // MUL: D[i] = A[i] & B[0]
                        u_b = b; u_fn = `FN_AND; u_we = 1'b1;
                    end
                    PH_CLR: begin               // MUL: D[n] = 0
                        u_fn = `FN_ZERO; u_we = 1'b1; last = n1 == 0;
                    end
                    PH_TAG: begin               // tag = B[j]
                        u_a = b + j8; u_sense = `SN_AONLY; u_fn = `FN_A; u_tag = `TG_LOAD;
                    end
                    default: begin              // D[j+i] += A[i] where tag
                        u_a = d + j8 + i8; u_d = d + j8 + i8; u_b = a + i8;
                        u_arith = 1'b1; u_we = 1'b1; u_pred = 1'b1;
                        if (!in_a) begin
                            if (op == `OP_MUL) begin
                                u_arith = 1'b0; u_fn = `FN_CTAG; u_pred = 1'b0;
                            end else u_sense = `SN_AONLY;
                        end
                        last = (j == n1) && pass_end;
                    end
                endcase
            end
            default: ;                          // NOP takes one cycle
        endcase
    end

    // MUL adds n bits and stores the carry; MACC ripples to the top of D.
    wire pass_end = (op == `OP_MUL) ? (i == n6 + 6'd1) : (i + {1'b0, j} == w1);

    assign ready = !run || last;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            run <= 1'b0; ir <= '0; i <= '0; j <= '0; ph <= '0;
        end else if (ready) begin
            run <= valid;
            i   <= '0;
            j   <= '0;
            if (valid) begin
                ir <= instr;
                ph <= (instr[3:0] == `OP_MACC) ? PH_TAG : PH_FIRST;
            end
        end else if (op == `OP_MUL || op == `OP_MACC) begin
            i <= i + 6'd1;
            case (ph)
                PH_FIRST: if (last_n) ph <= PH_CLR;
                PH_CLR:   begin ph <= PH_TAG; j <= 5'd1; i <= '0; end
                PH_TAG:   begin ph <= PH_ADD; i <= '0; end
                default:  if (pass_end) begin ph <= PH_TAG; j <= j + 5'd1; i <= '0; end
            endcase
        end else i <= i + 6'd1;
    end
endmodule
`default_nettype wire
