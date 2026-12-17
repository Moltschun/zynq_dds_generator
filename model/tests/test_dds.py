import unittest

from model.dds import (
    AMPLITUDE,
    DAC_MAX,
    LUT_DEPTH,
    MIDSCALE,
    build_sine_lut,
    ftw_from_freq,
)


class TestFtwFromFreq(unittest.TestCase):
    def test_1khz_reference_word(self):
        self.assertEqual(ftw_from_freq(1_000), 0x00068DB9)

    def test_100khz_reference_word(self):
        self.assertEqual(ftw_from_freq(100_000), 0x028F5C29)

    def test_zero_frequency(self):
        self.assertEqual(ftw_from_freq(0), 0)

    def test_negative_output_frequency_rejected(self):
        with self.assertRaises(ValueError):
            ftw_from_freq(-1)

    def test_non_positive_sample_clock_rejected(self):
        with self.assertRaises(ValueError):
            ftw_from_freq(1_000, f_clk_hz=0)
        with self.assertRaises(ValueError):
            ftw_from_freq(1_000, f_clk_hz=-10_000_000)

    def test_ftw_overflow_rejected(self):
        with self.assertRaises(ValueError):
            ftw_from_freq(10_000_000)


class TestBuildSineLut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lut = build_sine_lut()

    def test_length(self):
        self.assertEqual(len(self.lut), LUT_DEPTH)

    def test_values_are_integers(self):
        self.assertTrue(all(type(value) is int for value in self.lut))

    def test_bounds(self):
        self.assertGreaterEqual(min(self.lut), 0)
        self.assertLessEqual(max(self.lut), DAC_MAX)

    def test_reference_points(self):
        self.assertEqual(self.lut[0], MIDSCALE)
        self.assertEqual(self.lut[1024], DAC_MAX)
        self.assertEqual(self.lut[2048], MIDSCALE)
        self.assertEqual(self.lut[3072], 1)

    def test_half_period_symmetry(self):
        for k in range(LUT_DEPTH // 2):
            self.assertLessEqual(
                abs(self.lut[k] + self.lut[k + LUT_DEPTH // 2] - 2 * MIDSCALE),
                1,
            )

    def test_amplitude_parameter_is_used(self):
        flat = build_sine_lut(amplitude=0)
        self.assertEqual(len(flat), LUT_DEPTH)
        self.assertTrue(all(value == MIDSCALE for value in flat))
        self.assertEqual(build_sine_lut(AMPLITUDE), self.lut)

    def test_clamping_at_full_scale(self):
        lut = build_sine_lut(amplitude=MIDSCALE)
        self.assertEqual(max(lut), DAC_MAX)
        self.assertEqual(min(lut), 0)


if __name__ == "__main__":
    unittest.main()
