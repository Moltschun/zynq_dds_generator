import unittest

from model.dds import (
    ACC_MASK,
    ACC_WIDTH,
    LUT_DEPTH,
    MIDSCALE,
    PHASE_WIDTH,
    DDSCore,
    build_sine_lut,
    dds_output,
    ftw_from_freq,
    phase_accumulator,
)


class TestPhaseAccumulatorAndOutput(unittest.TestCase):
    def test_accumulator_wraps_modulo_2_pow_32(self):
        phases = phase_accumulator(0x80000000, 4)
        self.assertEqual(phases, [0, 0x80000000, 0, 0x80000000])

    def test_dds_output_matches_free_running_core(self):
        ftw = 1 << 20
        core = DDSCore()
        core.step(enable=False, ftw_we=True, ftw_in=ftw)
        expected = dds_output(ftw, 16)
        actual = []
        for _ in range(16):
            code, _ = core.step(enable=True)
            actual.append(code)
        self.assertEqual(actual, expected)


class TestDDSCore(unittest.TestCase):
    def test_reset_state(self):
        core = DDSCore()
        core.step(enable=False, ftw_we=True, ftw_in=1 << 20)
        code, sync = core.step(rst=True, enable=True, ftw_we=True, ftw_in=1 << 20)
        self.assertEqual((code, sync), (MIDSCALE, 0))
        self.assertEqual(core.phase_acc, 0)
        self.assertEqual(core.active_ftw, 0)
        self.assertEqual(core.dac_code, MIDSCALE)
        self.assertEqual(core.sync, 0)

    def test_disabled_holds_phase_and_output(self):
        core = DDSCore()
        ftw = 1 << 20
        core.step(enable=False, ftw_we=True, ftw_in=ftw)
        core.step(enable=True)
        phase_before = core.phase_acc
        self.assertEqual(phase_before, ftw)

        code, sync = core.step(enable=False)
        self.assertEqual((code, sync), (MIDSCALE, 0))
        self.assertEqual(core.phase_acc, phase_before)

        code, sync = core.step(enable=False, ftw_we=True, ftw_in=2 << 20)
        self.assertEqual((code, sync), (MIDSCALE, 0))
        self.assertEqual(core.phase_acc, phase_before)
        self.assertEqual(core.active_ftw, 2 << 20)

    def test_first_enabled_sample_and_initial_phase(self):
        core = DDSCore()
        ftw = 1 << 20
        core.step(enable=False, ftw_we=True, ftw_in=ftw)
        code, sync = core.step(enable=True)
        self.assertEqual((code, sync), (MIDSCALE, 1))
        self.assertEqual(core.phase_acc, ftw)

    def test_write_and_enable_same_edge_uses_old_ftw(self):
        core = DDSCore()
        code, sync = core.step(enable=True, ftw_we=True, ftw_in=1 << 20)
        self.assertEqual((code, sync), (MIDSCALE, 1))
        self.assertEqual(core.phase_acc, 0)
        self.assertEqual(core.active_ftw, 1 << 20)

    def test_lut_index_advances_one_per_sample(self):
        core = DDSCore()
        lut = build_sine_lut()
        ftw = 1 << 20
        core.step(enable=False, ftw_we=True, ftw_in=ftw)
        for k in range(16):
            code, _ = core.step(enable=True)
            self.assertEqual(code, lut[k])

    def test_accumulator_wrap_and_sync(self):
        core = DDSCore()
        ftw = 0x80000000
        core.step(enable=False, ftw_we=True, ftw_in=ftw)
        expected = [
            (MIDSCALE, 1),
            (MIDSCALE, 0),
            (MIDSCALE, 1),
        ]
        for result in expected:
            self.assertEqual(core.step(enable=True), result)

    def test_sync_matches_phase_msb_and_output_alignment(self):
        core = DDSCore()
        lut = build_sine_lut()
        ftw = ftw_from_freq(1_000)
        core.step(enable=False, ftw_we=True, ftw_in=ftw)
        phase = 0

        for _ in range(10_000):
            code, sync = core.step(enable=True)
            self.assertEqual(code, lut[phase >> (ACC_WIDTH - PHASE_WIDTH)])
            self.assertEqual(sync, 1 if ((phase >> (ACC_WIDTH - 1)) & 1) == 0 else 0)
            phase = (phase + ftw) & ACC_MASK

    def test_ftw_update_is_phase_continuous(self):
        core = DDSCore()
        ftw_old = 1 << 20
        ftw_new = 4 << 20
        core.step(enable=False, ftw_we=True, ftw_in=ftw_old)
        core.step(enable=True)
        core.step(enable=True)
        phase_before_write = core.phase_acc

        core.step(enable=True, ftw_we=True, ftw_in=ftw_new)
        self.assertEqual(core.phase_acc, (phase_before_write + ftw_old) & ACC_MASK)
        self.assertEqual(core.active_ftw, ftw_new)

        phase_after_write = core.phase_acc
        core.step(enable=True)
        self.assertEqual(core.phase_acc, (phase_after_write + ftw_new) & ACC_MASK)

    def test_back_to_back_ftw_writes(self):
        core = DDSCore()
        ftws = [1 << 20, 2 << 20, 3 << 20, 4 << 20]
        core.step(enable=False, ftw_we=True, ftw_in=ftws[0])
        core.step(enable=True)

        for value in ftws[1:]:
            old_phase = core.phase_acc
            old_ftw = core.active_ftw
            core.step(enable=True, ftw_we=True, ftw_in=value)
            self.assertEqual(core.phase_acc, (old_phase + old_ftw) & ACC_MASK)
            self.assertEqual(core.active_ftw, value)

    def test_zero_ftw_holds_midscale_with_sync_high(self):
        core = DDSCore()
        for _ in range(8):
            code, sync = core.step(enable=True)
            self.assertEqual((code, sync), (MIDSCALE, 1))
        self.assertEqual(core.phase_acc, 0)

    def test_invalid_ftw_write_rejected(self):
        core = DDSCore()
        with self.assertRaises(ValueError):
            core.step(enable=True, ftw_we=True, ftw_in=1 << ACC_WIDTH)
        with self.assertRaises(ValueError):
            core.step(enable=True, ftw_we=True, ftw_in=-1)

    def test_custom_lut_is_used(self):
        lut = [i for i in range(LUT_DEPTH)]
        core = DDSCore(lut=lut)
        code, sync = core.step(enable=True)
        self.assertEqual((code, sync), (0, 1))

    def test_phase_width_matches_lut_depth(self):
        self.assertEqual(1 << PHASE_WIDTH, LUT_DEPTH)


if __name__ == "__main__":
    unittest.main()
