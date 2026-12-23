// Loads mem_in.hex, runs prog.hex back to back, dumps the array, tags and
// activity counters. model/cosim.py drives it.
`timescale 1ns/1ps
module tb_flex;
    localparam int COLS = 64;
    logic clk = 0, rst_n = 0, valid = 0, host_we = 0, host_re = 0;
    always #5 clk = ~clk;
    logic [48:0] instr = '0;
    logic [7:0] host_addr = 0;
    logic [COLS-1:0] host_wdata = 0;
    wire ready, idle;
    wire [COLS-1:0] host_rdata, tag;
    wire [31:0] cnt_logic, cnt_arith;

    flex_imc_top dut (.*);

    logic [COLS-1:0] init [0:255];
    string dir;
    integer fd, log, r, t0, cycles = 0;
    logic [48:0] word;
    always @(posedge clk) cycles <= cycles + 1;

    initial begin
        if (!$value$plusargs("dir=%s", dir)) dir = ".";
        if ($test$plusargs("vcd")) begin
            $dumpfile({dir, "/wave.vcd"}); $dumpvars(0, dut);
        end
        $readmemh({dir, "/mem_in.hex"}, init);
        repeat (2) @(negedge clk);
        rst_n = 1;
        for (int i = 0; i < 256; i++) begin
            @(negedge clk); host_we = 1; host_addr = i[7:0]; host_wdata = init[i];
        end
        @(negedge clk); host_we = 0;

        fd = $fopen({dir, "/prog.hex"}, "r");
        log = $fopen({dir, "/log.txt"}, "w");
        t0 = cycles;
        while ($fscanf(fd, "%h", word) == 1) begin
            valid = 1; instr = word;
            #1; while (!ready) begin @(negedge clk); #1; end
            @(negedge clk);
        end
        valid = 0;
        while (!idle) @(negedge clk);
        // One cycle loads the first instruction; the rest is execution time.
        $fdisplay(log, "%0d %0d %0d %h", cycles - t0 - 1, cnt_logic, cnt_arith, tag);
        for (int i = 0; i < 256; i++) begin
            host_re = 1; host_addr = i[7:0]; @(negedge clk);
            $fdisplay(log, "%h", host_rdata);
        end
        $fclose(log);
        $finish;
    end
    initial begin #20_000_000; $display("TIMEOUT"); $fatal; end
endmodule
