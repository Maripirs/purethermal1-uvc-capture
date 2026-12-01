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
  radiometric Lepton.
- `uvc-deviceinfo.py` prints the Lepton's software version, part number and serial number.

Both need the GroupGets fork of libuvc, [groupgets/libuvc](https://github.com/groupgets/libuvc). Install the
build tools and build it:

    sudo apt-get update
    sudo apt-get install build-essential cmake libusb-1.0-0-dev
    git clone https://github.com/groupgets/libuvc
    cd libuvc
    mkdir build
    cd build
    cmake ..
    make && sudo make install
    sudo ldconfig

If you don't want to install it system-wide, skip `sudo make install` and `sudo ldconfig`, and run the examples
with `LD_LIBRARY_PATH` set to the directory that holds the built `libuvc.so`.

Install OpenCV and NumPy for Python 3, then run the examples from this repository's `python/` directory:

    sudo apt-get install python3 python3-opencv python3-numpy
    cd python
    python3 uvc-deviceinfo.py
    python3 uvc-radiometry.py

They may need `sudo` or a udev rule to open the board.

### Python: opencv-capture.py

Basic video capture with OpenCV's `cv2.VideoCapture`, through the operating system's camera driver. It tries
camera indexes 9 down to 0 and opens the first that works, so a built-in webcam at index 0 is usually skipped.
Press Esc to exit.

This script still uses Python 2 syntax and does not run on Python 3. Run it with a Python 2 interpreter that has
OpenCV installed:

    cd python
    python2 opencv-capture.py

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

Grabs 20 frames from `/dev/video0` and writes each raw YUYV frame, with a PPM header, to `out000.ppm` through
`out019.ppm` in the current directory, so the files are not ordinary viewable images. The device path is set in the
source (`dev_name` in `pt1-v4l2-grab.c`).

    grab/pt1-v4l2-grab

#### uvcdynctrl

`v4l2/uvcdynctrl/pt1.xml` maps the Lepton's CCI functions, exposed as UVC extension units, to standard V4L2 controls
using libwebcam's `uvcdynctrl`. Install it, then load the mapping:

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


## Raspberry Pi

A Raspberry Pi running Raspberry Pi OS is a Linux host, so everything in the [Linux](#linux) section applies
(the quick start, gstreamer, the Python examples and the V4L2 example), except `opencv-capture.py`, which needs
Python 2, which current Raspberry Pi OS does not package.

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

The `libuvc` Python examples load `libuvc` by name on Windows. Running them there needs a Windows build of the
[groupgets/libuvc](https://github.com/groupgets/libuvc) fork and possibly a libusb-compatible driver for the board,
which this README does not yet cover.


## macOS

### Quick start

The board shows up as a USB camera, so most webcam applications can display its image. For raw 16-bit (Y16)
data, use the Python `libuvc` examples below, which talk to the board directly instead of through the macOS camera
driver.

### Python: uvc-radiometry.py and uvc-deviceinfo.py

These call `libuvc` directly. Build and install the
[groupgets/libuvc](https://github.com/groupgets/libuvc) fork with the same `git clone`, `cmake` and
`make && sudo make install` steps as in the [Linux](#python-uvc-radiometrypy-and-uvc-deviceinfopy) section. It
needs CMake and libusb, for example from Homebrew:

    brew install cmake libusb

The examples look for `libuvc.dylib`. Install OpenCV and NumPy for Python 3, then run them from the `python/`
directory:

    pip3 install opencv-python numpy
    cd python
    python3 uvc-deviceinfo.py
    python3 uvc-radiometry.py

They may need `sudo` to open the board.

### AVFoundation: PT1Recorder

A video preview and recording example built on AVFoundation, lightly modified from Apple's AVRecorder sample.
Open `avfoundation/PT1Recorder.xcodeproj` in Xcode and build it. See [`avfoundation/readme.md`](avfoundation/readme.md)
for how it works.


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
