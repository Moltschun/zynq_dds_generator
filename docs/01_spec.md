# Milestone 1 Specification — Fixed-Point DDS Generator (Smart ZYNQ SP2 + AD9744)

Status: In progress — fixed-point model, golden vectors and NCO core RTL verified
Scope: Milestone 1 (M1) only

## 1. Purpose

Build a minimal, reproducible signal-generation path:

**fixed-point mathematical model → RTL → FPGA board → measurement with SR860**

The generator must produce a sine wave with a known digital phase and a
phase-coherent `sync` output, so that the SR860 can be used as a narrow-band
detector locked to the FPGA reference. M1 is also the foundation for a later
quadrature NCO / phase-sensitive detector.

## 2. Scope

### 2.1 In scope (M1)

- DAC sample clock: 10 MHz, derived from the on-board 50 MHz PL clock via MMCM.
- DDS core: 32-bit phase accumulator, 12-bit phase truncation, 4096 × 14-bit sine LUT,
  registered output.
- Fixed digital amplitude; frequency range 1 kHz – 100 kHz, arbitrary 32-bit FTW.
- Control through VIO or a simple PL register block (no AXI).
- Synchronous parameter update, `reset` and `enable`.
- Phase-coherent `sync` output for the SR860 external TTL reference.
- Parallel 14-bit AD9744 interface with a forwarded DAC clock (ODDR or equivalent
  registered/phase-aligned output).
- Top-level debug/test output modes needed for bring-up: sine, sawtooth, static code.
- Python fixed-point reference model and golden test vectors.
- SystemVerilog DDS core, interface, top-level wrappers and self-checking testbench.
- Constraint template with explicit TODOs for unconfirmed pin assignments.
- Bring-up plan and measurement log template.
- Roadmap document for the next stage (no implementation in M1).

### 2.2 Out of scope (M1)

- AXI4-Lite, PetaLinux, Embedded Linux, PS/PL software stack.
- Operation near the AD9744 maximum update rate (210 MHz).
- Programmable amplitude/phase registers, non-sine waveforms (except debug modes),
  two-tone signals, AM/FM/PM, quadrature NCO, PSD/lock-in.
- Broadband SFDR/THD characterization or any SFDR/THD claim.
- Final, committed pin assignments for the AD9744 module (blocked by missing
  module documentation, see Section 11).
- Analog front-end design and PCB layout.

## 3. References

| Document | Location |
|---|---|
| AD9744 datasheet (Rev. C) | `docs/DOC004009408.pdf` |
| Smart ZYNQ SP2 schematic V1.3B | `docs/SmartZynq_SP2_Schematic_V1d3B_20260413.pdf.pdf` |
| Smart ZYNQ SP2 mechanical/connector view | `docs/Size_SmartZynq_SP2_20240111.pdf` |
| SR860 operation and service manual | `docs/SR860m.pdf` |

## 4. Architecture overview

```
clk_50 (50 MHz, pin M19)
   |
   +--> MMCM --> clk_dac (10 MHz) --+--> control registers / VIO (same domain)
                                    |
                                    +--> nco
                                    |      phase_acc[31:0] -> phase[31:20]
                                    |      -> LUT 4096 x 14 -> output reg
                                    |      -> sync reg
                                    |
                                    +--> debug mux -> final output register
                                    |      -> dac_data[13:0]
                                    |
                                    +--> ODDR / forwarded clock -> dac_clk
                                    |
                                    +--> sync output (to SR860 Ext TTL Reference)
```

All M1 logic, including the control registers/VIO, is clocked by `clk_dac`
(10 MHz). This removes clock-domain-crossing logic from M1. Vendor primitives
(MMCM, ODDR, VIO, ILA) live only in top-level/wrapper modules; `nco` and
its testbench remain portable.

## 5. DDS parameters

| Parameter | M1 value | Notes |
|---|---|---|
| `f_clk_sys` | 50 MHz | On-board PL clock, pin `M19`, LVCMOS33 (per board reference constraints) |
| `f_clk_dac` | 10 MHz | Derived from 50 MHz via MMCM; nominal 100 ns period |
| Phase accumulator width | 32 bits | `phase_acc` wraps modulo 2^32 |
| Phase word width | 12 bits | `phase = phase_acc[31:20]` |
| LUT depth | 4096 entries | Full LUT, no symmetry folding in M1 |
| LUT data width | 14 bits | Unsigned straight-binary DAC code |
| Digital amplitude `A` | 8191 (baseline) | `LUT[k] = floor(8192 + A * sin(2*pi*k/4096) + 0.5)`, clamped to `[0, 16383]`; with A = 8191 codes span 1..16383 |
| DAC code format | Straight binary, midscale `0x2000` | AD9744 requires `MODE = DCOM`; module strap to be confirmed (TODO) |
| Output frequency | 1 kHz – 100 kHz | FTW = round(`f_out * 2^32 / f_clk_dac`) |
| Frequency resolution | 2.3283 mHz | `f_clk_dac / 2^32` at 10 MHz |
| Output range | 0 .. 2^32 − 1 | No hardware range check in M1; software selects legal FTW |

