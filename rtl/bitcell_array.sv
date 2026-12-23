// 10T bitcell array: a 6T core plus two decoupled read stacks per cell.
//
// Each read port is precharged high and has its own wordline:
//   rbl [c] falls if any row selected by rwl  stores 1  ->  rbl  = NOR(rows)
//   rblb[c] falls if any row selected by rwlb stores 0  ->  rblb = AND(rows)
// Any number of rows may be selected; reads cannot disturb the cells.
//
// Functional model of a custom macro. It reads in the first half of the cycle
// and writes at the end, so one cycle is read-compute-write.
`default_nettype none
module bitcell_array #(
    parameter int ROWS = 256,
    parameter int COLS = 64
) (
    input  wire              clk,
    input  wire  [ROWS-1:0]  rwl,
    input  wire  [ROWS-1:0]  rwlb,
    output logic [COLS-1:0]  rbl,
    output logic [COLS-1:0]  rblb,
    input  wire              we,
    input  wire  [$clog2(ROWS)-1:0] waddr,
    input  wire  [COLS-1:0]  wmask,
    input  wire  [COLS-1:0]  wdata
);
    logic [COLS-1:0] mem [0:ROWS-1];

    always_comb begin
        rbl  = '1;
        rblb = '1;
        for (int r = 0; r < ROWS; r++) begin
            if (rwl[r])  rbl  &= ~mem[r];
            if (rwlb[r]) rblb &= mem[r];
        end
    end

    always_ff @(posedge clk)
        if (we) mem[waddr] <= (mem[waddr] & ~wmask) | (wdata & wmask);
endmodule
`default_nettype wire
