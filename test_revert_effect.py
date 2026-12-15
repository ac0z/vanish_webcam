import unittest
from unittest.mock import patch

import numpy as np

if __package__:
    from . import revert_effect as revert
else:
    import revert_effect as revert


def frame(value, shape=(180, 320, 3)):
    return np.full(shape, value, dtype=np.uint8)


class RevertEffectTests(unittest.TestCase):
    def setUp(self):
        self.effect = revert.RevertEffect()
        self.live = frame(255)

    def test_trigger_requires_recent_history(self):
        self.assertFalse(self.effect.trigger(1))
        self.effect.push(frame(30), 1)
        self.assertFalse(self.effect.trigger(1))
        self.effect.push(frame(60), 2)
        self.assertFalse(self.effect.trigger(8))
        self.assertIs(self.effect.render(self.live, 8), self.live)

    def test_reverse_uses_timestamps_and_returns_to_live(self):
        original = frame(78)
        for now, sample in [(1, frame(10)), (2, frame(40)), (4, original), (4.1, frame(88)), (7, frame(150))]:
            self.effect.push(sample, now)
        original.fill(0)  # The capture driver may reuse the same input buffer.
        self.assertTrue(self.effect.trigger(7))
        self.assertTrue(self.effect.playing)
        self.assertFalse(self.effect.trigger(7.2))
        self.effect.push(self.live, 7.3)
        for now, expected in [(7, 150), (9.9, 88), (10, 78), (11.5, 40)]:
            replay = self.effect.render(self.live, now)
            self.assertEqual(int(replay[0, 0, 0]), expected)
            self.assertGreater(int(replay.max()), expected)  # Countdown is visible.
        self.assertAlmostEqual(int(self.effect.render(self.live, 11.89)[0, 0, 0]), 148, delta=1)
        self.assertIs(self.effect.render(self.live, 12), self.live)
        self.assertFalse(self.effect.playing)
        self.assertFalse(self.effect.trigger(12))
        np.testing.assert_array_equal(self.live, frame(255))

    def test_reset_clears_history_and_cancels_playback(self):
        for now in (0, 1):
            self.effect.push(self.live, now)
        self.assertTrue(self.effect.trigger(1))
        self.effect.reset()
        self.assertFalse(self.effect.playing)
        self.assertFalse(self.effect.trigger(1))
        self.assertIs(self.effect.render(self.live, 1), self.live)

    def test_time_and_byte_bounds(self):
        for i in range(601):
            self.effect.push(self.live, i / 100)
        self.assertLessEqual(len(self.effect._frames), revert.MAX_FPS * revert.REVERT_SECONDS + 1)
        self.assertGreaterEqual(self.effect._frames[0][0], 1)
        with patch.object(revert, "MAX_BYTES", 2 * self.effect._frames[-1][1].nbytes):
            self.effect.push(self.live, 6.1)
            self.assertEqual(len(self.effect._frames), 2)
            self.assertLessEqual(self.effect._size, revert.MAX_BYTES)

    def test_restore_output_size_and_cancel_on_resolution_change(self):
        with patch.object(revert, "MAX_PIXELS", 10000):
            self.effect.push(self.live, 1)
            self.effect.push(self.live, 2)
        self.assertTrue(self.effect.trigger(2))
        self.assertEqual(self.effect.render(self.live, 2).shape, self.live.shape)
        smaller = frame(60, (90, 160, 3))
        self.assertIs(self.effect.render(smaller, 2.1), smaller)
        self.assertFalse(self.effect.playing)


if __name__ == "__main__":
    unittest.main()
