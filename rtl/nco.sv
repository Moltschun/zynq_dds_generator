module nco (
    input logic clk,
    input logic rst,
    input logic enable,
    input logic ftw_we,
    input logic [31:0] ftw_in,
    output logic sync,
    output logic [13:0] dac_out
);

    // phase_acc[19:0] are intentionally truncated from the LUT address;
    // they remain part of the 32-bit accumulator for frequency resolution.
    /* verilator lint_off UNUSEDSIGNAL */
    logic [31:0] phase_acc;
    /* verilator lint_on UNUSEDSIGNAL */
    logic [13:0] lut_code;

    phase_accumulator accum (
        .clk(clk),
        .rst(rst),
        .enable(enable),
        .ftw_we(ftw_we),
        .ftw_in(ftw_in),
        .phase_acc(phase_acc)
    );

    phase_to_amplitude amplit (
        .index_phase(phase_acc[31:20]),
        .code(lut_code)
    );

    always_ff @(posedge clk) begin
        if (rst) begin
            dac_out <= 14'h2000;
            sync <= 1'b0;
        end else begin
            if (enable) begin
                dac_out <= lut_code;
                sync <= ~phase_acc[31]; // High during the positive half-cycle.
            end else begin
                dac_out <= 14'h2000;
                sync <= 1'b0;
            end
        end
    end

endmodule
