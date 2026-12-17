import json
import tempfile
import unittest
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
    build_sine_lut,
    phase_accumulator,
)
from model.gen_vectors import (
    DEFAULT_OUT_DIR,
    F_CLK_DAC_HZ,
    LATENCY_CYCLES,
    LUT_FILENAME,
    LUT_METADATA_FILENAME,
    STARTUP_CYCLES,
    VECTOR_LENGTH,
    VECTOR_SPECS,
    compute_lut_checksum,
    compute_vector_checksum,
    generate_vectors,
)


def parse_vector_file(path: Path) -> list[tuple[int, int, int, int, int, int]]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            parts = line.split()
            if len(parts) != 6:
                raise ValueError(f"{path}:{line_number}: expected 6 fields")
            rst, enable, ftw_we = (int(parts[0]), int(parts[1]), int(parts[2]))
            ftw_in = int(parts[3], 16)
            dac_code = int(parts[4], 16)
            sync = int(parts[5])
            rows.append((rst, enable, ftw_we, ftw_in, dac_code, sync))
    return rows


class TestLutArtifacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lut = build_sine_lut()
        cls.hex_path = DEFAULT_OUT_DIR / LUT_FILENAME
        cls.meta_path = DEFAULT_OUT_DIR / LUT_METADATA_FILENAME
        with cls.meta_path.open("r", encoding="utf-8") as handle:
            cls.meta = json.load(handle)
        cls.hex_values = [
            int(line.strip(), 16)
            for line in cls.hex_path.read_text(encoding="utf-8").splitlines()
        ]

    def test_hex_matches_python_model(self):
        self.assertEqual(self.hex_values, self.lut)

    def test_hex_shape_and_bounds(self):
        self.assertEqual(len(self.hex_values), LUT_DEPTH)
        self.assertGreaterEqual(min(self.hex_values), 0)
        self.assertLessEqual(max(self.hex_values), DAC_MAX)

    def test_metadata(self):
        self.assertEqual(self.meta["depth"], LUT_DEPTH)
        self.assertEqual(self.meta["data_width"], DATA_WIDTH)
        self.assertEqual(self.meta["phase_width"], PHASE_WIDTH)
        self.assertEqual(self.meta["amplitude"], AMPLITUDE)
        self.assertEqual(self.meta["midscale"], MIDSCALE)
        self.assertEqual(self.meta["checksum_algorithm"], "crc32")
        self.assertEqual(
            int(self.meta["checksum"], 16),
            compute_lut_checksum(self.lut),
        )


