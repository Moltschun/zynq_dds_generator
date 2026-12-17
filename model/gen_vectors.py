import argparse
import json
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from model.dds import (
    ACC_MASK,
    ACC_WIDTH,
    AMPLITUDE,
    DAC_MAX,
    DATA_WIDTH,
    LUT_DEPTH,
    MIDSCALE,
    PHASE_WIDTH,
    DDSCore,
    build_sine_lut,
    ftw_from_freq,
)

DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "vectors"

LUT_FILENAME = "sine_lut_4096x14.hex"
LUT_METADATA_FILENAME = "sine_lut_4096x14.json"

VECTOR_LENGTH = 65536
STARTUP_CYCLES = 3
UPDATE_CYCLE = 32768
LATENCY_CYCLES = 1
F_CLK_DAC_HZ = 10_000_000


@dataclass(frozen=True)
class VectorSpec:
    name: str
    description: str
    ftw_initial: int
    ftw_update: int | None = None
    update_cycle: int | None = None


VECTOR_SPECS = (
    VectorSpec(
        name="sine_1khz",
        description="Fixed 1 kHz sine, reset/config startup, then enabled free run.",
        ftw_initial=ftw_from_freq(1_000),
    ),
    VectorSpec(
        name="sine_100khz",
        description="Fixed 100 kHz sine, reset/config startup, then enabled free run.",
        ftw_initial=ftw_from_freq(100_000),
    ),
    VectorSpec(
        name="edge_ftw_lsb",
        description="Lowest nonzero FTW (1 LSB); checks accumulator and phase truncation edge.",
        ftw_initial=1,
    ),
    VectorSpec(
        name="edge_ftw_one_lut_step",
        description="FTW = 1 << 20; advances the 4096-entry LUT index by one per sample.",
        ftw_initial=1 << 20,
    ),
    VectorSpec(
        name="ftw_update_midstream",
        description=(
            "1 kHz initial FTW, then update to 10 kHz mid-stream; phase stays continuous "
            "and the new FTW applies on the following enabled edge."
        ),
        ftw_initial=ftw_from_freq(1_000),
        ftw_update=ftw_from_freq(10_000),
        update_cycle=UPDATE_CYCLE,
    ),
)


def compute_lut_checksum(lut: list[int]) -> int:
    crc = 0
    for value in lut:
        crc = zlib.crc32(struct.pack("<H", value), crc)
    return crc & 0xFFFFFFFF


def compute_vector_checksum(rows: list[tuple[int, int, int, int, int, int]]) -> int:
    crc = 0
    for _, _, _, _, dac_code, sync in rows:
        crc = zlib.crc32(struct.pack("<HB", dac_code, sync), crc)
    return crc & 0xFFFFFFFF


def generate_trace(spec: VectorSpec) -> list[tuple[int, int, int, int, int, int]]:
    if (spec.ftw_update is None) != (spec.update_cycle is None):
        raise ValueError(f"{spec.name}: ftw_update and update_cycle must be set together")
    if spec.update_cycle is not None:
        if not (STARTUP_CYCLES <= spec.update_cycle < VECTOR_LENGTH):
            raise ValueError(f"{spec.name}: update_cycle is outside the enabled range")

    core = DDSCore()
    rows: list[tuple[int, int, int, int, int, int]] = []

    for cycle in range(VECTOR_LENGTH):
        if cycle == 0:
            rst, enable, ftw_we, ftw_in = True, False, False, 0
        elif cycle == 1:
            rst, enable, ftw_we, ftw_in = False, False, True, spec.ftw_initial
        elif cycle == 2:
            rst, enable, ftw_we, ftw_in = False, False, False, 0
        else:
            rst, enable = False, True
            ftw_we = cycle == spec.update_cycle
            if ftw_we:
                assert spec.ftw_update is not None
                ftw_in = spec.ftw_update
            else:
                ftw_in = 0

        dac_code, sync = core.step(
            rst=rst,
            enable=enable,
            ftw_we=ftw_we,
            ftw_in=ftw_in,
        )
        rows.append(
            (
                int(rst),
                int(enable),
                int(ftw_we),
                ftw_in,
                int(dac_code),
                int(sync),
            )
        )

    return rows


def _write_text(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _write_json(path: Path, payload: dict) -> None:
    _write_text(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def _format_vector_row(row: tuple[int, int, int, int, int, int]) -> str:
    rst, enable, ftw_we, ftw_in, dac_code, sync = row
    return f"{rst} {enable} {ftw_we} {ftw_in:08X} {dac_code:04X} {sync}\n"


def generate_vectors(out_dir: Path = DEFAULT_OUT_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    lut = build_sine_lut()
    _write_text(out_dir / LUT_FILENAME, "".join(f"{value:04X}\n" for value in lut))
    _write_json(
        out_dir / LUT_METADATA_FILENAME,
        {
            "name": "sine_lut_4096x14",
            "depth": LUT_DEPTH,
            "data_width": DATA_WIDTH,
            "phase_width": PHASE_WIDTH,
            "amplitude": AMPLITUDE,
            "midscale": MIDSCALE,
            "dac_max": DAC_MAX,
            "checksum_algorithm": "crc32",
            "checksum": f"0x{compute_lut_checksum(lut):08X}",
        },
    )

    for spec in VECTOR_SPECS:
        rows = generate_trace(spec)
        _write_text(
            out_dir / f"{spec.name}.vec",
            "".join(_format_vector_row(row) for row in rows),
        )

        metadata = {
            "name": spec.name,
            "description": spec.description,
            "vector_file": f"{spec.name}.vec",
            "f_clk_dac_hz": F_CLK_DAC_HZ,
            "amplitude": AMPLITUDE,
            "ftw_initial": spec.ftw_initial,
            "length": len(rows),
            "startup_cycles": STARTUP_CYCLES,
            "latency_cycles": LATENCY_CYCLES,
            "checksum_algorithm": "crc32",
            "checksum": f"0x{compute_vector_checksum(rows):08X}",
        }
        if spec.ftw_update is not None:
            metadata["ftw_update"] = spec.ftw_update
            metadata["update_cycle"] = spec.update_cycle

        _write_json(out_dir / f"{spec.name}.json", metadata)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the DDS LUT and golden vectors.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for generated artifacts.",
    )
    args = parser.parse_args()
    generate_vectors(args.out_dir)
    print(f"Generated LUT and {len(VECTOR_SPECS)} vectors in {args.out_dir}")


if __name__ == "__main__":
    main()
