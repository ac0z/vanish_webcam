"""Exercise the actual effect loop with synthetic images and in-memory camera sinks."""

from contextlib import ExitStack
from unittest import TestCase
from unittest.mock import Mock, patch

import cv2
import numpy as np

import vanish_cam as app
from live_effects import LiveEffects
from test_video_output import arguments


class LiveTests(TestCase):
    def setUp(self):
        self.room = np.full((180, 320, 3), 37, np.uint8)
        self.frame = self.room.copy()
        self.frame[28:, 90:220] = (220, 145, 160)
        self.mask = Mock(return_value=(self.frame[:, :, 0] > 37).astype(np.float32))
        self.victory = Mock(return_value=False)

    def tick(self, t, frame=None):
        return self.fx.render(self.frame if frame is None else frame, t, self.mask, self.victory)

    def prepare(self, mode):
        self.fx = LiveEffects(mode)
        self.tick(0, self.room)
        self.tick(4, self.room)

    def test_matrix_gesture_return_and_release(self):
        self.prepare("matrix")
        self.victory.return_value = True
        self.tick(5)
        self.assertEqual(self.fx.phase, "exiting")
        self.assertFalse(np.array_equal(self.tick(6), self.frame))
        np.testing.assert_array_equal(self.tick(8), self.room)
        np.testing.assert_array_equal(self.tick(10), self.room)
        self.fx.key(ord("r"))
        self.tick(11)
        self.assertEqual(self.fx.phase, "entering")
        np.testing.assert_array_equal(self.tick(14), self.frame)
        self.tick(15)
        self.assertEqual(self.fx.phase, "ready")
        self.victory.return_value = False
        self.tick(16)
        self.victory.return_value = True
        self.tick(17)
        self.assertEqual(self.fx.phase, "exiting")
        self.assertEqual(self.mask.call_count, 3)

    def test_keyboard_missing_person_and_background_retry(self):
        self.prepare("matrix")
        self.fx.key(ord("v"))
        self.mask.return_value.fill(0)
        np.testing.assert_array_equal(self.tick(5), self.frame)
        self.assertEqual(self.fx.phase, "ready")
        self.assertTrue(self.fx.notice)
        self.fx.key(ord(" "))
        self.tick(6)
        self.assertEqual(self.fx.phase, "calibrating")
        self.assertIsNone(self.fx.background)
        self.tick(10)
        np.testing.assert_array_equal(self.fx.background, self.frame)

    def test_missing_person_during_return_keeps_room_and_restores_hint(self):
        self.prepare("matrix")
        self.fx.key(ord("v"))
        self.tick(5)
        self.tick(8)
        self.fx.key(ord("r"))
        self.mask.return_value.fill(0)
        np.testing.assert_array_equal(self.tick(9), self.room)
        self.assertTrue(self.fx.notice)
        np.testing.assert_array_equal(self.tick(12), self.room)
        self.assertFalse(self.fx.notice)
        self.assertEqual(self.fx.phase, "vanished")
        self.mask.return_value.fill(1)
        self.fx.key(ord("r"))
        self.tick(13)
        np.testing.assert_array_equal(self.tick(16), self.frame)
        self.assertEqual(self.fx.phase, "ready")

    def test_task_menu_reset_and_size_change(self):
        self.prepare("task")
        self.fx.key(ord("h"))
        self.fx.on_mouse(cv2.EVENT_RBUTTONDOWN, 10, 12, 0, None)
        self.assertFalse(np.array_equal(self.fx.preview(self.frame, True), self.frame))
        self.fx.on_mouse(cv2.EVENT_LBUTTONUP, 65, 86, 0, None)
        self.tick(5)
        self.assertEqual(self.fx.phase, "exiting")
        np.testing.assert_array_equal(self.tick(6.2), self.room)
        self.fx.key(ord("r"))
        np.testing.assert_array_equal(self.tick(6.3), self.frame)
        self.tick(7, self.room[::2, ::2])
        self.assertEqual(self.fx.phase, "calibrating")
        self.victory.assert_not_called()

    def test_switching_reuses_background_and_clears_replay(self):
        self.prepare("task")
        self.fx.key(ord("6"))
        self.tick(5)
        self.tick(6)
        self.fx.key(ord("v"))
        self.tick(7)
        self.assertTrue(self.fx.replay.playing)
        self.fx.key(ord("7"))
        self.assertFalse(self.fx.replay.playing)
        self.assertEqual(self.fx.phase, "ready")
        np.testing.assert_array_equal(self.fx.background, self.room)
        self.fx.key(ord("8"))
        self.assertEqual(self.fx.mode, "task")
        self.fx.key(ord("6"))
        self.assertFalse(self.fx.replay.trigger(7.1))

    def test_picker_and_cli_agree(self):
        for number, mode in enumerate(("revert", "matrix", "task"), 6):
            with self.subTest(mode=mode), ExitStack() as stack:
                stack.enter_context(patch("sys.argv", ["vanish_cam.py", "--mode", mode]))
                self.assertEqual(app.parse_args().mode, mode)
                for method in ("namedWindow", "setMouseCallback", "imshow", "destroyWindow"):
                    stack.enter_context(patch.object(cv2, method))
                stack.enter_context(patch.object(cv2, "getWindowProperty", return_value=1))
                stack.enter_context(patch.object(cv2, "waitKey", return_value=ord(str(number))))
                self.assertEqual(app.choose_mode(), mode)

    def test_same_camera_for_all_three_and_no_context_menu_in_output(self):
        capture = Mock()
        camera = Mock(width=320, height=180)
        segmenter, recognizer = Mock(), Mock()
        # Replay -> Matrix, calibrate, switch to Task, open menu and accept.
        times = [0, 0, .1, .4, 1, 5, 5.2, 5.4, 5.5, 6.8, 7]
        keys = iter([0, ord("7"), 0, ord("8"), "open", "accept", 0, ord("r"), ord("q")])
        capture.read.side_effect = [(True, f) for f in
                                    [self.frame, self.frame, self.room, self.room] + [self.frame] * 5]
        out, local = [], []
        camera.send.side_effect = lambda frame: out.append(frame.copy())

        def key(_):
            event = next(keys)
            if event in ("open", "accept"):
                callback = mouse.call_args.args[1]
                if event == "open":
                    callback(cv2.EVENT_RBUTTONDOWN, 10, 12, 0, None)
                else:
                    callback(cv2.EVENT_LBUTTONUP, 65, 86, 0, None)
                return 255
            return event

        with ExitStack() as stack:
            for method in ("namedWindow", "resizeWindow", "destroyAllWindows"):
                stack.enter_context(patch.object(cv2, method))
            mouse = stack.enter_context(patch.object(cv2, "setMouseCallback"))
            stack.enter_context(patch.object(cv2, "waitKey", side_effect=key))
            stack.enter_context(patch.object(cv2, "getWindowProperty", return_value=1))
            stack.enter_context(patch.object(cv2, "imshow", side_effect=lambda _, f: local.append(f.copy())))
            stack.enter_context(patch.object(app.time, "perf_counter", side_effect=times))
            stack.enter_context(patch.object(app, "download_models"))
            stack.enter_context(patch.object(app, "person_mask", return_value=self.mask()))
            models = stack.enter_context(patch.object(app, "create_tasks", return_value=(segmenter, recognizer)))
            source = stack.enter_context(patch.object(app, "open_camera", return_value=capture))
            target = stack.enter_context(patch.object(app, "open_virtual_camera", return_value=camera))
            with ExitStack() as resources:
                app.run_camera(arguments(mode="revert"), resources, "revert")
        source.assert_called_once()
        target.assert_called_once()
        models.assert_called_once()
        self.assertEqual(len(out), 9)
        np.testing.assert_array_equal(out[5], self.frame)
        self.assertFalse(np.array_equal(local[5][70:], out[5][70:]))
        np.testing.assert_array_equal(out[7], self.room)
        np.testing.assert_array_equal(out[8], self.frame)
        for resource in (segmenter, recognizer, camera):
            resource.close.assert_called_once()
        capture.release.assert_called_once()
