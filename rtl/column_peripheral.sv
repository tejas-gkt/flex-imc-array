// One column's reconfigurable peripheral: result mux, full adder, carry and tag.
//
// The same two sense outputs feed Boolean and arithmetic modes:
//   joint sensing: propagate = ~(rbl | rblb) = A ^ B     generate = rblb = A & B
//   split sensing: propagate = rbl ^ rblb    = A ^ ~B    generate = ~(rbl | rblb) = A & ~B
// so addition uses joint sensing, and subtraction (A + ~B + 1) uses split
// sensing with no separate inversion pass.
`include "imc_pkg.svh"
`default_nettype none
module column_peripheral (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        en,          // a micro-op is executing
    input  wire        rbl,
    input  wire        rblb,
    input  wire        split,
    input  wire  [3:0] fn,
    input  wire        arith,       // update the carry latch
    input  wire  [1:0] ci_sel,
    input  wire  [1:0] tag_ctl,
    input  wire        pred,        // write only where tag != pred_inv
    input  wire        pred_inv,
    output logic       result,
    output logic       wmask,
    output logic       tag
);
    logic carry, p, g, cin, cout;

    always_comb begin
        // Operand isolation: the adder sees constants in Boolean modes.
        p    = arith & (split ? (rbl ^ rblb) : ~(rbl | rblb));
        g    = arith & (split ? ~(rbl | rblb) : rblb);
        cin  = (ci_sel == `CI_ZERO) ? 1'b0 : (ci_sel == `CI_ONE) ? 1'b1 : carry;
        cout = g | (p & cin);
        case (fn)
            `FN_AND:   result = rblb;
            `FN_OR:    result = ~rbl;
            `FN_XOR:   result = ~(rbl | rblb);
            `FN_NAND:  result = ~rblb;
            `FN_NOR:   result = rbl;
            `FN_XNOR:  result = rbl | rblb;
            `FN_A:     result = ~rbl;
            `FN_NOTA:  result = rbl;
            `FN_ANDN:  result = ~(rbl | rblb);      // split sensing
            `FN_ZERO:  result = 1'b0;
            `FN_ONE:   result = 1'b1;
            `FN_TAG:   result = tag;
            `FN_SUM:   result = p ^ cin;
            `FN_CARRY: result = carry;
            `FN_CTAG:  result = carry & tag;
            default:   result = ~cout;              // FN_NCOUT
        endcase
        wmask = ~pred | (tag ^ pred_inv);
    end

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            carry <= 1'b0;
            tag   <= 1'b0;
        end else if (en) begin
            if (arith) carry <= cout;
            case (tag_ctl)
                `TG_LOAD: tag <= result;
                `TG_AND:  tag <= tag & result;
                `TG_OR:   tag <= tag | result;
                default: ;
            endcase
        end
    end
endmodule
`default_nettype wire
