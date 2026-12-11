"""Unit tests for the helpers in uvctypes.py. They need no camera and no libuvc.

Run from this directory with: python3 -m unittest -v
"""

import contextlib
import ctypes
import io
import os
import unittest
from unittest import mock

# uvctypes loads libuvc when imported. Stand in a mock for the library.
with mock.patch.object(ctypes.cdll, "LoadLibrary", return_value=mock.MagicMock()):
  import uvctypes


class LibuvcCandidatesTest(unittest.TestCase):

  def test_linux(self):
    self.assertEqual(uvctypes.libuvc_candidates("Linux", {}, "/here"),
                     ["libuvc.so", "libuvc.so.0", os.path.join("/here", "libuvc.so"),
                      os.path.join("/here", "libuvc.so.0")])

  def test_macos_includes_homebrew_paths(self):
    self.assertEqual(uvctypes.libuvc_candidates("Darwin", {}, "/here"),
                     ["libuvc.dylib", "/opt/homebrew/lib/libuvc.dylib", "/usr/local/lib/libuvc.dylib",
                      os.path.join("/here", "libuvc.dylib")])

  def test_windows(self):
    candidates = uvctypes.libuvc_candidates("Windows", {}, "C:\\ex")
    self.assertEqual(candidates[:2], ["libuvc.dll", "uvc.dll"])
    self.assertEqual(len(candidates), 4)

  def test_env_override_comes_first(self):
    candidates = uvctypes.libuvc_candidates("Linux", {"LIBUVC_PATH": "/opt/libuvc.so"}, "/here")
    self.assertEqual(candidates[0], "/opt/libuvc.so")


class LoadLibuvcTest(unittest.TestCase):

  def test_falls_back_to_next_candidate(self):
    lib = object()

    def loader(name):
      if name == "libuvc.so.0":
        return lib
      raise OSError("not found")

    self.assertIs(uvctypes.load_libuvc("Linux", {}, "/here", loader), lib)

  def test_message_lists_candidates_and_hint(self):
    def loader(name):
      raise OSError("not found")

    with self.assertRaises(OSError) as cm:
      uvctypes.load_libuvc("Darwin", {}, "/here", loader)
    message = str(cm.exception)
    self.assertIn("/opt/homebrew/lib/libuvc.dylib", message)
    self.assertIn("brew install libuvc", message)
    self.assertIn("LIBUVC_PATH", message)


class FakeFormat(object):
  def __init__(self, index):
    self.bFormatIndex = index


class FakeFrame(object):
  wWidth = 160
  wHeight = 120
  dwDefaultFrameInterval = 1111111


def fake_stream_ctrl(accepted):
  """Build a uvc_get_stream_ctrl_format_size stand-in.

  accepted maps a frame format value to the bFormatIndex libuvc would pick.
  """
  calls = []

  def get_stream_ctrl(devh, ctrl_ref, value, width, height, fps):
    calls.append((value, width, height, fps))
    if value not in accepted:
      return -51  # UVC_ERROR_INVALID_MODE
    ctrl_ref._obj.bFormatIndex = accepted[value]
    return 0

  return get_stream_ctrl, calls


class Y16StreamCtrlTest(unittest.TestCase):

  def negotiate(self, accepted):
    get_stream_ctrl, calls = fake_stream_ctrl(accepted)
    with mock.patch.object(uvctypes.libuvc, "uvc_get_stream_ctrl_format_size", side_effect=get_stream_ctrl):
      ctrl, value = uvctypes.get_y16_stream_ctrl(None, FakeFormat(2), FakeFrame())
    return ctrl, value, calls

  def test_libuvc_0_0_7_and_later(self):
    ctrl, value, calls = self.negotiate({10: 2})
    self.assertEqual(value, 10)
    self.assertEqual(ctrl.bFormatIndex, 2)
    self.assertEqual(calls, [(10, 160, 120, 9)])

  def test_libuvc_0_0_6(self):
    _, value, _ = self.negotiate({9: 2})
    self.assertEqual(value, 9)

  def test_groupgets_fork(self):
    _, value, _ = self.negotiate({13: 2})
    self.assertEqual(value, 13)

  def test_skips_a_value_that_selects_another_format(self):
    # For example GRAY8 matching the board's Y8 format at the same size.
    _, value, _ = self.negotiate({10: 3, 9: 2})
    self.assertEqual(value, 9)

  def test_none_accepted(self):
    ctrl, value, calls = self.negotiate({})
    self.assertIsNone(ctrl)
    self.assertEqual([c[0] for c in calls], list(uvctypes.UVC_FRAME_FORMAT_Y16_CANDIDATES))


