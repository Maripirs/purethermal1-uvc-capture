"""Unit tests for opencv-capture.py. They need no camera and no OpenCV.

Run from this directory with: python3 -m unittest -v
"""

import importlib.util
import os
import sys
import unittest
from unittest import mock


def load_opencv_capture(cv2):
    """Import opencv-capture.py with OpenCV replaced by cv2."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "opencv-capture.py")
    spec = importlib.util.spec_from_file_location("opencv_capture", path)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {"cv2": cv2}):
        spec.loader.exec_module(module)
    return module


class FakeCapture(object):
    def __init__(self, size):
        self.size = size
        self.released = False

    def isOpened(self):
        return self.size is not None

    def get(self, prop):
        return self.size[0] if prop == "width" else self.size[1]

    def release(self):
        self.released = True


def fake_cv2(sizes):
    """An OpenCV stand-in whose camera index i has frame size sizes.get(i), None if absent."""
    cv2 = mock.MagicMock()
    cv2.CAP_PROP_FRAME_WIDTH = "width"
    cv2.CAP_PROP_FRAME_HEIGHT = "height"
    cv2.opened = {}
    cv2.error = type("error", (Exception,), {})

    def video_capture(index, api):
        cv2.opened[index] = FakeCapture(sizes.get(index))
        return cv2.opened[index]
    cv2.VideoCapture.side_effect = video_capture
    return cv2


class TestCameraChoice(unittest.TestCase):
    def test_skips_a_webcam_and_opens_the_board(self):
        cv2 = fake_cv2({2: (1920, 1080), 1: (160, 120), 0: (1280, 720)})
        module = load_opencv_capture(cv2)
        with mock.patch("builtins.print"):
            cap = module.OpenCvCapture()
        self.assertIs(cap.cv2_cap, cv2.opened[1])
        self.assertTrue(cv2.opened[2].released)
        self.assertNotIn(0, cv2.opened)

    def test_lepton_2_width(self):
        cv2 = fake_cv2({0: (80, 60)})
        module = load_opencv_capture(cv2)
        with mock.patch("builtins.print"):
            cap = module.OpenCvCapture()
        self.assertIs(cap.cv2_cap, cv2.opened[0])

    def test_only_a_webcam_reports_camera_not_found(self):
        cv2 = fake_cv2({0: (1280, 720)})
        module = load_opencv_capture(cv2)
        with mock.patch("builtins.print") as printed, self.assertRaises(SystemExit):
            module.OpenCvCapture()
        self.assertTrue(any("Camera not found!" in str(c) for c in printed.call_args_list))

    def test_index_skips_the_size_check(self):
        cv2 = fake_cv2({0: (1280, 720)})
        module = load_opencv_capture(cv2)
        with mock.patch("builtins.print"):
            cap = module.OpenCvCapture(0)
        self.assertIs(cap.cv2_cap, cv2.opened[0])


class TestWindowWatch(unittest.TestCase):
    def watch(self, values):
        cv2 = fake_cv2({})
        cv2.getWindowProperty.side_effect = values
        return load_opencv_capture(cv2).WindowWatch("lepton")

    def test_open_window(self):
        watch = self.watch([1.0, 1.0])
        self.assertFalse(watch.closed())
        self.assertFalse(watch.closed())

    def test_closed_after_shown(self):
        watch = self.watch([1.0, 0.0])
        self.assertFalse(watch.closed())
        self.assertTrue(watch.closed())

    def test_closed_window_raises(self):
        cv2 = fake_cv2({})
        cv2.getWindowProperty.side_effect = [1.0, cv2.error("NULL window")]
        watch = load_opencv_capture(cv2).WindowWatch("lepton")
        self.assertFalse(watch.closed())
        self.assertTrue(watch.closed())

    def test_backend_without_visible_property(self):
        # Some GUI backends always return -1: the window never counts as closed.
        watch = self.watch([-1.0, -1.0, -1.0])
        self.assertFalse(watch.closed())
        self.assertFalse(watch.closed())
        self.assertFalse(watch.closed())


if __name__ == "__main__":
    unittest.main()
