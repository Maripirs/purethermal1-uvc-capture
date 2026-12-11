from ctypes import *
import os
import platform
import sys
import time

# Set LIBUVC_PATH to the full path of the libuvc shared library to load that
# file instead of searching the default locations.
LIBUVC_PATH_ENV = "LIBUVC_PATH"

def libuvc_candidates(system=None, env=None, here=None):
  """Return the libuvc file names and paths to try, in order, for this OS."""
  if system is None:
    system = platform.system()
  if env is None:
    env = os.environ
  if here is None:
    here = os.path.dirname(os.path.abspath(__file__))

  candidates = []
  if env.get(LIBUVC_PATH_ENV):
    candidates.append(env[LIBUVC_PATH_ENV])

  if system == 'Linux':
    # libuvc.so comes with the development files; libuvc.so.0 is the runtime
    # library that distribution packages such as Debian's libuvc0 install.
    names = ["libuvc.so", "libuvc.so.0"]
    candidates += names
  elif system == 'Darwin':
    # Homebrew installs libraries to /opt/homebrew/lib on Apple Silicon and
    # /usr/local/lib on Intel Macs.
    names = ["libuvc.dylib"]
    candidates += names
    candidates += ["/opt/homebrew/lib/libuvc.dylib", "/usr/local/lib/libuvc.dylib"]
  elif system == 'Windows':
    # libuvc's CMake target is "uvc", so the DLL is libuvc.dll or uvc.dll
    # depending on the toolchain.
    names = ["libuvc.dll", "uvc.dll"]
    candidates += names
  else:
    names = ["libuvc"]
    candidates += names

  # A copy next to these scripts.
  candidates += [os.path.join(here, name) for name in names]
  return candidates

def libuvc_not_found_message(system, tried):
  lines = ["Error: could not load libuvc. Tried:"]
  lines += ["  " + path for path in tried]
  if system == 'Linux':
    lines.append("Install it from your package manager (on Debian and Ubuntu:"
                 " sudo apt-get install libuvc0) or build it from https://github.com/libuvc/libuvc.")
  elif system == 'Darwin':
    lines.append("Install it with Homebrew (brew install libuvc) or build it from"
                 " https://github.com/libuvc/libuvc.")
  elif system == 'Windows':
    lines.append("Build libuvc from https://github.com/libuvc/libuvc and copy the DLL next to this script.")
  lines.append("Or set {0} to the full path of the library file.".format(LIBUVC_PATH_ENV))
  return "\n".join(lines)

def load_libuvc(system=None, env=None, here=None, loader=None):
  """Load libuvc, trying each candidate in turn. Raises OSError with a hint if none loads."""
  if system is None:
    system = platform.system()
  if loader is None:
    loader = cdll.LoadLibrary
  tried = []
  for candidate in libuvc_candidates(system, env, here):
    try:
      return loader(candidate)
    except OSError as e:
      tried.append("{0} ({1})".format(candidate, e))
  raise OSError(libuvc_not_found_message(system, tried))

try:
  libuvc = load_libuvc()
except OSError as e:
  print(e, file=sys.stderr)
  sys.exit(1)

class uvc_context(Structure):
  _fields_ = [("usb_ctx", c_void_p),
              ("own_usb_ctx", c_uint8),
              ("open_devices", c_void_p),
              ("handler_thread", c_ulong),
              ("kill_handler_thread", c_int)]

class uvc_device_descriptor(Structure):
  _fields_ = [("idVendor", c_uint16),
              ("idProduct", c_uint16),
              ("bcdUVC", c_uint16),
              ("serialNumber", c_char_p),
              ("manufacturer", c_char_p),
              ("product", c_char_p)]

class uvc_device(Structure):
  _fields_ = [("ctx", POINTER(uvc_context)),
              ("ref", c_int),
              ("usb_dev", c_void_p)]

class uvc_stream_ctrl(Structure):
  _fields_ = [("bmHint", c_uint16),
              ("bFormatIndex", c_uint8),
              ("bFrameIndex", c_uint8),
              ("dwFrameInterval", c_uint32),
              ("wKeyFrameRate", c_uint16),
              ("wPFrameRate", c_uint16),
              ("wCompQuality", c_uint16),
              ("wCompWindowSize", c_uint16),
              ("wDelay", c_uint16),
              ("dwMaxVideoFrameSize", c_uint32),
              ("dwMaxPayloadTransferSize", c_uint32),
              ("dwClockFrequency", c_uint32),
              ("bmFramingInfo", c_uint8),
              ("bPreferredVersion", c_uint8),
              ("bMinVersion", c_uint8),
              ("bMaxVersion", c_uint8),
              ("bInterfaceNumber", c_uint8)]