class ErrorHintTest(unittest.TestCase):

  def test_linux_access_suggests_udev_rule(self):
    hint = uvctypes.uvc_error_hint("uvc_open", uvctypes.UVC_ERROR_ACCESS, "Linux")
    self.assertIn("udev", hint)
    self.assertIn('ATTRS{idVendor}=="1e4e", ATTRS{idProduct}=="0100"', hint)

  def test_macos_access_suggests_sudo_with_the_streaming_warning(self):
    for call in ("uvc_open", "uvc_start_streaming"):
      hint = uvctypes.uvc_error_hint(call, uvctypes.UVC_ERROR_ACCESS, "Darwin")
      self.assertIn("uvc-deviceinfo.py can be run with sudo", hint)
      self.assertIn("may crash macOS", hint)

  def test_windows_open_mentions_driver(self):
    for code in (uvctypes.UVC_ERROR_ACCESS, uvctypes.UVC_ERROR_NOT_SUPPORTED, -1):
      self.assertIn("WinUSB", uvctypes.uvc_error_hint("uvc_open", code, "Windows"))

  def test_busy(self):
    for call in ("uvc_open", "uvc_start_streaming"):
      self.assertIn("Close other camera", uvctypes.uvc_error_hint(call, uvctypes.UVC_ERROR_BUSY, "Linux"))

  def test_streaming_access_on_linux(self):
    self.assertIn("udev", uvctypes.uvc_error_hint("uvc_start_streaming", uvctypes.UVC_ERROR_ACCESS, "Linux"))

  def test_streaming_other_error_on_linux_mentions_bandwidth(self):
    hint = uvctypes.uvc_error_hint("uvc_start_streaming", uvctypes.UVC_ERROR_OTHER, "Linux")
    self.assertIn("Not enough bandwidth", hint)
    self.assertIn("unplug the board", hint)
    self.assertNotIn("bandwidth", uvctypes.uvc_error_hint("uvc_start_streaming", uvctypes.UVC_ERROR_OTHER, "Darwin"))
    self.assertNotIn("bandwidth", uvctypes.uvc_error_hint("uvc_open", uvctypes.UVC_ERROR_OTHER, "Linux"))

  def test_no_hint_for_other_calls(self):
    self.assertEqual(uvctypes.uvc_error_hint("uvc_init", -1, "Linux"), "")

  def test_format_includes_name_and_code(self):
    with mock.patch.object(uvctypes.libuvc, "uvc_strerror", return_value=b"Access denied"):
      message = uvctypes.format_uvc_error("uvc_open", -3, "Linux")
    self.assertTrue(message.startswith("uvc_open failed: Access denied (-3)\n"))


def fake_get_ctrl(replies):
  """Build a uvc_get_ctrl stand-in.

  replies maps (unit, control) to the bytes the board returns, or to a
  negative uvc_error_t.
  """
  def get_ctrl(devh, unit, control, data, size, req_code):
    reply = replies[(unit, control)]
    if isinstance(reply, int):
      return reply
    obj = data._obj if hasattr(data, "_obj") else data
    ctypes.memmove(ctypes.addressof(obj), reply, len(reply))
    return len(reply)
  return get_ctrl


# Replies from a Lepton on a PureThermal board (bench readings).
LEPTON_REPLIES = {
  (uvctypes.OEM_UNIT_ID, 9): bytes([3, 3, 26, 3, 3, 26, 0, 0]),
  (uvctypes.OEM_UNIT_ID, 8): b"500-0771-01" + b"\0" * 21,
  (uvctypes.SYS_UNIT_ID, 3): bytes.fromhex("3111370100000000"),
  (uvctypes.SYS_UNIT_ID, 19): bytes([0, 0, 0, 0]),
}


