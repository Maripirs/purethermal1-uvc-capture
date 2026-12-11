# PureThermal UVC Capture Examples

GroupGets [PureThermal boards](https://groupgets.com/collections/lepton) with a USB connection (PureThermal 3,
PureThermal Mini Pro JST-SR, PureThermal Mini USB, PureThermal 2 Shielded, and the earlier PureThermal 1 and 2)
carry a FLIR Lepton thermal camera and appear on the host as a standard USB video class (UVC) webcam. Plug in the
USB cable and the board starts reading the Lepton. No driver or firmware work is needed to capture images with standard
tools and libraries.

This repository collects host-side examples for capturing from these boards. Pick your operating system below for a
quick start, then the example that fits your project.

| Folder | Language | Operating systems | What it shows |
| --- | --- | --- | --- |
| [`python/`](python) | Python with ctypes and OpenCV | Linux, Raspberry Pi, macOS | Raw 16-bit (Y16) radiometric capture and Lepton info through `libuvc`, plain OpenCV capture |
| [`v4l2/`](v4l2) | C | Linux, Raspberry Pi | Frame grabbing with V4L2, Lepton controls through `uvcdynctrl` |
| [`mediafoundation/`](mediafoundation) | C++ | Windows | Media Foundation capture, UVC extension unit reads and writes, Y16 and telemetry |
| [`avfoundation/`](avfoundation) | Objective-C | macOS | AVFoundation preview and recording (`PT1Recorder`) |