class uvc_format_desc(Structure):
  pass

class uvc_frame_desc(Structure):
  pass

uvc_frame_desc._fields_ = [
              ("parent", POINTER(uvc_format_desc)),
              ("prev", POINTER(uvc_frame_desc)),
              ("next", POINTER(uvc_frame_desc)),
              # /** Type of frame, such as JPEG frame or uncompressed frme */
              ("bDescriptorSubtype", c_uint), # enum uvc_vs_desc_subtype bDescriptorSubtype;
              # /** Index of the frame within the list of specs available for this format */
              ("bFrameIndex", c_uint8),
              ("bmCapabilities", c_uint8),
              # /** Image width */
              ("wWidth", c_uint16),
              # /** Image height */
              ("wHeight", c_uint16),
              # /** Bitrate of corresponding stream at minimal frame rate */
              ("dwMinBitRate", c_uint32),
              # /** Bitrate of corresponding stream at maximal frame rate */
              ("dwMaxBitRate", c_uint32),
              # /** Maximum number of bytes for a video frame */
              ("dwMaxVideoFrameBufferSize", c_uint32),
              # /** Default frame interval (in 100ns units) */
              ("dwDefaultFrameInterval", c_uint32),
              # /** Minimum frame interval for continuous mode (100ns units) */
              ("dwMinFrameInterval", c_uint32),
              # /** Maximum frame interval for continuous mode (100ns units) */
              ("dwMaxFrameInterval", c_uint32),
              # /** Granularity of frame interval range for continuous mode (100ns) */
              ("dwFrameIntervalStep", c_uint32),
              # /** Frame intervals */
              ("bFrameIntervalType", c_uint8),
              # /** number of bytes per line */
              ("dwBytesPerLine", c_uint32),
              # /** Available frame rates, zero-terminated (in 100ns units) */
              ("intervals", POINTER(c_uint32))]

uvc_format_desc._fields_ = [
              ("parent", c_void_p),
              ("prev", POINTER(uvc_format_desc)),
              ("next", POINTER(uvc_format_desc)),
              # /** Type of image stream, such as JPEG or uncompressed. */
              ("bDescriptorSubtype", c_uint), # enum uvc_vs_desc_subtype bDescriptorSubtype;
              # /** Identifier of this format within the VS interface's format list */
              ("bFormatIndex", c_uint8),
              ("bNumFrameDescriptors", c_uint8),
              # /** Format specifier */
              ("guidFormat", c_char * 16), # union { uint8_t guidFormat[16]; uint8_t fourccFormat[4]; }
              # /** Format-specific data */
              ("bBitsPerPixel", c_uint8),
              # /** Default {uvc_frame_desc} to choose given this format */
              ("bDefaultFrameIndex", c_uint8),
              ("bAspectRatioX", c_uint8),
              ("bAspectRatioY", c_uint8),
              ("bmInterlaceFlags", c_uint8),
              ("bCopyProtect", c_uint8),
              ("bVariableSize", c_uint8),
              # /** Available frame specifications for this format */
              ("frame_descs", POINTER(uvc_frame_desc))]

class timeval(Structure):
  _fields_ = [("tv_sec", c_long), ("tv_usec", c_long)]

class uvc_frame(Structure):
  _fields_ = [# /** Image data for this frame */
              ("data", POINTER(c_uint8)),
              # /** Size of image data buffer */
              ("data_bytes", c_size_t),
              # /** Width of image in pixels */
              ("width", c_uint32),
              # /** Height of image in pixels */
              ("height", c_uint32),
              # /** Pixel data format */
              ("frame_format", c_uint), # enum uvc_frame_format frame_format
              # /** Number of bytes per horizontal line (undefined for compressed format) */
              ("step", c_size_t),
              # /** Frame number (may skip, but is strictly monotonically increasing) */
              ("sequence", c_uint32),
              # /** Estimate of system time when the device started capturing the image */
              ("capture_time", timeval),
              # /** Handle on the device that produced the image.
              #  * @warning You must not call any uvc_* functions during a callback. */
              ("source", POINTER(uvc_device)),
              # /** Is the data buffer owned by the library?
              #  * If 1, the data buffer can be arbitrarily reallocated by frame conversion
              #  * functions.
              #  * If 0, the data buffer will not be reallocated or freed by the library.
              #  * Set this field to zero if you are supplying the buffer.
              #  */
              ("library_owns_data", c_uint8)]