class DecodeTest(unittest.TestCase):

  def test_part_number_stops_at_nul(self):
    self.assertEqual(uvctypes.decode_part_number(b"500-0726-01" + b"\0" * 21), "500-0726-01")

  def test_serial_is_little_endian(self):
    self.assertEqual(uvctypes.decode_serial_number(bytes.fromhex("b35b080000000000")), 547763)
    self.assertEqual(uvctypes.decode_serial_number(bytes.fromhex("3111370100000000")), 20386097)


class FormatNameTest(unittest.TestCase):

  def format_desc(self, guid):
    desc = uvctypes.uvc_format_desc()
    # Assigning to the c_char array field would also stop at a NUL byte.
    ctypes.memmove(ctypes.addressof(desc) + uvctypes.uvc_format_desc.guidFormat.offset, guid, 16)
    return desc

  def test_known_formats(self):
    self.assertEqual(uvctypes.format_name(uvctypes.format_guid(self.format_desc(uvctypes.VS_FMT_GUID_Y16.raw))),
                     "Y16")
    # The BGR3 GUID has a NUL byte at offset 10.
    self.assertEqual(uvctypes.format_name(uvctypes.format_guid(self.format_desc(uvctypes.VS_FMT_GUID_BGR3.raw))),
                     "BGR3")

  def test_unknown_format_shows_the_guid_in_hex(self):
    guid = bytes(range(16))
    self.assertEqual(uvctypes.format_name(uvctypes.format_guid(self.format_desc(guid))),
                     "unknown format (GUID 000102030405060708090a0b0c0d0e0f)")


class DeviceInfoTest(unittest.TestCase):

  def run_device_info(self, replies):
    stdout, stderr = io.StringIO(), io.StringIO()
    with mock.patch.object(uvctypes.libuvc, "uvc_get_ctrl", side_effect=fake_get_ctrl(replies)), \
         mock.patch.object(uvctypes.libuvc, "uvc_strerror", return_value=b"Pipe error"), \
         contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
      ok = uvctypes.print_device_info(None)
    return ok, stdout.getvalue(), stderr.getvalue()

  def test_all_values_read(self):
    ok, out, err = self.run_device_info(LEPTON_REPLIES)
    self.assertTrue(ok)
    self.assertIn("Version gpp: 3.3.26 dsp: 3.3.26", out)
    self.assertIn("Gain mode: High\n", out)
    self.assertEqual(err, "")

  def test_part_number_and_serial_are_decoded(self):
    _, out, _ = self.run_device_info(LEPTON_REPLIES)
    self.assertIn("FLIR part #: 500-0771-01\n", out)
    self.assertIn("FLIR serial #: 20386097 (0x01371131)\n", out)

  def test_stalled_reads_are_reported_not_printed_as_data(self):
    stalled = {key: uvctypes.UVC_ERROR_PIPE for key in LEPTON_REPLIES}
    ok, out, err = self.run_device_info(stalled)
    self.assertFalse(ok)
    self.assertEqual(out, "")
    self.assertIn("could not read Lepton software version: Pipe error (-9)", err)
    self.assertIn("could not read FLIR serial number", err)
    self.assertEqual(err.count("seated"), 1)

  def test_one_failed_read(self):
    replies = dict(LEPTON_REPLIES)
    replies[(uvctypes.OEM_UNIT_ID, 8)] = -7  # UVC_ERROR_TIMEOUT
    ok, out, err = self.run_device_info(replies)
    self.assertFalse(ok)
    self.assertIn("Version gpp", out)
    self.assertNotIn("part #", out)
    self.assertIn("could not read FLIR part number", err)
    self.assertNotIn("seated", err)

  def test_short_read(self):
    replies = dict(LEPTON_REPLIES)
    replies[(uvctypes.SYS_UNIT_ID, 3)] = b"\x01\x02"
    ok, _, err = self.run_device_info(replies)
    self.assertFalse(ok)
    self.assertIn("got 2 of 8 bytes", err)

  def test_failed_gain_mode_read(self):
    replies = dict(LEPTON_REPLIES)
    replies[(uvctypes.SYS_UNIT_ID, 19)] = uvctypes.UVC_ERROR_PIPE
    ok, out, err = self.run_device_info(replies)
    self.assertFalse(ok)
    self.assertIn("FLIR serial #", out)
    self.assertNotIn("Gain mode", out)
    self.assertIn("could not read gain mode: Pipe error (-9)", err)
    # The other reads worked, so the Lepton is not unseated.
    self.assertNotIn("seated", err)

  def test_unknown_gain_mode_value(self):
    replies = dict(LEPTON_REPLIES)
    replies[(uvctypes.SYS_UNIT_ID, 19)] = bytes([7, 0, 0, 0])
    ok, out, _ = self.run_device_info(replies)
    self.assertTrue(ok)
    self.assertIn("Gain mode: unknown (7)\n", out)