class TestVectorArtifacts(unittest.TestCase):
    def metadata_for(self, name: str) -> dict:
        with (DEFAULT_OUT_DIR / f"{name}.json").open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def test_expected_files_exist(self):
        for spec in VECTOR_SPECS:
            self.assertTrue((DEFAULT_OUT_DIR / f"{spec.name}.vec").is_file())
            self.assertTrue((DEFAULT_OUT_DIR / f"{spec.name}.json").is_file())

    def test_vector_format_metadata_and_checksum(self):
        for spec in VECTOR_SPECS:
            rows = parse_vector_file(DEFAULT_OUT_DIR / f"{spec.name}.vec")
            meta = self.metadata_for(spec.name)

            self.assertEqual(len(rows), VECTOR_LENGTH)
            self.assertEqual(meta["name"], spec.name)
            self.assertEqual(meta["length"], len(rows))
            self.assertEqual(meta["f_clk_dac_hz"], F_CLK_DAC_HZ)
            self.assertEqual(meta["amplitude"], AMPLITUDE)
            self.assertEqual(meta["ftw_initial"], spec.ftw_initial)
            self.assertEqual(meta["latency_cycles"], LATENCY_CYCLES)
            self.assertEqual(meta["startup_cycles"], STARTUP_CYCLES)
            self.assertEqual(meta["checksum_algorithm"], "crc32")
            self.assertEqual(int(meta["checksum"], 16), compute_vector_checksum(rows))

            self.assertEqual(meta["vector_file"], f"{spec.name}.vec")
            if spec.ftw_update is None:
                self.assertNotIn("ftw_update", meta)
                self.assertNotIn("update_cycle", meta)
            else:
                self.assertEqual(meta["ftw_update"], spec.ftw_update)
                self.assertEqual(meta["update_cycle"], spec.update_cycle)

            for rst, enable, ftw_we, _ftw_in, dac_code, sync in rows:
                self.assertIn(rst, (0, 1))
                self.assertIn(enable, (0, 1))
                self.assertIn(ftw_we, (0, 1))
                self.assertIn(sync, (0, 1))
                self.assertGreaterEqual(dac_code, 0)
                self.assertLessEqual(dac_code, DAC_MAX)

    def test_startup_sequence(self):
        for spec in VECTOR_SPECS:
            rows = parse_vector_file(DEFAULT_OUT_DIR / f"{spec.name}.vec")
            self.assertEqual(rows[0], (1, 0, 0, 0, MIDSCALE, 0))
            self.assertEqual(rows[1], (0, 0, 1, spec.ftw_initial, MIDSCALE, 0))
            self.assertEqual(rows[2], (0, 0, 0, 0, MIDSCALE, 0))
            self.assertEqual(rows[3][0:3], (0, 1, 0))

    def test_fixed_vectors_match_reference(self):
        lut = build_sine_lut()
        for spec in VECTOR_SPECS:
            if spec.ftw_update is not None:
                continue
            rows = parse_vector_file(DEFAULT_OUT_DIR / f"{spec.name}.vec")
            enabled = rows[STARTUP_CYCLES:]
            phases = phase_accumulator(spec.ftw_initial, len(enabled))

            for row, phase in zip(enabled, phases):
                rst, enable, ftw_we, ftw_in, dac_code, sync = row
                self.assertEqual((rst, enable, ftw_we, ftw_in), (0, 1, 0, 0))
                self.assertEqual(
                    dac_code,
                    lut[phase >> (ACC_WIDTH - PHASE_WIDTH)],
                )
                self.assertEqual(
                    sync,
                    1 if ((phase >> (ACC_WIDTH - 1)) & 1) == 0 else 0,
                )

    def test_ftw_update_vector_matches_reference(self):
        lut = build_sine_lut()
        spec = next(spec for spec in VECTOR_SPECS if spec.ftw_update is not None)
        rows = parse_vector_file(DEFAULT_OUT_DIR / f"{spec.name}.vec")
        assert spec.ftw_update is not None and spec.update_cycle is not None

        phase = 0
        active_ftw = spec.ftw_initial
        for cycle in range(STARTUP_CYCLES, VECTOR_LENGTH):
            rst, enable, ftw_we, ftw_in, dac_code, sync = rows[cycle]
            self.assertEqual((rst, enable), (0, 1))
            self.assertEqual(
                dac_code,
                lut[phase >> (ACC_WIDTH - PHASE_WIDTH)],
            )
            self.assertEqual(
                sync,
                1 if ((phase >> (ACC_WIDTH - 1)) & 1) == 0 else 0,
            )

            if cycle == spec.update_cycle:
                self.assertEqual((ftw_we, ftw_in), (1, spec.ftw_update))
            else:
                self.assertEqual((ftw_we, ftw_in), (0, 0))

            phase = (phase + active_ftw) & ACC_MASK
            if cycle == spec.update_cycle:
                active_ftw = spec.ftw_update

    def test_regeneration_is_deterministic(self):
        expected_files = [LUT_FILENAME, LUT_METADATA_FILENAME]
        for spec in VECTOR_SPECS:
            expected_files.append(f"{spec.name}.vec")
            expected_files.append(f"{spec.name}.json")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            generate_vectors(tmp_dir)
            for name in expected_files:
                self.assertEqual(
                    (tmp_dir / name).read_bytes(),
                    (DEFAULT_OUT_DIR / name).read_bytes(),
                    msg=f"generated file differs: {name}",
                )


if __name__ == "__main__":
    unittest.main()