class uvc_device_handle(Structure):
  _fields_ = [("dev", POINTER(uvc_device)),
              ("prev", c_void_p),
              ("next", c_void_p),
              ("usb_devh", c_void_p),
              ("info", c_void_p),
              ("status_xfer", c_void_p),
              ("status_buf", c_ubyte * 32),
              ("status_cb", c_void_p),
              ("status_user_ptr", c_void_p),
              ("button_cb", c_void_p),
              ("button_user_ptr", c_void_p),
              ("streams", c_void_p),
              ("is_isight", c_ubyte)]

class lep_oem_sw_version(Structure):
  _fields_ = [("gpp_major", c_ubyte),
              ("gpp_minor", c_ubyte),
              ("gpp_build", c_ubyte),
              ("dsp_major", c_ubyte),
              ("dsp_minor", c_ubyte),
              ("dsp_build", c_ubyte),
              ("reserved", c_ushort)]

def call_extension_unit(devh, unit, control, data, size):
  return libuvc.uvc_get_ctrl(devh, unit, control, data, size, 0x81)

def set_extension_unit(devh, unit, control, data, size):
  return libuvc.uvc_set_ctrl(devh, unit, control, data, size, 0x81)

PT_USB_VID = 0x1e4e
PT_USB_PID = 0x0100

AGC_UNIT_ID = 3
OEM_UNIT_ID = 4
RAD_UNIT_ID = 5
SYS_UNIT_ID = 6
VID_UNIT_ID = 7

# Extension unit controls used by the gain mode and FFC helpers.
SYS_RUN_FFC_CONTROL = 17
SYS_GAIN_MODE_CONTROL = 19

# Lepton gain modes, a 4-byte little-endian value in SYS_GAIN_MODE_CONTROL.
GAIN_MODE_HIGH = 0
GAIN_MODE_LOW = 1
GAIN_MODE_AUTO = 2
GAIN_MODE_NAMES = {
  GAIN_MODE_HIGH: "High",
  GAIN_MODE_LOW: "Low",
  GAIN_MODE_AUTO: "Auto",
}

# Seconds to wait after starting an FFC before using the frames again.
FFC_WAIT_SECONDS = 2.0

# enum uvc_frame_format values that are the same in libuvc 0.0.6 and later.
UVC_FRAME_FORMAT_UYVY = 4
UVC_FRAME_FORMAT_RGB = 5
UVC_FRAME_FORMAT_BGR = 6

# The value for 16-bit greyscale (Y16) depends on the libuvc build:
# UVC_FRAME_FORMAT_GRAY16 is 10 in libuvc 0.0.7 and later and 9 in 0.0.6, and
# the groupgets/libuvc fork calls it UVC_FRAME_FORMAT_Y16 with the value 13.
# get_y16_stream_ctrl() tries each one and keeps the one that selects the Y16
# format descriptor.
UVC_FRAME_FORMAT_Y16 = 10
UVC_FRAME_FORMAT_Y16_CANDIDATES = (10, 9, 13)

VS_FMT_GUID_GREY = create_string_buffer(
    b"Y8  \x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71", 16
)

VS_FMT_GUID_Y16 = create_string_buffer(
    b"Y16 \x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71", 16
)

VS_FMT_GUID_YUYV = create_string_buffer(
    b"UYVY\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71", 16
)

VS_FMT_GUID_NV12 = create_string_buffer(
    b"NV12\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71", 16
)

VS_FMT_GUID_YU12 = create_string_buffer(
    b"I420\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71", 16
)

VS_FMT_GUID_BGR3 = create_string_buffer(
    b"\x7d\xeb\x36\xe4\x4f\x52\xce\x11\x9f\x53\x00\x20\xaf\x0b\xa7\x70", 16
)

VS_FMT_GUID_RGB565 = create_string_buffer(
    b"RGBP\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71", 16
)