Reference FTW values (for checks):

| `f_out` | FTW (decimal) | FTW (hex) | Actual `f_out` |
|---|---|---|---|
| 1 kHz | 429497 | `0x00068DB9` | 1000.000630 Hz |
| 100 kHz | 42949673 | `0x028F5C29` | 100000.000093 Hz |

LUT contents are generated once by the Python model and are the single source of
truth for both model and RTL (generated file/table checked into the repository).
RTL must not recompute the table with different rounding.

Output latency from an accepted phase step to the `nco` output (`dac_out`, routed
to top-level `dac_data`) must be fixed, deterministic, documented in the model
and RTL, and verified by the testbench. `dac_out` is driven directly from a
register (no combinational logic after the final register).

## 6. Control, reset, enable and FTW update

### 6.1 Control interface

Minimum register/control set (VIO or simple PL registers, all in the `clk_dac`
domain):

- `ftw[31:0]` — frequency tuning word value.
- `ftw_we` — one-cycle write strobe: latches `ftw` into the active FTW register.
- `enable` — output enable.
- `rst` — synchronous active-high reset.
- `test_mode[1:0]` — debug output select (see Section 9).
- `static_code[13:0]` — static DAC code for `test_mode` static mode.

No AXI, interrupts or status registers are required in M1.

### 6.2 Reset

- `rst` is synchronous, active-high, sampled on the rising edge of `clk_dac`.
- Reset has priority over `enable` and `ftw_we`.
- On reset: `phase_acc = 0`, active FTW = 0, `enable = 0`, `sync = 0`,
  output register = midscale (`0x2000`).
- After reset is released the output stays at midscale until `enable = 1`.

### 6.3 Enable

- `enable = 0`: phase accumulator holds its value; output register is forced to
  midscale (`0x2000`); `sync = 0`.
- `enable = 1`: the accumulator resumes from the held phase value (no phase reset).
- The exact first-sample convention after re-enabling (whether the held phase or
  the first incremented phase is output) must be identical in model and RTL and
  covered by a test.

### 6.4 FTW update

- Active FTW changes only on a clock edge where `ftw_we = 1`; the new 32-bit value
  is applied atomically.
- The new FTW is used starting from the next accumulator increment.
- Phase is continuous across an FTW change; the accumulator is not cleared.
- Back-to-back writes are accepted on consecutive clock edges, one per edge.
- The model and testbench must cover an FTW change in the middle of a run.

## 7. Sync output

- `sync` is a square wave with the same period as the sine output.
- `sync` is generated in the `clk_dac` domain from the phase accumulator and is
  registered in the same output stage as `dac_out` (same latency as the core data
  path).
- Baseline definition: `sync` is high while `phase_acc[31] == 0` and low while
  `phase_acc[31] == 1`, so its rising edge coincides with the positive-going zero
  crossing sample of the sine (phase 0). The active polarity and exact cycle
  alignment must be verified by the testbench and recorded in the model.
- On reset or `enable = 0`: `sync = 0`.
- The period is exactly the output period; edge positions are quantized to
  `clk_dac` (100 ns). This deterministic quantization (up to one clock period,
  about 3.6 degrees at 100 kHz) must be accounted for in SR860 phase comparisons.
- Electrical interface: 3.3 V LVCMOS output (meets SR860 Ext TTL minimum 2 V),
  routed through a series resistor; SR860 reference input impedance (`1 MOhm` or
  `50 Ohm`) to be chosen during bring-up.

## 8. AD9744 interface and clocking

Confirmed from the AD9744 datasheet:

- 14-bit parallel inputs `DB13` (MSB) .. `DB0` (LSB).
- Data is latched on the **rising edge** of `CLOCK`.
- Timing: setup `t_S >= 2.0 ns`, hold `t_H >= 1.5 ns`, minimum latch pulse width
  `1.5 ns`.