def fake_set_ctrl(results=None):
  """Build a uvc_set_ctrl stand-in that records (unit, control, value, size) for each call.

  results maps (unit, control) to what uvc_set_ctrl returns; by default it
  returns size, the number of bytes sent.
  """
  results = results or {}
  calls = []

  def set_ctrl(devh, unit, control, data, size, req_code):
    calls.append((unit, control, data._obj.value, size))
    return results.get((unit, control), size)
  return set_ctrl, calls


class LeptonControlTest(unittest.TestCase):

  def run_control(self, func, *args, results=None, replies=None, **kwargs):
    set_ctrl, calls = fake_set_ctrl(results)
    stderr = io.StringIO()
    with mock.patch.object(uvctypes.libuvc, "uvc_set_ctrl", side_effect=set_ctrl), \
         mock.patch.object(uvctypes.libuvc, "uvc_get_ctrl", side_effect=fake_get_ctrl(replies or {})), \
         mock.patch.object(uvctypes.libuvc, "uvc_strerror", return_value=b"Pipe error"), \
         mock.patch.object(uvctypes.time, "sleep") as sleep, \
         contextlib.redirect_stderr(stderr):
      res = func(None, *args, **kwargs)
    return res, calls, sleep, stderr.getvalue()

  def test_get_gain_mode(self):
    for raw, mode in ((bytes([0, 0, 0, 0]), uvctypes.GAIN_MODE_HIGH),
                      (bytes([1, 0, 0, 0]), uvctypes.GAIN_MODE_LOW),
                      (bytes([2, 0, 0, 0]), uvctypes.GAIN_MODE_AUTO)):
      res, _, _, err = self.run_control(uvctypes.get_gain_mode, replies={(uvctypes.SYS_UNIT_ID, 19): raw})
      self.assertEqual(res, mode)
      self.assertEqual(err, "")

  def test_get_gain_mode_failure(self):
    res, _, _, err = self.run_control(uvctypes.get_gain_mode,
                                      replies={(uvctypes.SYS_UNIT_ID, 19): uvctypes.UVC_ERROR_PIPE})
    self.assertIsNone(res)
    self.assertIn("could not read gain mode: Pipe error (-9)", err)

  def test_set_gain_mode_runs_an_ffc_by_default(self):
    res, calls, sleep, err = self.run_control(uvctypes.set_gain_mode, uvctypes.GAIN_MODE_LOW)
    self.assertEqual(res, 0)
    self.assertEqual(calls, [(uvctypes.SYS_UNIT_ID, 19, 1, 4), (uvctypes.SYS_UNIT_ID, 17, 0, 1)])
    sleep.assert_called_once_with(uvctypes.FFC_WAIT_SECONDS)
    self.assertEqual(err, "")

  def test_set_gain_mode_without_ffc(self):
    res, calls, sleep, _ = self.run_control(uvctypes.set_gain_mode, uvctypes.GAIN_MODE_AUTO, ffc=False)
    self.assertEqual(res, 0)
    self.assertEqual(calls, [(uvctypes.SYS_UNIT_ID, 19, 2, 4)])
    sleep.assert_not_called()

  def test_set_gain_mode_failure_skips_the_ffc(self):
    res, calls, sleep, err = self.run_control(uvctypes.set_gain_mode, uvctypes.GAIN_MODE_LOW,
                                              results={(uvctypes.SYS_UNIT_ID, 19): uvctypes.UVC_ERROR_PIPE})
    self.assertEqual(res, uvctypes.UVC_ERROR_PIPE)
    self.assertEqual(len(calls), 1)
    sleep.assert_not_called()
    self.assertIn("could not set the gain mode: Pipe error (-9)", err)

  def test_set_gain_mode_reports_a_failed_ffc(self):
    res, calls, _, err = self.run_control(uvctypes.set_gain_mode, uvctypes.GAIN_MODE_LOW,
                                          results={(uvctypes.SYS_UNIT_ID, 17): -7})
    self.assertEqual(res, -7)
    self.assertEqual(len(calls), 2)
    self.assertIn("could not run an FFC", err)

  def test_set_gain_mode_rejects_unknown_modes(self):
    with self.assertRaises(ValueError):
      self.run_control(uvctypes.set_gain_mode, 3)

  def test_run_ffc(self):
    res, calls, sleep, _ = self.run_control(uvctypes.run_ffc)
    self.assertEqual(res, 0)
    self.assertEqual(calls, [(uvctypes.SYS_UNIT_ID, 17, 0, 1)])
    sleep.assert_called_once_with(uvctypes.FFC_WAIT_SECONDS)

  def test_run_ffc_short_write(self):
    res, _, sleep, err = self.run_control(uvctypes.run_ffc, results={(uvctypes.SYS_UNIT_ID, 17): 0})
    self.assertEqual(res, -1)
    self.assertIn("could not run an FFC: sent 0 of 1 bytes", err)
    sleep.assert_not_called()