FORMAT_GUID_NAMES = {
  VS_FMT_GUID_GREY.raw: "Y8",
  VS_FMT_GUID_Y16.raw: "Y16",
  VS_FMT_GUID_YUYV.raw: "UYVY",
  VS_FMT_GUID_NV12.raw: "NV12",
  VS_FMT_GUID_YU12.raw: "I420",
  VS_FMT_GUID_BGR3.raw: "BGR3",
  VS_FMT_GUID_RGB565.raw: "RGB565",
}

libuvc.uvc_get_format_descs.restype = POINTER(uvc_format_desc)
libuvc.uvc_strerror.restype = c_char_p

LEPTON_STALL_HINT = ("The board stalled the request. The PureThermal firmware does this when it cannot read the value"
                     " from the Lepton: check that the Lepton is seated in its socket and has booted, then unplug"
                     " the board and plug it in again.")

def read_extension_unit(devh, unit, control, data, size, name):
  """Read a Lepton value through a PureThermal extension unit.

  uvc_get_ctrl returns the number of bytes read, or a negative uvc_error_t.
  Returns 0 on success, otherwise prints why the read failed and returns the
  error code (or the short byte count).
  """
  res = call_extension_unit(devh, unit, control, data, size)
  if res == size:
    return 0
  if res < 0:
    print("could not read {0}: {1} ({2})".format(name, uvc_error_name(res), res), file=sys.stderr)
  else:
    print("could not read {0}: got {1} of {2} bytes".format(name, res, size), file=sys.stderr)
    res = -1
  return res

def write_extension_unit(devh, unit, control, data, size, action):
  """Write a Lepton value or run a Lepton command through a PureThermal extension unit.

  uvc_set_ctrl returns the number of bytes written, or a negative uvc_error_t.
  Returns 0 on success, otherwise prints why the write failed and returns the
  error code (or -1 for a short write).
  """
  res = set_extension_unit(devh, unit, control, data, size)
  if res == size:
    return 0
  if res < 0:
    print("could not {0}: {1} ({2})".format(action, uvc_error_name(res), res), file=sys.stderr)
  else:
    print("could not {0}: sent {1} of {2} bytes".format(action, res, size), file=sys.stderr)
    res = -1
  return res

def gain_mode_name(mode):
  return GAIN_MODE_NAMES.get(mode, "unknown ({0})".format(mode))

def get_gain_mode(devh):
  """Return the Lepton's gain mode (GAIN_MODE_HIGH, _LOW or _AUTO), or None if it could not be read."""
  mode = c_uint32()
  if read_extension_unit(devh, SYS_UNIT_ID, SYS_GAIN_MODE_CONTROL, byref(mode), 4, "gain mode") != 0:
    return None
  return mode.value

def run_ffc(devh, wait=FFC_WAIT_SECONDS):
  """Run a flat field correction (FFC) and wait for it to finish.

  Returns 0 on success, otherwise prints why it failed and returns the error code.
  """
  res = write_extension_unit(devh, SYS_UNIT_ID, SYS_RUN_FFC_CONTROL, byref(c_uint8(0)), 1, "run an FFC")
  if res == 0 and wait:
    time.sleep(wait)
  return res

def set_gain_mode(devh, mode, ffc=True):
  """Set the Lepton's gain mode, then by default run an FFC and wait for it.

  After a switch to Low gain, radiometric temperatures were wrong until an FFC ran.
  The gain mode read High again after the board was unplugged and plugged in.
  Returns 0 on success, otherwise prints why it failed and returns the error code.
  """
  if mode not in GAIN_MODE_NAMES:
    raise ValueError("unknown gain mode {0}".format(mode))
  res = write_extension_unit(devh, SYS_UNIT_ID, SYS_GAIN_MODE_CONTROL, byref(c_uint32(mode)), 4,
                             "set the gain mode")
  if res == 0 and ffc:
    res = run_ffc(devh)
  return res

def decode_part_number(raw):
  """Return the part number text, which the Lepton pads with NUL bytes."""
  return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")

def decode_serial_number(raw):
  """Return the Lepton serial number as an integer.

  The Lepton SDK types it as a 64-bit unsigned integer
  (LEP_SYS_FLIR_SERIAL_NUMBER_T). The PureThermal firmware sends the SDK's
  value as it is stored on the board's STM32 processor, which is
  little-endian, and GetThermal reads it the same way.
  """
  return int.from_bytes(raw[:8], "little")