- Best dynamic performance is obtained when data transitions on the falling edge
  of a 50% duty-cycle clock, i.e. the DAC samples in the middle of the stable data
  window.
- `MODE = DCOM` selects straight binary, `MODE = DVDD` selects twos complement.
- Digital inputs are 3.3 V CMOS compatible (Vih >= 2.1 V, Vil <= 0.9 V).
- `IOUTFS = 32 * IREF`, `IREF = VREFIO / RSET`; full-scale output current range
  2 mA – 20 mA.

M1 implementation requirements:

- `dac_data[13:0]` is a source-synchronous output launched from `clk_dac` through
  IOB registers.
- `dac_clk` is forwarded by an ODDR (or equivalent phase-aligned registered
  output) so that the AD9744 rising edge falls inside the stable data window with
  positive setup/hold margin relative to the IOB launch. The intended scheme is
  50% duty cycle with data transitions on the opposite clock edge.
- No pin assignments are made in M1 until a confirmed pinout exists (Section 11).
  All DAC interface pins are expected on one 40-pin header, 3.3 V LVCMOS33, with
  short wires and 22–33 Ohm series resistors near the FPGA (assumption, to be
  confirmed by bring-up).
- Forwarded clock and data timing must be constrained in the XDC template
  (generated clock, output delay or equivalent, ODDR placement); details are
  finalized in the constraints stage.

## 9. Debug/test output modes (top level)

To support bring-up without changing `nco`, the top level provides a
registered output mux:

| `test_mode` | Output data | Sync |
|---|---|---|
| 0 | Sine from `nco` | From `nco` |
| 1 | Sawtooth: `phase_acc[31:18]` | From `nco` |
| 2 | Static code: `static_code[13:0]` | 0 |
| 3 | Reserved (drive midscale) | 0 |

All modes pass through the same final output register. The sine path latency
(including the top-level mux/output register) is documented and verified. This
debug mux is a bring-up aid, not a parameterized waveform generator.

## 10. Acceptance criteria

### A. Python reference model

- A1. Datapath arithmetic is fixed-point integer only (floating point/numpy FFT
  allowed for analysis only).
- A2. Unit tests pass for: FTW calculation and rounding, accumulator wrap,
  phase truncation, LUT generation (endpoints, symmetry, bounds), amplitude
  quantization, sync generation, reset/enable/FTW-update behavior.
- A3. Golden vectors are generated deterministically for at least: 1 kHz,
  100 kHz, a low/worst-case FTW, and a sequence with an FTW update mid-stream.
  Each vector has metadata (FTW, `f_clk_dac`, `A`, length, latency, checksum).
- A4. The model reports predicted spectral content: harmonic frequencies/levels
  and phase-truncation spurs, with comparison against theory (14-bit amplitude
  quantization, 12-bit phase truncation).

### B. RTL and testbench

- B1. `nco` matches golden vectors bit-exactly (0 mismatches) for at least
  65536 samples per vector, including the FTW-update sequence.
- B2. Reset, enable and FTW-update semantics from Section 6 are covered by
  self-checking tests.
- B3. `sync` period/duty/phase relation from Section 7 is verified by the
  testbench.
- B4. Testbench runs with documented commands using available simulators
  (Icarus Verilog and/or Verilator); Verilator lint is clean or has explicitly
  justified waivers; the core testbench uses no vendor primitives.
- B5. No inferred latches; after reset, outputs contain no unknown (`X`) values
  in simulation.

### C. Integration and constraints

- C1. XDC template includes: 50 MHz input clock on `M19` (LVCMOS33), generated
  10 MHz clock, forwarded DAC clock/data output constraints, sync output, and
  bank voltage constraints. Every pin assignment is either traceable to the
  board schematic plus confirmed AD9744 module documentation, or left as an
  explicit commented TODO. No invented pin assignments.
- C2. Vivado synthesis, implementation and timing closure (WNS >= 0 at 10 MHz,
  no unconstrained clocks/pins, no unintended CDC) are closed once Vivado and the
  confirmed pinout are available, and the report is recorded.
- C3. VIO/ILA integration (if used) is confined to the top level and documented.

### D. Hardware bring-up

The SR860 manual limits must be respected in all measurements:

- SR860 input range: 10 mV – 1 V peak. Keep the measured signal below overload;
  aim for < 30% of the selected input range for gain accuracy (1% below 200 kHz,
  2% up to 500 kHz).
- SR860 own harmonic distortion: -80 dB below 100 kHz, -60 dB above 100 kHz.
  Harmonics at or below this floor cannot be attributed to the DDS/DAC.
