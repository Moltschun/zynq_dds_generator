module phase_to_amplitude (
    input logic [11:0] index_phase,
    output logic [13:0] code
);

    localparam int LUT_DEPTH = 4096;

    logic [13:0] lut [0:LUT_DEPTH-1];

    initial begin
        $readmemh("vectors/sine_lut_4096x14.hex", lut);
    end

    assign code = lut[index_phase];

endmodule
