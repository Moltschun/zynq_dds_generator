`timescale 1ns/1ps

module tb_nco;

    logic clk;
    logic rst;
    logic enable;
    logic ftw_we;
    logic [31:0] ftw_in;
    logic sync;
    logic [13:0] dac_out;

    nco DUT (
        .clk(clk),
        .rst(rst),
        .enable(enable),
        .ftw_we(ftw_we),
        .ftw_in(ftw_in),
        .sync(sync),
        .dac_out(dac_out)
    );

    // 100 ns period
    initial begin
        clk = 1'b0;
        forever #50 clk = ~clk;
    end

    integer fd;
    integer rc;
    integer sample_count;
    integer rst_i;
    integer enable_i;
    integer ftw_we_i;
    integer exp_sync_i;
    reg [31:0] ftw_in_i;
    reg [15:0] exp_code_i;
    reg [8*256-1:0] vec_file;

    initial begin
        rst = 1'b0;
        enable = 1'b0;
        ftw_we = 1'b0;
        ftw_in = 32'b0;

        // Vector path comes from the command line: +VEC=vectors/sine_1khz.vec
        if (!$value$plusargs("VEC=%s", vec_file)) begin
            $fatal(1, "Missing +VEC=<path> plusarg");
        end

        fd = $fopen(vec_file, "r");
        if (fd == 0) begin
            $fatal(1, "Cannot open vector file: %0s", vec_file);
        end

        sample_count = 0;

        while (!$feof(fd)) begin
            rc = $fscanf(fd, "%d %d %d %h %h %d\n",
                         rst_i, enable_i, ftw_we_i,
                         ftw_in_i, exp_code_i, exp_sync_i);

            if (rc == 6) begin
                // Drive inputs on the falling edge, sample on the rising edge.
                @(negedge clk);
                rst = rst_i[0];
                enable = enable_i[0];
                ftw_we = ftw_we_i[0];
                ftw_in = ftw_in_i;

                @(posedge clk);
                #1;

                // !== also detects X/Z mismatch.
                if ((dac_out !== exp_code_i[13:0]) ||
                    (sync !== exp_sync_i[0])) begin
                    $display("FAIL sample %0d: dac_out=%h expected=%h sync=%b expected=%b",
                             sample_count,
                             dac_out,
                             exp_code_i[13:0],
                             sync,
                             exp_sync_i[0]);
                    $fatal(1, "Vector mismatch");
                end

                sample_count = sample_count + 1;
            end else if (rc != -1) begin
                $display("Malformed vector near sample %0d, fscanf rc=%0d",
                         sample_count, rc);
                $fatal(1, "Vector parse error");
            end
        end

        $fclose(fd);

        if (sample_count != 65536) begin
            $fatal(1, "Expected 65536 samples, got %0d", sample_count);
        end

        $display("PASS: %0d samples from %0s", sample_count, vec_file);
        $finish;
    end

endmodule