def print_device_info(devh):
  """Print the Lepton's software version, part number, serial number and gain mode.

  Returns True if all four were read.
  """
  errors = []

  vers = lep_oem_sw_version()
  res = read_extension_unit(devh, OEM_UNIT_ID, 9, byref(vers), 8, "Lepton software version")
  if res == 0:
    print("Version gpp: {0}.{1}.{2} dsp: {3}.{4}.{5}".format(
      vers.gpp_major, vers.gpp_minor, vers.gpp_build,
      vers.dsp_major, vers.dsp_minor, vers.dsp_build,
    ))
  else:
    errors.append(res)

  flir_pn = create_string_buffer(32)
  res = read_extension_unit(devh, OEM_UNIT_ID, 8, flir_pn, 32, "FLIR part number")
  if res == 0:
    print("FLIR part #: {0}".format(decode_part_number(flir_pn.raw)))
  else:
    errors.append(res)

  flir_sn = create_string_buffer(8)
  res = read_extension_unit(devh, SYS_UNIT_ID, 3, flir_sn, 8, "FLIR serial number")
  if res == 0:
    serial = decode_serial_number(flir_sn.raw)
    print("FLIR serial #: {0} (0x{0:08x})".format(serial))
  else:
    errors.append(res)

  # A failed gain mode read alone does not show that the Lepton is unseated,
  # so it does not add to the errors that trigger the stall hint.
  stalled = UVC_ERROR_PIPE in errors
  gain_mode = get_gain_mode(devh)
  if gain_mode is not None:
    print("Gain mode: {0}".format(gain_mode_name(gain_mode)))

  if stalled:
    print(LEPTON_STALL_HINT, file=sys.stderr)
  return not errors and gain_mode is not None

def uvc_iter_formats(devh):
  p_format_desc = libuvc.uvc_get_format_descs(devh)
  while p_format_desc:
    yield p_format_desc.contents
    p_format_desc = p_format_desc.contents.next

def uvc_iter_frames_for_format(devh, format_desc):
  p_frame_desc = format_desc.frame_descs
  while p_frame_desc:
    yield p_frame_desc.contents
    p_frame_desc = p_frame_desc.contents.next

def print_frame_format(devh, frame_desc):
    print("  frame {0}x{1} @ {2}fps".format(frame_desc.wWidth, frame_desc.wHeight, int(1e7 / frame_desc.dwDefaultFrameInterval)))

def format_guid(format_desc):
  """Return all 16 bytes of the format GUID.

  Reading the c_char array field directly stops at the first NUL byte.
  """
  return string_at(addressof(format_desc) + uvc_format_desc.guidFormat.offset, 16)

def format_name(guid):
  """Name a format GUID the PureThermal firmware lists, or show it in hex."""
  name = FORMAT_GUID_NAMES.get(bytes(guid))
  if name:
    return name
  return "unknown format (GUID {0})".format(bytes(guid).hex())

def print_device_format(devh, format_desc):
    print("format: {0}".format(format_name(format_guid(format_desc))))
    for frame_desc in uvc_iter_frames_for_format(devh, format_desc):
        print_frame_format(devh, frame_desc)

def print_device_formats(devh):
    for format_desc in uvc_iter_formats(devh):
        print_device_format(devh, format_desc)

def uvc_find_format_by_guid(devh, vs_fmt_guid):
  for format_desc in uvc_iter_formats(devh):
    if vs_fmt_guid[0:4] == format_desc.guidFormat[0:4]:
      return format_desc
  return None

def uvc_get_frame_formats_by_guid(devh, vs_fmt_guid):
  format_desc = uvc_find_format_by_guid(devh, vs_fmt_guid)
  if format_desc is None:
    return []
  return [fmt for fmt in uvc_iter_frames_for_format(devh, format_desc)]

def get_y16_stream_ctrl(devh, format_desc, frame_desc, candidates=UVC_FRAME_FORMAT_Y16_CANDIDATES):
  """Negotiate a Y16 stream for frame_desc.

  Returns (ctrl, frame_format_value), or (None, None) if libuvc accepted none
  of the candidate enum values for the Y16 format descriptor.
  """
  fps = int(1e7 / frame_desc.dwDefaultFrameInterval)
  for value in candidates:
    ctrl = uvc_stream_ctrl()
    res = libuvc.uvc_get_stream_ctrl_format_size(devh, byref(ctrl), value,
      frame_desc.wWidth, frame_desc.wHeight, fps)
    # A value can match a different format of the same size (for example
    # GRAY8), so also check that libuvc picked the Y16 format descriptor.
    if res == 0 and ctrl.bFormatIndex == format_desc.bFormatIndex:
      return ctrl, value
  return None, None


