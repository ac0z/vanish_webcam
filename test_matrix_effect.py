import unittest

import numpy as np

if __package__:
    from .matrix_effect import EFFECT_SECONDS, MatrixEffect
else:
    from matrix_effect import EFFECT_SECONDS, MatrixEffect


class MatrixEffectTests(unittest.TestCase):
    def setUp(self):
        self.mask = np.zeros((157, 285), np.float32)
        self.mask[12:151, 75:194] = 1
        self.mask[58:71, 104:132] = 0
        self.background = np.full((*self.mask.shape, 3), 64, np.uint8)
        self.frame = self.background.copy()
        self.frame[self.mask > 0] = (50, 100, 170)

    def test_captures_an_independent_snapshot_and_reverses_exactly(self):
        snapshot = self.frame.copy()
        effect = MatrixEffect(self.frame, self.mask)
        self.frame.fill(0)
        self.mask.fill(0)
        np.testing.assert_array_equal(effect.render(self.background, 0), snapshot)
        for t in (0, .6, 1.1, 2., EFFECT_SECONDS):
            forward = effect.render(self.background, t)
            reverse = effect.render(self.background, EFFECT_SECONDS - t, appearing=True)
            np.testing.assert_array_equal(forward, reverse)
        np.testing.assert_array_equal(effect.render(self.background, EFFECT_SECONDS), self.background)
        self.assertTrue(np.all(self.background == 64))

    def test_green_code_moves_down_the_body_without_filling_mask_holes(self):
        effect = MatrixEffect(self.frame, self.mask)
        early = effect.render(self.background, .52)
        later = effect.render(self.background, 1.75)
        self.assertTrue(np.any(early[12:36, :, 1] > 170))
        np.testing.assert_array_equal(early[128:], self.frame[128:])
        np.testing.assert_array_equal(later[:32], self.background[:32])
        self.assertTrue(np.any(later[128:, :, 1] > 170))
        for output in (early, later):
            np.testing.assert_array_equal(output[self.mask == 0], self.background[self.mask == 0])

    def test_missing_person_or_inconsistent_shapes_are_rejected(self):
        with self.assertRaises(ValueError):
            MatrixEffect(self.frame, self.mask * .1)
        with self.assertRaises(ValueError):
            MatrixEffect(self.frame, self.mask[:-1])
        effect = MatrixEffect(self.frame, self.mask)
        with self.assertRaises(ValueError):
            effect.render(self.background[:-1], .4)


if __name__ == "__main__":
    unittest.main()