- [Linux](#linux)
- [Raspberry Pi](#raspberry-pi)
- [Windows](#windows)
- [macOS](#macos)
- [Lepton controls](#lepton-controls)
- [Troubleshooting](#troubleshooting)
- [License](#license)


## Linux

### Quick start

Plug in the board, then find its video device:

    sudo apt-get install v4l-utils
    v4l2-ctl --list-devices

The ffmpeg, gstreamer and uvcdynctrl commands below use `/dev/video0`. Replace it with the device listed for the
PureThermal board.

View a live image with guvcview, a simple webcam viewer that also lets you try the formats and controls:

    sudo apt-get install guvcview
    guvcview

Or save a single frame with ffmpeg:

    sudo apt-get install ffmpeg
    ffmpeg -f video4linux2 -i /dev/video0 -vframes 1 -video_size 640x480 test.jpg

### gstreamer

No code is needed. Install gstreamer:

    sudo apt-get install gstreamer1.0-tools gstreamer1.0-plugins-ugly gstreamer1.0-plugins-bad

View a live preview, asking for the UYVY format so the image is visible:

    gst-launch-1.0 v4l2src device=/dev/video0 ! video/x-raw,format=UYVY \
    ! videoscale ! videoconvert ! ximagesink

To scale to a fixed size:

    gst-launch-1.0 v4l2src device=/dev/video0 ! video/x-raw,format=UYVY \
    ! videoscale ! video/x-raw,width=640,height=480 ! videoconvert ! ximagesink

If you leave out the format, gstreamer may pick the raw format and show a black image (see
[Troubleshooting](#troubleshooting)). The board can natively capture these raw types, among others:

    video/x-raw,format=BGR         libv4l2 emulates this type on Linux < 4.0
    video/x-raw,format=RGB16
    video/x-raw,format=GRAY8
    video/x-raw,format=GRAY16_LE   raw IR data, looks nearly black on screen due to its large range
    video/x-raw,format=UYVY

gstreamer can also record video and stills, and stream to remote network locations.

### Python: uvc-radiometry.py and uvc-deviceinfo.py

These examples use ctypes to call `libuvc` directly instead of the operating system's camera driver, which lets
them read the raw 16-bit (Y16) data and the Lepton's settings over the UVC extension units.

- `uvc-radiometry.py` streams Y16 frames and shows the image with the coldest and hottest points marked in degrees
  Fahrenheit. It converts each pixel from hundredths of a kelvin, so its temperatures are meaningful only on a
  radiometric Lepton. It uses the first Y16 frame size the board lists. Add `--colormap` with an OpenCV color map
  name (for example `--colormap inferno`) for a color image. Close the image window, or press Esc or q in it, to
  exit. If no frame arrives for 10 seconds (change with `--timeout`), it exits with an error. `--gain` sets the
  Lepton's gain mode before streaming (see [Lepton controls](#lepton-controls)).
- `uvc-deviceinfo.py` prints the Lepton's software version, part number, serial number and gain mode.

Both need [libuvc](https://github.com/libuvc/libuvc) 0.0.6 or later. Debian and Ubuntu package it as `libuvc0`:

    sudo apt-get install libuvc0

Or build it from source:

    sudo apt-get update
    sudo apt-get install build-essential cmake libusb-1.0-0-dev
    git clone https://github.com/libuvc/libuvc
    cd libuvc
    mkdir build
    cd build
    cmake ..
    make && sudo make install
    sudo ldconfig

The examples look for `libuvc.so`, then `libuvc.so.0`, then the same files in the `python/` directory. To load a
different file, set `LIBUVC_PATH` to its full path. They also try the Y16 frame format value of the
[groupgets/libuvc](https://github.com/groupgets/libuvc) fork that earlier versions of these examples needed.

Install OpenCV and NumPy for Python 3, then run the examples from this repository's `python/` directory (they
import `uvctypes.py`, so keep it next to them):

    sudo apt-get install python3 python3-opencv python3-numpy
    cd python
    python3 uvc-deviceinfo.py
    python3 uvc-radiometry.py

If they report `Access denied`, your user may not have permission to open the board over USB. Run them with
`sudo`, or add a udev rule, then unplug the board and plug it in again:

    echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="1e4e", ATTRS{idProduct}=="0100", MODE="0666"' \
      | sudo tee /etc/udev/rules.d/99-purethermal.rules
    sudo udevadm control --reload-rules

On Linux, with more than one board plugged in, run `uvc-radiometry.py` once per board: each copy skips a board
that is already in use and opens the next one. Each stream needs its own share of USB bandwidth. On a Raspberry Pi 4, a second board on its
built-in USB ports failed to start streaming while the first one streamed, and the kernel log (`dmesg`) showed
"Not enough bandwidth".

The unit tests for the `libuvc` helpers need no camera:

    cd python
    python3 -m unittest -v

### Python: opencv-capture.py

Basic video capture with OpenCV's `cv2.VideoCapture`, through the operating system's camera driver. It tries
camera indexes 9 down to 0 and opens the first whose frames are 80 or 160 pixels wide, as a PureThermal board's are,
so other cameras such as a built-in webcam are skipped. Use `--index` to open a specific camera index instead,
without that check. Close the image window, or press Esc or q in it, to exit.

    cd python
    python3 opencv-capture.py

### C: V4L2

Install the build tools and the V4L libraries:

    sudo apt-get install autotools-dev autoconf automake libtool pkg-config build-essential
    sudo apt-get install libv4l-dev v4l-utils

Then build:

    cd v4l2
    ./autogen.sh
    ./configure
    make

#### pt1-v4l2-grab

Grabs 20 frames as RGB24, converted by libv4l, and writes each as a PPM image, `out000.ppm` through `out019.ppm`, in
the current directory. It opens `/dev/video0` unless you give another device; `v4l2-ctl --list-devices` shows which
one is the PureThermal.

    grab/pt1-v4l2-grab
    grab/pt1-v4l2-grab /dev/video2

#### uvcdynctrl

`v4l2/uvcdynctrl/pt1.xml` maps the Lepton's CCI functions, exposed as UVC extension units, to standard V4L2 controls
using libwebcam's `uvcdynctrl`. Debian 12 and 13 and Ubuntu 24.04 package it; Debian 11 does not. Install it, then
load the mapping:

    sudo apt-get install uvcdynctrl
    cd uvcdynctrl
    uvcdynctrl -v -d /dev/video0 -i pt1.xml

`./load.sh [device] [xml]` does the same, defaulting to `/dev/video0` and `pt1.xml`.

The Lepton controls are now available through the standard V4L2 APIs, and guvcview shows them too. List them:

    v4l2-ctl -l

                         brightness 0x00980900 (int)    : min=0 max=255 step=1 default=128 value=128
                           contrast 0x00980901 (int)    : min=0 max=255 step=1 default=128 value=128
           lep_cid_agc_enable_state 0x08000001 (int)    : min=0 max=1 step=1 default=0 value=1
                 lep_cid_agc_policy 0x08000002 (int)    : min=0 max=1 step=1 default=0 value=1
    lep_cid_agc_histogram_clip_perc 0x08000005 (int)    : min=0 max=65535 step=1 default=0 value=0
    lep_cid_agc_histogram_tail_size 0x08000006 (int)    : min=0 max=65535 step=1 default=0 value=0
        lep_cid_agc_linear_max_gain 0x08000007 (int)    : min=0 max=65535 step=1 default=0 value=1
        lep_cid_agc_linear_midpoint 0x08000008 (int)    : min=0 max=65535 step=1 default=0 value=128
    lep_cid_agc_linear_dampening_fa 0x08000009 (int)    : min=0 max=65535 step=1 default=0 value=100
    lep_cid_agc_heq_dampening_facto 0x0800000a (int)    : min=0 max=65535 step=1 default=0 value=0
           lep_cid_agc_heq_max_gain 0x0800000b (int)    : min=0 max=65535 step=1 default=0 value=1
    lep_cid_agc_heq_clip_limit_high 0x0800000c (int)    : min=0 max=65535 step=1 default=0 value=19200
     lep_cid_agc_heq_clip_limit_low 0x0800000d (int)    : min=0 max=65535 step=1 default=0 value=512
    ...

Set a control, for example to select a color palette:

    v4l2-ctl -c lep_cid_vid_lut_select=1

See the Lepton SDK header files for the meaning of each enumeration value.

Not every control in `pt1.xml` can become a V4L2 control. The Linux `uvcvideo` driver maps a control only when the
mapping is 32 bits or smaller and of type integer, boolean, button or menu, so the 13 controls mapped as 64-bit
integers (for example `LEP_CID_AGC_ROI` and `LEP_CID_SYS_FLIR_SERIAL_NUMBER`) and the 18 mapped as strings (for example
`LEP_CID_SYS_FFC_SHUTTER_MODE_OBJ`) fail to load. `uvcdynctrl` prints an error for most of them, and its summary
counts all 31 as failed.

`uvcdynctrl -G` and `-S` read and write a control by extension unit ID and selector, without the mapping, so they
also reach controls the mapping cannot load. For example, the FFC shutter mode object (SYS unit, selector 16) and
the color palette (VID unit, selector 2):

    uvcdynctrl -d /dev/video0 -G 6:16 2>/dev/null
    uvcdynctrl -d /dev/video0 -S 7:2 '(LE)0x01000000' 2>/dev/null

A value to set is hex covering the control's full size, little-endian unless prefixed with `(BE)`. `uvcdynctrl` also
prints libwebcam warnings to stderr, which `2>/dev/null` hides.

The Python examples use these extension unit IDs:

| Lepton module | Unit ID |
| --- | --- |
| AGC | 3 |
| OEM | 4 |
| RAD | 5 |
| SYS | 6 |
| VID | 7 |

`lsusb -v -d 1e4e:` lists each extension unit's `bUnitID` and `guidExtensionCode` if you need to check them. The
selector of each control is its `XU_LEP_CID_*` constant in `pt1.xml`. See FLIR's Lepton Software Interface
Description Document for the layout of each value.


## Raspberry Pi

A Raspberry Pi running Raspberry Pi OS is a Linux host, so everything in the [Linux](#linux) section applies
(the quick start, gstreamer, the Python examples and the V4L2 example).

### Quick start

    sudo apt-get install v4l-utils guvcview
    v4l2-ctl --list-devices
    guvcview

### Raspberry Pi 5: small black line in the image

A small black line in the frame is most often seen on the Raspberry Pi 5. Earlier models are not known to show it.
Its look and position can change with the output format. It is fixed by updating the Pi 5 bootloader EEPROM:

    sudo apt update
    sudo apt full-upgrade
    sudo rpi-eeprom-update -a
    sudo reboot now

After the reboot, run `sudo rpi-eeprom-update` and check that `CURRENT` matches `LATEST`. If it still reports an
update available, `rpi-eeprom-update -a` may have flashed an older image from the bootloader directory than the
newest one.


## Windows

### Quick start

The board shows up as a USB webcam, so most webcam applications can display its image.

### Media Foundation (C++)

The [`mediafoundation/`](mediafoundation) example shows how to use a PureThermal board with the Windows SDK:

* Read UVC extension units (for example the Lepton serial number or part number)
* Write UVC extension units (for example to run a flat field correction, FFC)
* Select and acquire the Y16 data type
* Use telemetry data

Build `mediafoundation/PureThermal/PureThermal.sln` with Microsoft Visual Studio and the
[Windows SDK](https://learn.microsoft.com/en-us/windows/apps/windows-sdk/). The project was created for Windows 10
SDK 10.0.17134.0 and the Visual Studio 2017 toolset (v141). With a different SDK or Visual Studio version installed,
right-click the solution and choose Retarget Solution, or change the project properties.

Telemetry needs PureThermal firmware 1.2.2 or later.

### Python

The `libuvc` Python examples look for `libuvc.dll` or `uvc.dll`, by name and then in the `python/` directory, or
load the file that `LIBUVC_PATH` names. Running them needs a Windows build of
[libuvc](https://github.com/libuvc/libuvc) and a driver that libusb supports for the board, such as WinUSB (see the
[libusb Windows notes](https://github.com/libusb/libusb/wiki/Windows)). On Windows 11, `uvc-deviceinfo.py` and
`uvc-radiometry.py` ran on a PureThermal 2 and a PureThermal 3 with libuvc 0.0.7 built in MSYS2 and each board's
camera interface switched to WinUSB with [Zadig](https://zadig.akeo.ie/). Removing that driver package with `pnputil`
put each board back on the Windows camera driver, where `opencv-capture.py` works.


## macOS

### Quick start

The board shows up as a USB camera, so most webcam applications can display its image. For raw 16-bit (Y16)
data, use the Python `libuvc` examples below, which talk to the board directly instead of through the macOS camera
driver.

### Python: uvc-radiometry.py and uvc-deviceinfo.py

These call `libuvc` directly. Install it with Homebrew:

    brew install libuvc

The examples look for `libuvc.dylib` by name, then in `/opt/homebrew/lib` (Apple Silicon) and `/usr/local/lib`
(Intel), then in the `python/` directory. To load a different file, set `LIBUVC_PATH` to its full path. Install
OpenCV and NumPy for Python 3, then run them from the `python/` directory:

    pip3 install opencv-python numpy
    cd python
    python3 uvc-deviceinfo.py
    python3 uvc-radiometry.py

If they report `Access denied`, libusb may need root to take the board from the macOS camera driver: run them with
`sudo`, but read the warning below before streaming with `uvc-radiometry.py`.

**Warning:** on macOS 26 and later, streaming through libusb 1.0.28 or later may crash macOS (kernel panic). See
https://github.com/libusb/libusb/issues/1762. Homebrew's `libuvc` uses Homebrew's `libusb`. On macOS 26 and later,
`uvc-radiometry.py` stops before opening the board if libuvc loaded libusb 1.0.28 or later, or if it cannot tell
which libusb version libuvc loaded. `--allow-macos-crash-risk` streams anyway; save your work first.
`uvc-deviceinfo.py` does not stream.

With two boards plugged in, a second `uvc-radiometry.py` opened the board the first copy was streaming from, not
the other board, and the first copy then stopped receiving frames. Stream one board at a time on macOS.

The image windows of `uvc-radiometry.py` and `opencv-capture.py` take key presses only once they have focus: click
the window, then press Esc or q. OpenCV's macOS windows have no close button.

`opencv-capture.py` did not open a PureThermal 3 on macOS 26 with OpenCV 4.10 or 4.13: OpenCV's macOS camera
backend requests a capture quality the board does not offer. OpenCV 4.13 logs `raised unknown C++ exception` and
the script reports "Camera not found!". Use `uvc-radiometry.py` for frames in Python, or any macOS webcam
application for the image.

### AVFoundation: PT1Recorder

A video preview and recording example built on AVFoundation, lightly modified from Apple's AVRecorder sample.
Open `avfoundation/PT1Recorder.xcodeproj` in Xcode and build it. See [`avfoundation/readme.md`](avfoundation/readme.md)
for how it works.


## Lepton controls

`python/uvctypes.py` has helpers that read and change Lepton settings over the board's UVC extension units. They
were tested on a PureThermal 3 (firmware 1.3.1) with a Lepton 3.5. Each helper takes a libuvc device handle, such
as the one `open_purethermal_or_exit(ctx)` returns in `uvc-deviceinfo.py`, and prints why it failed if the board
rejects the request.

### Gain mode

The gain mode is a 4-byte little-endian value in control 19 of the SYS extension unit (unit 6):

| Value | Gain mode | uvctypes constant |
| --- | --- | --- |
| 0 | High | `GAIN_MODE_HIGH` |
| 1 | Low | `GAIN_MODE_LOW` |
| 2 | Auto | `GAIN_MODE_AUTO` |

`uvc-deviceinfo.py` prints the current gain mode. `uvc-radiometry.py --gain high`, `--gain low` or `--gain auto`
sets it after opening the board and before streaming. Without `--gain`, it leaves the gain mode as it is. From
Python:

    mode = get_gain_mode(devh)          # GAIN_MODE_HIGH, GAIN_MODE_LOW, GAIN_MODE_AUTO, or None if the read failed
    set_gain_mode(devh, GAIN_MODE_LOW)  # returns 0 on success

After switching to Low gain, the radiometric temperatures were wrong until a flat field correction (FFC) ran: the
scene's temperatures were compressed and the room read about 15 °C too warm. After an FFC, Low gain showed the scene's
full temperature spread again, though its readings were about 6 °C above High gain's in this test (accuracy in Low
gain was not assessed further). So `set_gain_mode` runs an FFC and waits 2 seconds for it by default, and `--gain`
does the same. Pass `ffc=False` to skip it. `run_ffc(devh)` runs an FFC on its own.

The gain mode is not kept: after the board was unplugged and plugged in again, it read High. Set it again each time
the board is plugged in, for example with `--gain`.

### Temperature range

`uvc-radiometry.py` reads each pixel as hundredths of a kelvin. The Lepton's TLinear resolution (control 50 of the
RAD extension unit, unit 5) read 1 in both High and Low gain, and the pixel values fit 0.01 K per count. At that
scale the 16-bit pixel value tops out at 655.35 K, about 382 °C. Changing the TLinear resolution has not been tested
with these examples.

## Troubleshooting

### gstreamer shows a black image with white dots at the bottom

Without a format, gstreamer can pick a raw 16-bit mode. The image looks almost black because of the raw
data's large range, though a hot object in front of the camera shows faintly. On a Lepton 3.x, whose native
resolution is 160x120, the two extra rows at the bottom in this mode are telemetry data. Add
`video/x-raw,format=UYVY` to the pipeline as in the [gstreamer](#gstreamer) examples.

### Linux kernels older than 4.0 with V4L and OpenCV

Linux kernels before 4.0 don't match the UVC format `UVC_GUID_FORMAT_BGR3` with `V4L2_PIX_FMT_BGR24`. Applications
that use libv4l and need BGR24, such as OpenCV's `VideoCapture`, fall back to converting RGB565 to RGB24 or BGR24
in software, which loses color resolution and costs CPU.


## License

This repository is released under the MIT License, see [`LICENSE`](LICENSE), with these exceptions:

- `v4l2/grab/pt1-v4l2-grab.c` is derived from third-party code and keeps the GPL-2.0 terms in its file header.
- The `avfoundation/PT1Recorder` sources are derived from Apple sample code and keep the Apple sample code license
  in their file headers.
- `mediafoundation/` was contributed in 2019, before this repository had a license, and is not covered by the MIT
  License.


Important Note
============
GroupGets does not provide coding, firmware, or software support of any kind and will not respond to related requests. All software and firmware provided by GroupGets are offered solely as examples or potential starting points. These repositories may be outdated and are not guaranteed to function as intended.

We do not accept returns or offer replacements due to issues related to software, firmware, or code compatibility.

The software is provided "AS IS", without warranty of any kind, express or implied, including but not limited to the warranties of merchantability, fitness for a particular purpose and non-infringement. In no event shall the authors or copyright holders be liable for any claim, damages, or other liability, whether in an action of contract, tort, or otherwise, arising from, out of, or in connection with the software or the use or other dealings in the software.
