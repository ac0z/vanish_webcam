import unittest

import cv2
import numpy as np

from task_effect import EFFECT_SECONDS, TaskEffect, render_exit


class TaskMenuTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.full((360, 640, 3), 88, np.uint8)
        self.menu = TaskEffect(640, 360)

    def test_right_click_and_hover_only_affect_the_preview(self):
        original = self.frame.copy()
        self.menu.on_mouse(cv2.EVENT_RBUTTONDOWN, 50, 40, 0, None)
        opened = self.menu.preview(self.frame)
        self.assertFalse(np.array_equal(opened, original))
        self.menu.on_mouse(cv2.EVENT_MOUSEMOVE, 150, 111, 0, None)
        hovered = self.menu.preview(self.frame)
        self.assertFalse(np.array_equal(hovered, opened))
        np.testing.assert_array_equal(self.frame, original)
        np.testing.assert_array_equal(hovered[:40], original[:40])
        self.assertFalse(self.menu.consume_request())
        self.menu.on_mouse(cv2.EVENT_LBUTTONUP, 150, 111, 0, None)
        self.assertTrue(self.menu.consume_request())
        self.assertFalse(self.menu.consume_request())
        np.testing.assert_array_equal(self.menu.preview(self.frame), original)

    def test_cancel_outside_header_and_reset_cannot_end_task(self):
        for x, y in ((150, 151), (600, 330), (150, 65)):
            with self.subTest(x=x, y=y):
                self.menu.on_mouse(cv2.EVENT_RBUTTONDOWN, 50, 40, 0, None)
                self.menu.on_mouse(cv2.EVENT_LBUTTONUP, x, y, 0, None)
                self.assertFalse(self.menu.consume_request())
                np.testing.assert_array_equal(self.menu.preview(self.frame), self.frame)
        self.menu.on_mouse(cv2.EVENT_RBUTTONDOWN, 50, 40, 0, None)
        self.menu.on_mouse(cv2.EVENT_LBUTTONUP, 150, 111, 0, None)
        self.menu.dismiss()
        self.assertFalse(self.menu.consume_request())

    def test_click_at_bottom_right_keeps_action_visible(self):
        for w, h in ((160, 90), (640, 360), (1920, 1080)):
            with self.subTest(w=w, h=h):
                menu = TaskEffect(w, h)
                frame = np.zeros((h, w, 3), np.uint8)
                menu.on_mouse(cv2.EVENT_RBUTTONDOWN, w - 1, h - 1, 0, None)
                self.assertTrue(menu.preview(frame).any())
                menu.on_mouse(cv2.EVENT_LBUTTONUP, w - menu.menu_width // 2,
                              h - menu.menu_height // 2, 0, None)
                self.assertTrue(menu.consume_request())


class TaskExitTests(unittest.TestCase):
    def setUp(self):
        self.room = np.full((120, 180, 3), 20, np.uint8)
        self.frame = self.room.copy()
        self.frame[8:112, 30:150] = (92, 145, 210)
        self.mask = np.zeros((120, 180), np.float32)
        self.mask[8:112, 30:150] = 1.0

    def test_silhouette_collapses_then_vanishes_without_altering_inputs(self):
        before = [arr.copy() for arr in (self.frame, self.room, self.mask)]
        args = self.frame, self.room, self.mask
        np.testing.assert_array_equal(render_exit(*args, 0), self.frame)
        middle = render_exit(*args, EFFECT_SECONDS * .5)
        self.assertEqual(middle.dtype, np.uint8)
        np.testing.assert_array_equal(middle[:25], self.room[:25])
        self.assertTrue(np.any(middle != self.room))
        line = render_exit(*args, EFFECT_SECONDS * .8)
        self.assertGreater(int(line[60, 90, 2]), 210)
        np.testing.assert_array_equal(line[70:], self.room[70:])
        np.testing.assert_array_equal(render_exit(*args, EFFECT_SECONDS), self.room)
        for actual, expected in zip(args, before):
            np.testing.assert_array_equal(actual, expected)

    def test_empty_mask_and_clipped_edges(self):
        self.mask.fill(0)
        np.testing.assert_array_equal(render_exit(self.frame, self.room, self.mask, .1), self.room)
        for y in (0, -1):
            self.mask[y, 0] = 1
            for t in (.1, .7, 1.0):
                output = render_exit(self.frame, self.room, self.mask, t)
                self.assertEqual(output.shape, self.room.shape)
            self.mask[y, 0] = 0
        with self.assertRaises(ValueError):
            render_exit(self.frame, self.room[:-1], self.mask, .5)
