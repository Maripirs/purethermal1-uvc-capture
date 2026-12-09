#!/usr/bin/env python3

"""
CV2 video capture example from a PureThermal board
"""

import argparse
import platform
import sys

try:
    import cv2
except ImportError:
    print("ERROR: OpenCV for Python must be installed (for example: pip3 install opencv-python)")
    sys.exit(1)

DISPLAY_WIDTH = 640
QUIT_KEYS = (27, ord("q"))  # Esc, q

MACOS_OPENCV_HINT = (
    "On macOS, OpenCV may fail to open a PureThermal board: its camera backend requests a capture"
    " quality the board may not offer. Use uvc-radiometry.py for frames in Python, or a macOS webcam"
    " application for the image.")

MACOS_CAMERA_ACCESS_HINT = (
    "For other cameras, this can also mean that macOS is blocking camera access for the app running this script."
    " Allow camera access for that app in System Settings > Privacy & Security > Camera,"
    " or run the script from Terminal and allow camera access for Terminal.")


def camera_not_found_message(system=None):
    if system is None:
        system = platform.system()
    if system == "Darwin":
        return "Camera not found!\n" + MACOS_OPENCV_HINT + "\n" + MACOS_CAMERA_ACCESS_HINT
    return "Camera not found!"


def capture_api(system=None):
    """OpenCV capture backend to open the camera with."""
    if system is None:
        system = platform.system()
    # On Linux, OpenCV may pick GStreamer, which opened the board as a
    # single-channel 160x122 image that shows nearly black. V4L2 opens it
    # in color.
    if system == "Linux":
        return cv2.CAP_V4L2
    return cv2.CAP_ANY


def display_size(width, height, display_width=DISPLAY_WIDTH):
    """Scale a frame to display_width pixels wide, keeping its aspect ratio."""
    return display_width, max(1, round(display_width * height / width))


class OpenCvCapture(object):
    """
    Encapsulate state for capture from a PureThermal board with OpenCV
    """

    def __init__(self, index=None):
        if index is not None:
            indexes = [index]
        else:
            # capture from the LAST camera in the system
            # presumably, if the system has a built-in webcam it will be the first
            indexes = reversed(range(10))

        cv2_cap = None
        for i in indexes:
            print("Testing for presence of camera #{0}...".format(i))
            cv2_cap = cv2.VideoCapture(i, capture_api())
            if cv2_cap.isOpened():
                break

        if cv2_cap is None or not cv2_cap.isOpened():
            print(camera_not_found_message())
            sys.exit(1)

        self.cv2_cap = cv2_cap

    def show_video(self):
        """
        Run loop for cv2 capture from lepton
        """

        cv2.namedWindow("lepton", cv2.WINDOW_NORMAL)
        status = 0
        frames = 0
        try:
            while True:
                ret, img = self.cv2_cap.read()

                if not ret:
                    if frames == 0:
                        print("Could not read a frame from the camera. Another program may be using it:"
                              " close other camera applications and try again.")
                    else:
                        print("Error reading image")
                    status = 1
                    break

                frames += 1
                if frames == 1:
                    print("Running. Click the window, then press Esc or q to exit, or press Ctrl-C here.")
                height, width = img.shape[:2]
                cv2.imshow("lepton", cv2.resize(img, display_size(width, height)))
                key = cv2.waitKey(5)
                if key != -1 and (key & 0xFF) in QUIT_KEYS:
                    break
        except KeyboardInterrupt:
            pass

        cv2.destroyAllWindows()
        return status


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.strip())
    parser.add_argument("--index", type=int,
                        help="OpenCV camera index to open (default: try 9 down to 0)")
    return parser.parse_args(argv)


if __name__ == '__main__':
    args = parse_args()
    sys.exit(OpenCvCapture(args.index).show_video())
