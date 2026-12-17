module phase_accumulator (
    input logic clk,
    input logic rst,
    input logic enable,
    input logic ftw_we,
    input logic [31:0] ftw_in,
    output logic [31:0] phase_acc
);

    logic [31:0] active_ftw;

    always_ff @(posedge clk) begin
        if (rst) begin
            phase_acc <= 32'b0;
            active_ftw <= 32'b0;
        end else begin
            if (ftw_we) begin
                active_ftw <= ftw_in;
            end
            if (enable) begin
                phase_acc <= phase_acc + active_ftw;
            end
        end
    end

endmodule
