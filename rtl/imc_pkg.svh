// Shared encodings. model/isa.py holds the same tables; tests/test_isa.py
// checks that the two agree.
`ifndef IMC_PKG_SVH
`define IMC_PKG_SVH

// Instructions
`define OP_NOP   4'd0
`define OP_LOGIC 4'd1
`define OP_ADD   4'd2
`define OP_SUB   4'd3
`define OP_ACC   4'd4
`define OP_MUL   4'd5
`define OP_MACC  4'd6
`define OP_LTU   4'd7
`define OP_EQ    4'd8
`define OP_RANGE 4'd9

// Column result select
`define FN_AND   4'd0
`define FN_OR    4'd1
`define FN_XOR   4'd2
`define FN_NAND  4'd3
`define FN_NOR   4'd4
`define FN_XNOR  4'd5
`define FN_A     4'd6
`define FN_NOTA  4'd7
`define FN_ANDN  4'd8
`define FN_ZERO  4'd9
`define FN_ONE   4'd10
`define FN_TAG   4'd11
`define FN_SUM   4'd12
`define FN_CARRY 4'd13
`define FN_CTAG  4'd14
`define FN_NCOUT 4'd15

// Bitline sensing modes
`define SN_JOINT 2'd0   // rows a and b on both ports: NOR and AND
`define SN_SPLIT 2'd1   // row a on RBL, row b on RBLB: reads A and B separately
`define SN_RANGE 2'd2   // rows a .. a+n-1 on both ports: wide NOR and AND
`define SN_AONLY 2'd3   // row a on RBL, RBLB idle high (b reads as 1)

// Carry source for this cycle
`define CI_LATCH 2'd0
`define CI_ZERO  2'd1
`define CI_ONE   2'd2

// Tag latch update
`define TG_HOLD  2'd0
`define TG_LOAD  2'd1
`define TG_AND   2'd2
`define TG_OR    2'd3
`endif
