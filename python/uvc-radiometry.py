#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import platform
import sys
import time

try:
  from uvctypes import *
except ImportError as e:
  print("Could not import uvctypes ({0}). Keep uvctypes.py in the same directory as this script.".format(e))
  sys.exit(1)

import cv2
import numpy as np
from queue import Empty, Queue

BUF_SIZE = 2
q = Queue(BUF_SIZE)

# Seconds to wait for a frame before giving up, unless --timeout says otherwise.
DEFAULT_FRAME_TIMEOUT = 10

class DroppedFrames(object):
  """Count frames whose size does not match a Y16 frame, reporting at most once per interval."""

  def __init__(self, interval=5.0, clock=time.monotonic, out=None):
    self.count = 0
    self.interval = interval
    self.clock = clock
    self.out = out
    self.next_report = None

  def add(self, size, expected):
    self.count += 1
    now = self.clock()
    if self.next_report is None or now >= self.next_report:
      print("dropped a frame of {0} bytes, expected {1} ({2} dropped so far)".format(size, expected, self.count),
            file=self.out or sys.stderr)
      self.next_report = now + self.interval

dropped_frames = DroppedFrames()

def py_frame_callback(frame, userptr):

  expected = 2 * frame.contents.width * frame.contents.height
  if frame.contents.data_bytes != expected:
    dropped_frames.add(frame.contents.data_bytes, expected)
    return

  array_pointer = cast(frame.contents.data, POINTER(c_uint16 * (frame.contents.width * frame.contents.height)))
  # Copy the frame: libuvc reuses its buffer for the next frame once this
  # callback returns.
  data = np.frombuffer(
    array_pointer.contents, dtype=np.dtype(np.uint16)
  ).reshape(
    frame.contents.height, frame.contents.width
  ).copy()

  if not q.full():
    q.put(data)

PTR_PY_FRAME_CALLBACK = CFUNCTYPE(None, POINTER(uvc_frame), c_void_p)(py_frame_callback)

def ktof(val):
  return (1.8 * ktoc(val) + 32.0)

def ktoc(val):
  return (val - 27315) / 100.0

DISPLAY_WIDTH = 640

def display_size(width, height, display_width=DISPLAY_WIDTH):
  """Scale a frame to display_width pixels wide, keeping its aspect ratio."""
  return display_width, max(1, round(display_width * height / width))

def colormap_names():
  return sorted(name[len("COLORMAP_"):].lower() for name in dir(cv2) if name.startswith("COLORMAP_"))

def raw_to_8bit(data, colormap=None):
  cv2.normalize(data, data, 0, 65535, cv2.NORM_MINMAX)
  np.right_shift(data, 8, data)
  gray = np.uint8(data)
  if colormap is not None:
    return cv2.applyColorMap(gray, colormap)
  return cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)

def display_temperature(img, val_k, loc, color):
  val = ktof(val_k)
  cv2.putText(img,"{0:.1f} degF".format(val), loc, cv2.FONT_HERSHEY_SIMPLEX, 0.75, color, 2)
  x, y = loc
  cv2.line(img, (x - 2, y), (x + 2, y), color, 1)
  cv2.line(img, (x, y - 2), (x, y + 2), color, 1)

def get_frame(queue, timeout, poll=0.5, clock=time.monotonic):
  """Return the next frame from queue, or None if none arrives within timeout seconds."""
  deadline = clock() + timeout
  while True:
    remaining = deadline - clock()
    if remaining <= 0:
      return None
    try:
      return queue.get(True, min(poll, remaining))
    except Empty:
      pass

def no_frames_message(timeout, dropped):
  message = "No frames received in {0:g} seconds.".format(timeout)
  if dropped:
    return message + " {0} frames were dropped because their size did not match the Y16 frame size.".format(dropped)
  return message + " libuvc did not deliver any frames."

def check_macos_streaming(allow, system=None, mac_version=None, darwin_release=None, usb_version=None):
  """Return True if streaming may go ahead, printing why if it may not."""
  if system is None:
    system = platform.system()
  if system != 'Darwin':
    return True
  if mac_version is None:
    mac_version = platform.mac_ver()[0]
  if darwin_release is None:
    darwin_release = platform.release()
  if usb_version is None:
    usb_version = libusb_version()
  risk = macos_streaming_risk(system, mac_version, darwin_release, usb_version)
  if risk is None:
    return True
  if allow:
    print(risk, file=sys.stderr)
    print("Streaming anyway because of --allow-macos-crash-risk.", file=sys.stderr)
    return True
  print(risk, file=sys.stderr)
  print("Not streaming. uvc-deviceinfo.py does not stream. To stream anyway, save your work and run again"
        " with --allow-macos-crash-risk.", file=sys.stderr)
  return False

QUIT_KEYS = (27, ord("q"))  # Esc, q

def is_quit_key(key):
  """True for a cv2.waitKey() result that should close the window."""
  return key != -1 and (key & 0xFF) in QUIT_KEYS

