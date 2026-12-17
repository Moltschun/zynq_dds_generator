# Zynq DDS Generator

Educational FPGA project: a fixed-point DDS signal generator on a Smart ZYNQ SP2
(Zynq-7020) board with an AD9744 14-bit DAC module.

The goal is to practice the full chain **fixed-point model -> RTL -> hardware ->
measurement**, and to build a signal source with known digital phase for a future
quadrature NCO and lock-in amplifier / phase-sensitive detector.

## Milestone 1 (current scope)

Minimal reproducible signal path:

- DAC sample clock: 10 MHz derived from the 50 MHz PL clock via MMCM.
- DDS/NCO core: 32-bit phase accumulator, 12-bit phase truncation, 4096 x 14-bit
  sine LUT, registered output.
- Fixed digital amplitude; sine output 1 kHz - 100 kHz; 32-bit FTW.
- Control via VIO / simple PL registers (no AXI, no Linux).
- Synchronous reset, enable and phase-continuous FTW update.
- Phase-coherent `sync` output for the SR860 external TTL reference.
- Parallel AD9744 interface with forwarded DAC clock (ODDR / registered output).
- Top-level debug modes: sine, sawtooth, static code.
- Python fixed-point reference model and golden vectors.
- SystemVerilog NCO core (`nco`), testbench (`tb_nco`) and vector verification.
- Bring-up plan and measurement log template.
- Next-stage roadmap (not implemented in M1).

Out of scope for M1: AXI4-Lite, PetaLinux/Linux, 210 MHz operation, programmable
amplitude/phase, modulation, quadrature NCO, PSD/lock-in, broadband SFDR/THD
claims, final pinout until the AD9744 module schematic is available.

## Documentation

- [Milestone 1 specification](docs/01_spec.md)
- Bring-up plan: `docs/02_bringup.md` (planned)
- Next-stage roadmap: `docs/03_roadmap.md` (planned)

Reference documents:

- [AD9744 datasheet (Rev. C)](docs/DOC004009408.pdf)
- [Smart ZYNQ SP2 schematic V1.3B](docs/SmartZynq_SP2_Schematic_V1d3B_20260413.pdf.pdf)
- [Smart ZYNQ SP2 mechanical/connector view](docs/Size_SmartZynq_SP2_20240111.pdf)
- [SR860 operation and service manual](docs/SR860m.pdf)

## Repository layout

| Path | Purpose |
|---|---|
| `docs/` | Specification and reference PDFs (bring-up plan and roadmap planned) |
| `model/` | Python fixed-point DDS model, tests and golden vector generator |
| `rtl/` | SystemVerilog RTL: phase accumulator, sine LUT, NCO core |
| `sim/` | Self-checking testbench for the NCO core |
| `vectors/` | Generated LUT and golden vectors for bit-exact model/RTL comparison |

## Prerequisites

- Python 3.14 with a local `venv` (tests use the standard-library `unittest`;
  `numpy`/`scipy` are available for later analysis)
- Icarus Verilog 12 and/or Verilator 5 for simulation and lint
- Vivado (for synthesis, implementation and bitstream; later stage)

## Running

### Python model and tests

```sh
./venv/bin/python -m unittest discover -s model/tests -v
```

### Regenerate LUT and golden vectors

```sh
./venv/bin/python -m model.gen_vectors
```

### RTL simulation

Run from the repository root so that `$readmemh("vectors/sine_lut_4096x14.hex", ...)`
finds the LUT file:

```sh
iverilog -g2012 -o sim/tb_nco.vvp \
  rtl/phase_accumulator.sv \
  rtl/phase_to_amplitude.sv \
  rtl/nco.sv \
  sim/tb_nco.sv

for v in sine_1khz sine_100khz edge_ftw_lsb edge_ftw_one_lut_step ftw_update_midstream; do
  vvp sim/tb_nco.vvp +VEC=vectors/$v.vec
done
```

### RTL lint

```sh
verilator --lint-only -Wall --top-module nco \
  rtl/phase_accumulator.sv \
  rtl/phase_to_amplitude.sv \
  rtl/nco.sv
```

## Status

Milestone 0 (repository skeleton and specification) is complete.

Milestone 1 is in progress:

- done: fixed-point Python model and unit tests (37 tests);
- done: LUT and five golden vectors (`vectors/`);
- done: RTL core `nco` and self-checking testbench `tb_nco`; all five vectors
  pass bit-exact (65536 samples each), and Verilator `-Wall` lint is clean;
- remaining: `ad9744_if`, `dds_top`, MMCM/ODDR/VIO/ILA wrappers, constraints
  template, bring-up plan, measurement log and roadmap.

Pin assignments and the AD9744 module interface are not confirmed yet; see the
Open questions and TODO section of `docs/01_spec.md`.

## License

MIT License, see [LICENSE](LICENSE).
