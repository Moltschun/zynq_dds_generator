# Zynq DDS Generator

Educational FPGA project: a fixed-point DDS signal generator on a Smart ZYNQ SP2
(Zynq-7020) board with an AD9744 14-bit DAC module.

The goal is to practice the full chain **fixed-point model -> RTL -> hardware ->
measurement**, and to build a signal source with known digital phase for a future
quadrature NCO and lock-in amplifier / phase-sensitive detector.

## Milestone 1 (current)

Minimal reproducible signal path:

- DAC sample clock: 10 MHz derived from the 50 MHz PL clock via MMCM.
- DDS core: 32-bit phase accumulator, 12-bit phase truncation, 4096 x 14-bit
  sine LUT, registered output.
- Fixed digital amplitude; sine output 1 kHz - 100 kHz; 32-bit FTW.
- Control via VIO / simple PL registers (no AXI, no Linux).
- Synchronous reset, enable and phase-continuous FTW update.
- Phase-coherent `sync` output for the SR860 external TTL reference.
- Parallel AD9744 interface with forwarded DAC clock (ODDR / registered output).
- Top-level debug modes: sine, sawtooth, static code.
- Python fixed-point reference model and golden vectors.
- SystemVerilog DDS core, top level, testbench and constraint template.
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
| `docs/` | Specification, bring-up plan, roadmap, measurement logs, reference PDFs |
| `model/` | Python fixed-point DDS model, analysis and vector generation |
| `rtl/` | SystemVerilog DDS core, interfaces, top level and vendor wrappers |
| `sim/` | Testbenches and simulation scripts |
| `constraints/` | XDC template (pin assignments marked TODO) |
| `scripts/` | Helper scripts |
| `vectors/` | Generated golden vectors for model/RTL comparison |

## Prerequisites

- Python 3.13 with a local `venv` (numpy, scipy for analysis; pytest for tests)
- Icarus Verilog 12 and/or Verilator 5 for simulation
- Vivado (for synthesis, implementation and bitstream; later stage)

## Running

Commands will be added as the model and testbench are implemented:

```sh
# Python model / tests (TBD)
# RTL simulation (TBD)
```

## Status

Milestone 0 (repository skeleton and specification) is complete. Milestone 1
(Python reference model) is in progress. Pin assignments and the AD9744 module
interface are not confirmed yet; see the Open questions and TODO section of
`docs/01_spec.md`.

## License

MIT License, see [LICENSE](LICENSE).
