import math

# Fixed-point DDS parameters for Milestone 1.
ACC_WIDTH = 32
PHASE_WIDTH = 12
DATA_WIDTH = 14
LUT_DEPTH = 4096
MIDSCALE = 8192
AMPLITUDE = 8191
DAC_MAX = (1 << DATA_WIDTH) - 1
ACC_MASK = (1 << ACC_WIDTH) - 1


def ftw_from_freq(f_out_hz: float, f_clk_hz: float = 10_000_000) -> int:
    """Convert an output frequency to a 32-bit frequency tuning word."""
    if f_clk_hz <= 0:
        raise ValueError("Sample clock frequency must be greater than 0")
    if f_out_hz < 0:
        raise ValueError("Output frequency must not be negative")

    max_ftw = 1 << ACC_WIDTH
    ftw = math.floor((f_out_hz * max_ftw) / f_clk_hz + 0.5)

    if not (0 <= ftw < max_ftw):
        raise ValueError(f"FTW ({ftw}) is outside [0, {max_ftw - 1}]")

    return ftw


def build_sine_lut(amplitude: int = AMPLITUDE) -> list[int]:
    """Build a 4096-entry, 14-bit unsigned sine lookup table."""
    lut = []
    for k in range(LUT_DEPTH):
        angle = 2.0 * math.pi * k / LUT_DEPTH
        code = math.floor(MIDSCALE + amplitude * math.sin(angle) + 0.5)
        lut.append(max(0, min(DAC_MAX, code)))
    return lut


def phase_accumulator(ftw: int, num_samples: int) -> list[int]:
    """Generate phase accumulator values before each accumulator update."""
    phase_values = []
    phase = 0
    for _ in range(num_samples):
        phase_values.append(phase)
        phase = (phase + ftw) & ACC_MASK
    return phase_values


def dds_output(ftw: int, num_samples: int) -> list[int]:
    """Generate free-running DDS output codes for a fixed FTW."""
    lut = build_sine_lut()
    phase_values = phase_accumulator(ftw, num_samples)
    return [lut[phase >> (ACC_WIDTH - PHASE_WIDTH)] for phase in phase_values]


class DDSCore:
    """Cycle-accurate model of the M1 DDS core.

    State updates model one rising clock edge per step() call. When enabled,
    the output and sync are derived from the current phase accumulator, then
    the accumulator advances. An FTW write updates active_ftw on the same edge,
    but the current increment uses the old active_ftw; the new FTW applies on
    the following enabled edge.
    """

    def __init__(self, lut: list[int] | None = None) -> None:
        self.lut = build_sine_lut() if lut is None else lut
        self.phase_acc = 0
        self.active_ftw = 0
        self.dac_code = MIDSCALE
        self.sync = 0

    def step(
        self,
        rst: bool = False,
        enable: bool = False,
        ftw_we: bool = False,
        ftw_in: int = 0,
    ) -> tuple[int, int]:
        """Advance the core by one clock edge and return (dac_code, sync)."""
        if rst:
            self.phase_acc = 0
            self.active_ftw = 0
            self.dac_code = MIDSCALE
            self.sync = 0
            return self.dac_code, self.sync

        if ftw_we and not (0 <= ftw_in <= ACC_MASK):
            raise ValueError(f"ftw_in ({ftw_in}) is outside [0, {ACC_MASK}]")

        old_ftw = self.active_ftw
        if ftw_we:
            self.active_ftw = ftw_in

        if enable:
            phase_for_output = self.phase_acc
            index = phase_for_output >> (ACC_WIDTH - PHASE_WIDTH)
            self.dac_code = self.lut[index]
            self.sync = 1 if ((phase_for_output >> (ACC_WIDTH - 1)) & 1) == 0 else 0
            self.phase_acc = (phase_for_output + old_ftw) & ACC_MASK
        else:
            self.dac_code = MIDSCALE
            self.sync = 0

        return self.dac_code, self.sync


if __name__ == "__main__":
    ftw_1k = ftw_from_freq(1_000)
    print(f"1 kHz:   0x{ftw_1k:08X} ({ftw_1k})")
    assert ftw_1k == 0x00068DB9 == 429497

    ftw_100k = ftw_from_freq(100_000)
    print(f"100 kHz: 0x{ftw_100k:08X} ({ftw_100k})")
    assert ftw_100k == 0x028F5C29 == 42949673

    print("DDS model smoke check passed")