class WindowWatch(object):
  """Tell when the user has closed an image window, for example with its close button.

  Some OpenCV GUI backends cannot report whether a window is visible and
  return -1. A window counts as closed only after it has once reported
  itself visible, so with those backends only Esc or q closes it.
  """

  def __init__(self, name):
    self.name = name
    self.seen = False

  def closed(self):
    try:
      visible = cv2.getWindowProperty(self.name, cv2.WND_PROP_VISIBLE) >= 1
    except cv2.error:
      visible = False
    if visible:
      self.seen = True
      return False
    return self.seen

# --gain choices, in the order the help lists them.
GAIN_CHOICES = {
  "high": GAIN_MODE_HIGH,
  "low": GAIN_MODE_LOW,
  "auto": GAIN_MODE_AUTO,
}

def apply_gain(devh, choice):
  """Set the gain mode named by --gain and run an FFC. Returns True on success."""
  mode = GAIN_CHOICES[choice]
  if set_gain_mode(devh, mode) != 0:
    print("Not streaming: could not set the gain mode to {0}.".format(gain_mode_name(mode)), file=sys.stderr)
    return False
  print("gain mode set to {0} (ran an FFC)".format(gain_mode_name(mode)))
  return True

def parse_args(argv=None):
  parser = argparse.ArgumentParser(
    description="Stream raw Y16 frames from a PureThermal board through libuvc and mark the coldest and"
                " hottest points. Close the image window, or click it and press Esc or q, to exit.")
  parser.add_argument("--colormap", choices=colormap_names(),
                      help="show the image with an OpenCV color map instead of in grayscale")
  parser.add_argument("--timeout", type=float, default=DEFAULT_FRAME_TIMEOUT, metavar="SECONDS",
                      help="exit with an error if no frame arrives for this long (default: %(default)g)")
  parser.add_argument("--allow-macos-crash-risk", action="store_true",
                      help="stream on macOS 26 or later even with a libusb version that may crash macOS"
                           " (save your work first)")
  parser.add_argument("--gain", choices=list(GAIN_CHOICES),
                      help="set the Lepton's gain mode and run an FFC before streaming"
                           " (default: leave the gain mode as it is)")
  return parser.parse_args(argv)

def main(argv=None):
  args = parse_args(argv)
  colormap = getattr(cv2, "COLORMAP_" + args.colormap.upper()) if args.colormap else None

  if not check_macos_streaming(args.allow_macos_crash_risk):
    return 1

  ctx = POINTER(uvc_context)()

  res = libuvc.uvc_init(byref(ctx), 0)
  if res < 0:
    print(format_uvc_error("uvc_init", res))
    exit(1)

  try:
    devh = open_purethermal_or_exit(ctx)

    try:
      print_device_info(devh)
      if args.gain and not apply_gain(devh, args.gain):
        exit(1)
      print_device_formats(devh)

      y16_format = uvc_find_format_by_guid(devh, VS_FMT_GUID_Y16)
      frame_formats = uvc_get_frame_formats_by_guid(devh, VS_FMT_GUID_Y16)
      if len(frame_formats) == 0:
        print("device does not support Y16")
        exit(1)

      ctrl, frame_format = get_y16_stream_ctrl(devh, y16_format, frame_formats[0])
      if ctrl is None:
        print("libuvc did not accept the Y16 format at {0}x{1} with any of the frame format values {2}."
              " Check that libuvc is version 0.0.6 or later, or the groupgets/libuvc fork.".format(
              frame_formats[0].wWidth, frame_formats[0].wHeight, UVC_FRAME_FORMAT_Y16_CANDIDATES))
        exit(1)
      print("streaming Y16 {0}x{1} (libuvc frame format value {2})".format(
        frame_formats[0].wWidth, frame_formats[0].wHeight, frame_format))

      res = libuvc.uvc_start_streaming(devh, byref(ctrl), PTR_PY_FRAME_CALLBACK, None, 0)
      if res < 0:
        print(format_uvc_error("uvc_start_streaming", res))
        exit(1)

      status = 0
      window = WindowWatch('Lepton Radiometry')
      try:
        try:
          while True:
            data = get_frame(q, args.timeout)
            if data is None:
              print(no_frames_message(args.timeout, dropped_frames.count), file=sys.stderr)
              status = 1
              break
            height, width = data.shape
            data = cv2.resize(data, display_size(width, height))
            minVal, maxVal, minLoc, maxLoc = cv2.minMaxLoc(data)
            img = raw_to_8bit(data, colormap)
            display_temperature(img, minVal, minLoc, (255, 0, 0))
            display_temperature(img, maxVal, maxLoc, (0, 0, 255))
            cv2.imshow('Lepton Radiometry', img)
            if is_quit_key(cv2.waitKey(1)) or window.closed():
              break
        except KeyboardInterrupt:
          pass

        cv2.destroyAllWindows()
      finally:
        libuvc.uvc_stop_streaming(devh)

      if status == 0:
        print("done")
    finally:
      libuvc.uvc_close(devh)
  finally:
    libuvc.uvc_exit(ctx)
  return status

if __name__ == '__main__':
  sys.exit(main())