# uvc_error_t values used below (libuvc.h, enum uvc_error).
UVC_SUCCESS = 0
UVC_ERROR_INVALID_PARAM = -2
UVC_ERROR_ACCESS = -3
UVC_ERROR_NO_DEVICE = -4
UVC_ERROR_BUSY = -6
UVC_ERROR_PIPE = -9
UVC_ERROR_NOT_SUPPORTED = -12
UVC_ERROR_OTHER = -99

UDEV_RULE = ('SUBSYSTEM=="usb", ATTRS{{idVendor}}=="{0:04x}", ATTRS{{idProduct}}=="{1:04x}", MODE="0666"'
             .format(PT_USB_VID, PT_USB_PID))

def uvc_error_hint(call, code, system=None):
  """Return a suggestion for a failed uvc_open or uvc_start_streaming call."""
  if system is None:
    system = platform.system()

  if code == UVC_ERROR_ACCESS:
    if system == 'Linux':
      return ("Your user may not have permission to use the board over USB. Run with sudo, or add a udev rule:\n"
              "  echo '{0}' | sudo tee /etc/udev/rules.d/99-purethermal.rules\n"
              "  sudo udevadm control --reload-rules\n"
              "then unplug the board and plug it in again.".format(UDEV_RULE))
    if system == 'Darwin':
      return ("On macOS, libusb may need root to take the board from the system camera driver."
              " uvc-deviceinfo.py can be run with sudo. Before streaming with sudo, read the macOS section of the"
              " README: on macOS 26 and later, streaming through libusb 1.0.28 or later may crash macOS.")
  if system == 'Windows' and call == 'uvc_open':
    return ("On Windows, libusb opens a device only through a driver it supports, such as WinUSB."
            " Zadig (https://zadig.akeo.ie) can install one. See https://github.com/libusb/libusb/wiki/Windows.")
  if code == UVC_ERROR_BUSY:
    return "Another program may be using the board. Close other camera applications and try again."
  if code == UVC_ERROR_NO_DEVICE:
    return "The board is no longer connected. Plug it in again and retry."
  if system == 'Linux' and call == 'uvc_start_streaming' and code == UVC_ERROR_OTHER:
    return ("If another USB camera is streaming, the USB bus may not have room for both:"
            " check dmesg for \"Not enough bandwidth\". Otherwise unplug the board, plug it in again, and retry.")
  if call in ('uvc_open', 'uvc_start_streaming'):
    return "Unplug the board, plug it in again, and retry."
  return ""

def uvc_error_name(code):
  try:
    return libuvc.uvc_strerror(code).decode(errors="replace")
  except Exception:
    return "error"

def format_uvc_error(call, code, system=None):
  message = "{0} failed: {1} ({2})".format(call, uvc_error_name(code), code)
  hint = uvc_error_hint(call, code, system)
  return message + "\n" + hint if hint else message

def _decode(value):
  return value.decode(errors="replace") if value else ""

def describe_device(manufacturer, product, serial):
  # Without permission to open the board, libuvc cannot read its strings.
  if not (manufacturer or product or serial):
    return "PureThermal board (USB ID {0:04x}:{1:04x})".format(PT_USB_VID, PT_USB_PID)
  return "{0} {1} (serial {2})".format(manufacturer, product, serial)