- SR860 input is 10 MOhm, AC-coupled (> 1 Hz) or DC-coupled; it is not a DC
  voltmeter. Static-code checks use a multimeter.
- The SR860 signal input must never be connected to the DAC output without a
  verified attenuator/load network and verified amplitude.

Acceptance items:

- D1. Static codes (midscale, minimum, maximum) are verified in ILA and, where
  safe, with the multimeter; no SR860 signal-input connection is used.
- D2. Sawtooth debug mode locks the SR860 to `sync`; measured fundamental
  frequency matches the model within FTW quantization and instrument accuracy;
  low-order harmonics are recorded as a diagnostic.
- D3. Sine 1 kHz: SR860 acquires `sync` as external TTL reference without unlock;
  measured frequency matches the model within FTW quantization and instrument
  accuracy; X, Y, R and phase are stable over at least 60 s; phase agrees with
  the model convention (accounting for the analog path); amplitude is recorded
  and agrees with the calculated analog transfer function within tolerances
  (SR860 1% + attenuator/load tolerances).
- D4. Sine 100 kHz: same checks as D3, including the 100 ns sync quantization
  effect on phase.
- D5. Harmonics: Harmonic Detect N = 2..5 at 1 kHz and N = 2..4 at 100 kHz
  (always N * f_ref < 500 kHz); measured values are recorded and compared with
  the model. Only values above the SR860 distortion floor plus margin are interpreted
  as DDS/DAC harmonics.
- D6. A measurement log records date, board revision, bitstream identifier,
  FTW, SR860 settings, measured values and any anomalies.

### E. Documentation

- E1. `README.md`, this specification, bring-up plan, measurement log template
  and next-stage roadmap are present and up to date.
- E2. Pinout TODOs are resolved when sufficient documentation is available.

## 11. Not claimed in Milestone 1

- No broadband SFDR, THD, SNR or phase-noise specification.
- No absolute output amplitude specification until the analog path is fully
  known; only consistency with the analog transfer function is checked.
- No AXI4-Lite, PetaLinux, Embedded Linux, DMA or PS software.
- No operation at 210 MHz or through long unshielded wiring.
- No programmable amplitude/phase, waveforms beyond sine (and debug modes),
  modulation or quadrature outputs.
- No final pinout or production-ready constraints.

## 12. Open questions and TODO

### Blocking for pin constraints / analog bring-up

- **TODO(AD9744 module):** Obtain the AD9744 module schematic/pinout. Need:
  40-pin connector pin mapping to `DB0..DB13` (bit order), `CLOCK`/`CLK+`/`CLK-`/
  `CMODE`, `MODE` strap (straight binary vs twos complement), `SLEEP`, `RSET`
  value, analog output network (load, transformer/amplifier, AC/DC coupling),
  supply rails and any buffers/level shifters, package type.
- **TODO(board revision):** Confirm board silkscreen revision is V1.3/V1.3B
  (J5 pinout is incompatible with V1.1/V1.0).
- **TODO(header):** Confirm header choice: J5 (Bank 35, fixed 3.3 V) is the
  baseline assumption; J6 (Bank 33, VADJ, default 3.3 V) requires checking the
  VADJ jumper. Verify selected header pins are not loaded by other on-board
  peripherals.
- **TODO(analog path):** Record attenuator/load/cable values and coupling between
  AD9744 output and SR860 input; calculate the expected amplitude and verify
  <= 1 V peak at the SR860 input. Choose SR860 reference input impedance.
- **TODO(FPGA part):** Confirm exact Zynq part/package and Vivado version/board
  files for the project.

### Design decisions to confirm

- **TODO(amplitude):** Confirm `A = 8191` (full-scale minus one code) as the M1
  fixed digital amplitude.
- **TODO(sync polarity):** Confirm `sync` high during the positive half-cycle
  (`phase_acc[31] == 0`) with rising edge at phase 0, and the SR860 trigger edge
  (`RTRG`) setting.
- **TODO(control):** Confirm VIO vs simple register block for M1 and whether
  ILA is included in the first hardware build.
- **TODO(reset source):** Confirm reset is driven from a VIO/control register
  (no dedicated external reset pin assumed).
- **TODO(python env):** Confirm use of the local `venv` with numpy/scipy/pytest
  for model and tests.
- **TODO(series resistors):** Confirm 22–33 Ohm series resistors on data, clock
  and sync lines, placed near the FPGA.