def fake_libusb(version):
  """A stand-in for a loaded libusb whose libusb_get_version reports version."""
  struct = uvctypes.libusb_version_struct(*version)

  def libusb_get_version():
    return ctypes.pointer(struct)

  lib = mock.NonCallableMock(spec=["libusb_get_version"])
  lib.libusb_get_version = libusb_get_version
  return lib


class DescribeDeviceTest(unittest.TestCase):

  def test_names_and_serial(self):
    self.assertEqual(uvctypes.describe_device("GroupGets", "PureThermal (fw:v1.3.1)", "8020"),
                     "GroupGets PureThermal (fw:v1.3.1) (serial 8020)")

  def test_usb_id_when_strings_unreadable(self):
    self.assertEqual(uvctypes.describe_device("", "", ""),
                     "PureThermal board (USB ID 1e4e:0100)")


class LibusbVersionTest(unittest.TestCase):

  def test_reads_the_version(self):
    self.assertEqual(uvctypes.libusb_version([fake_libusb((1, 0, 30, 12037))]), (1, 0, 30))

  def test_skips_a_library_without_libusb(self):
    no_libusb = mock.NonCallableMock(spec=[])
    self.assertEqual(uvctypes.libusb_version([no_libusb, fake_libusb((1, 0, 27, 0))]), (1, 0, 27))

  def test_not_found(self):
    self.assertIsNone(uvctypes.libusb_version([mock.NonCallableMock(spec=[])]))


class MacosStreamingRiskTest(unittest.TestCase):

  def risk(self, usb_version, mac_version="26.6.2", darwin_release="25.6.0", system="Darwin"):
    return uvctypes.macos_streaming_risk(system, mac_version, darwin_release, usb_version)

  def test_macos_26_with_libusb_1_0_28_or_later(self):
    for version in ((1, 0, 28), (1, 0, 30), (1, 1, 0)):
      risk = self.risk(version)
      self.assertIn("may crash macOS", risk)
      self.assertIn("https://github.com/libusb/libusb/issues/1762", risk)
    self.assertIn("libusb 1.0.30.", self.risk((1, 0, 30)))

  def test_libusb_1_0_27_is_allowed(self):
    self.assertIsNone(self.risk((1, 0, 27)))

  def test_unknown_libusb_version_on_macos_26(self):
    self.assertIn("Could not find out", self.risk(None))

  def test_earlier_macos(self):
    self.assertIsNone(self.risk((1, 0, 30), mac_version="15.6", darwin_release="24.6.0"))
    self.assertIsNone(self.risk(None, mac_version="15.6", darwin_release="24.6.0"))

  def test_later_macos(self):
    self.assertIsNotNone(self.risk((1, 0, 30), mac_version="27.0", darwin_release="26.0.0"))

  def test_compatibility_version_falls_back_to_darwin(self):
    self.assertIsNotNone(self.risk((1, 0, 30), mac_version="16.0", darwin_release="25.6.0"))
    self.assertIsNotNone(self.risk((1, 0, 30), mac_version="", darwin_release="25.6.0"))

  def test_other_systems(self):
    self.assertIsNone(self.risk((1, 0, 30), mac_version="", darwin_release="6.12.0", system="Linux"))


if __name__ == "__main__":
  unittest.main()