def open_purethermal(ctx):
  """Open the first PureThermal board that libuvc can open.

  Returns (devh, description) on success. On failure returns (None, error),
  where error is a (libuvc call, error code) pair, or None if no board with
  the PureThermal USB IDs was found.
  """
  dev_list = POINTER(c_void_p)()
  res = libuvc.uvc_get_device_list(ctx, byref(dev_list))
  if res != UVC_SUCCESS:
    return None, ("uvc_get_device_list", res)

  last_error = None
  try:
    i = 0
    while dev_list[i]:
      dev = cast(dev_list[i], POINTER(uvc_device))
      i += 1

      desc = POINTER(uvc_device_descriptor)()
      if libuvc.uvc_get_device_descriptor(dev, byref(desc)) != UVC_SUCCESS:
        continue
      try:
        if (desc.contents.idVendor, desc.contents.idProduct) != (PT_USB_VID, PT_USB_PID):
          continue
        description = describe_device(_decode(desc.contents.manufacturer),
          _decode(desc.contents.product), _decode(desc.contents.serialNumber))
      finally:
        libuvc.uvc_free_device_descriptor(desc)

      devh = POINTER(uvc_device_handle)()
      res = libuvc.uvc_open(dev, byref(devh))
      if res == UVC_SUCCESS:
        return devh, description
      print("could not open {0}: {1} ({2})".format(description, uvc_error_name(res), res), file=sys.stderr)
      last_error = ("uvc_open", res)
  finally:
    # uvc_open holds its own reference to the opened device.
    libuvc.uvc_free_device_list(dev_list, 1)

  return None, last_error

def open_purethermal_or_exit(ctx):
  devh, result = open_purethermal(ctx)
  if devh:
    print("device opened: {0}".format(result))
    return devh
  if result is None:
    print("No PureThermal board found (USB ID {0:04x}:{1:04x}). Check the USB cable and connection.".format(
      PT_USB_VID, PT_USB_PID), file=sys.stderr)
  else:
    print(format_uvc_error(result[0], result[1]), file=sys.stderr)
  sys.exit(1)


# On macOS 26, streaming through libusb 1.0.28 or later can trigger a kernel
# panic in the macOS USB driver when libuvc selects the isochronous streaming
# interface. libusb 1.0.28 added the call that reaches it.
LIBUSB_MACOS_PANIC_URL = "https://github.com/libusb/libusb/issues/1762"
LIBUSB_MACOS_PANIC_FIRST = (1, 0, 28)
MACOS_PANIC_FIRST_MAJOR = 26
# Darwin 25 is macOS 26.
DARWIN_PANIC_FIRST_MAJOR = 25

class libusb_version_struct(Structure):
  _fields_ = [("major", c_uint16),
              ("minor", c_uint16),
              ("micro", c_uint16),
              ("nano", c_uint16),
              ("rc", c_char_p),
              ("describe", c_char_p)]

def libusb_version(libs=None):
  """Return the (major, minor, micro) version of the libusb that libuvc uses, or None.

  libuvc loads libusb as a dependency, so libusb_get_version can be looked up
  through libuvc or among the libraries already loaded into the process.
  Calling it does not open any device.
  """
  if libs is None:
    libs = [libuvc]
    try:
      libs.append(CDLL(None))
    except (OSError, TypeError):
      pass
  for lib in libs:
    try:
      get_version = lib.libusb_get_version
    except AttributeError:
      continue
    get_version.argtypes = []
    get_version.restype = POINTER(libusb_version_struct)
    version = get_version()
    if version:
      return (version.contents.major, version.contents.minor, version.contents.micro)
  return None

def _major(version):
  try:
    return int(version.split(".")[0])
  except (AttributeError, ValueError):
    return None

def is_macos_26_or_later(mac_version, darwin_release):
  """Decide from platform.mac_ver()[0] and platform.release().

  The Darwin kernel version is checked too in case mac_ver() reports an older
  compatibility version number.
  """
  mac_major = _major(mac_version)
  darwin_major = _major(darwin_release)
  return ((mac_major is not None and mac_major >= MACOS_PANIC_FIRST_MAJOR) or
          (darwin_major is not None and darwin_major >= DARWIN_PANIC_FIRST_MAJOR))

def macos_streaming_risk(system, mac_version, darwin_release, usb_version):
  """Return why streaming may crash this Mac, or None if the known crash does not apply."""
  if system != 'Darwin' or not is_macos_26_or_later(mac_version, darwin_release):
    return None
  known = ("On macOS 26 and later, streaming through libusb {0} or later may crash macOS (kernel panic):"
           " see {1}".format(".".join(str(n) for n in LIBUSB_MACOS_PANIC_FIRST), LIBUSB_MACOS_PANIC_URL))
  if usb_version is None:
    return "Could not find out which libusb version libuvc uses. " + known
  if tuple(usb_version) >= LIBUSB_MACOS_PANIC_FIRST:
    return "libuvc uses libusb {0}. {1}".format(".".join(str(n) for n in usb_version), known)
  return None
