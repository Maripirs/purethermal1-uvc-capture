"""Unit tests for uvc-radiometry.py. They need no camera, no libuvc and no OpenCV.

Run from this directory with: python3 -m unittest -v
"""

import ctypes
import importlib.util
import io
import os
import queue
import sys
import unittest
from unittest import mock

try:
  import numpy  # noqa: F401  uvc-radiometry.py needs NumPy
except ImportError:
  numpy = None


def load_radiometry():
  """Import uvc-radiometry.py with libuvc and OpenCV mocked."""
  path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uvc-radiometry.py")
  spec = importlib.util.spec_from_file_location("uvc_radiometry", path)
  module = importlib.util.module_from_spec(spec)
  with mock.patch.object(ctypes.cdll, "LoadLibrary", return_value=mock.MagicMock()), \
       mock.patch.dict(sys.modules, {"cv2": mock.MagicMock()}):
    spec.loader.exec_module(module)
  return module


radiometry = load_radiometry() if numpy else None


class FakeClock(object):
  def __init__(self):
    self.now = 0.0

  def __call__(self):
    return self.now


@unittest.skipIf(numpy is None, "needs NumPy")
class DroppedFramesTest(unittest.TestCase):

  def test_counts_every_frame_and_reports_once_per_interval(self):
    clock, out = FakeClock(), io.StringIO()
    dropped = radiometry.DroppedFrames(interval=5.0, clock=clock, out=out)
    dropped.add(100, 38400)
    clock.now = 1.0
    dropped.add(100, 38400)
    clock.now = 5.0
    dropped.add(200, 38400)
    self.assertEqual(dropped.count, 3)
    lines = out.getvalue().splitlines()
    self.assertEqual(lines, ["dropped a frame of 100 bytes, expected 38400 (1 dropped so far)",
                             "dropped a frame of 200 bytes, expected 38400 (3 dropped so far)"])


@unittest.skipIf(numpy is None, "needs NumPy")
class FrameCallbackTest(unittest.TestCase):

  def test_wrong_size_frame_is_counted_not_queued(self):
    frame = radiometry.uvc_frame(width=160, height=120, data_bytes=1000)
    with mock.patch.object(radiometry, "dropped_frames") as dropped:
      radiometry.py_frame_callback(ctypes.pointer(frame), None)
    dropped.add.assert_called_once_with(1000, 38400)
    self.assertTrue(radiometry.q.empty())


@unittest.skipIf(numpy is None, "needs NumPy")
class CheckMacosStreamingTest(unittest.TestCase):

  def check(self, allow, usb_version=(1, 0, 30), system="Darwin"):
    err = io.StringIO()
    with mock.patch.object(sys, "stderr", err):
      ok = radiometry.check_macos_streaming(allow, system, "26.6.2", "25.6.0", usb_version)
    return ok, err.getvalue()

  def test_stops_without_the_override(self):
    ok, err = self.check(False)
    self.assertFalse(ok)
    self.assertIn("--allow-macos-crash-risk", err)

  def test_override_streams_with_a_warning(self):
    ok, err = self.check(True)
    self.assertTrue(ok)
    self.assertIn("may crash macOS", err)

  def test_safe_libusb(self):
    self.assertEqual(self.check(False, usb_version=(1, 0, 27)), (True, ""))

  def test_not_macos(self):
    self.assertEqual(self.check(False, system="Linux"), (True, ""))

  def test_flag_parses(self):
    with mock.patch.object(radiometry, "colormap_names", return_value=[]):
      self.assertTrue(radiometry.parse_args(["--allow-macos-crash-risk"]).allow_macos_crash_risk)
      self.assertFalse(radiometry.parse_args([]).allow_macos_crash_risk)


@unittest.skipIf(numpy is None, "needs NumPy")
class GainTest(unittest.TestCase):

  def parse(self, argv):
    with mock.patch.object(radiometry, "colormap_names", return_value=[]):
      return radiometry.parse_args(argv)

  def test_flag_parses(self):
    self.assertEqual(self.parse(["--gain", "low"]).gain, "low")
    self.assertIsNone(self.parse([]).gain)

  def test_rejects_other_values(self):
    with mock.patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
      self.parse(["--gain", "medium"])

  def apply(self, choice, result):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(radiometry, "set_gain_mode", return_value=result) as set_gain_mode, \
         mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
      ok = radiometry.apply_gain("devh", choice)
    return ok, set_gain_mode, out.getvalue(), err.getvalue()

  def test_sets_the_mode_with_an_ffc(self):
    for choice, mode in (("high", 0), ("low", 1), ("auto", 2)):
      ok, set_gain_mode, out, _ = self.apply(choice, 0)
      self.assertTrue(ok)
      set_gain_mode.assert_called_once_with("devh", mode)
    self.assertEqual(out, "gain mode set to Auto (ran an FFC)\n")

  def test_failure(self):
    ok, _, out, err = self.apply("low", -9)
    self.assertFalse(ok)
    self.assertEqual(out, "")
    self.assertIn("could not set the gain mode to Low", err)


@unittest.skipIf(numpy is None, "needs NumPy")
class QuitKeyTest(unittest.TestCase):

  def test_keys(self):
    self.assertTrue(radiometry.is_quit_key(27))
    self.assertTrue(radiometry.is_quit_key(ord("q")))
    self.assertTrue(radiometry.is_quit_key(0x100000 | ord("q")))  # only the low byte counts
    self.assertFalse(radiometry.is_quit_key(-1))
    self.assertFalse(radiometry.is_quit_key(ord("a")))


class EmptyQueue(object):
  """A queue that never has a frame; each wait advances the fake clock."""

  def __init__(self, clock):
    self.clock = clock
    self.waits = []

  def get(self, block, timeout):
    self.waits.append(timeout)
    self.clock.now += timeout
    raise queue.Empty


@unittest.skipIf(numpy is None, "needs NumPy")
class GetFrameTest(unittest.TestCase):

  def test_returns_a_queued_frame(self):
    q = queue.Queue()
    q.put("frame")
    self.assertEqual(radiometry.get_frame(q, 10), "frame")

  def test_gives_up_after_the_timeout_in_short_waits(self):
    clock = FakeClock()
    q = EmptyQueue(clock)
    self.assertIsNone(radiometry.get_frame(q, 2, poll=0.5, clock=clock))
    self.assertEqual(q.waits, [0.5, 0.5, 0.5, 0.5])

  def test_message_with_and_without_dropped_frames(self):
    self.assertEqual(radiometry.no_frames_message(10, 0),
                     "No frames received in 10 seconds. libuvc did not deliver any frames.")
    self.assertIn("7 frames were dropped", radiometry.no_frames_message(10, 7))


if __name__ == "__main__":
  unittest.main()
