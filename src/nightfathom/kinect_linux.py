"""Azure Kinect in Linux, straight through Microsoft's library libk4a: only what the depth image needs.

Windows uses the package pyk4a instead. Its ready-made version for Linux crashes as soon as it is loaded.
"""

from __future__ import annotations

import os
from ctypes import CDLL, POINTER, Structure, byref, c_bool, c_int, c_int32, c_uint32, c_void_p, string_at
from types import SimpleNamespace

import numpy as np

from nightfathom.i18n import _

NAMES = ("libk4a.so.1.4", "libk4a.so")
PACKAGE = "https://packages.microsoft.com/ubuntu/18.04/prod/pool/main/libk/libk4a1.4/libk4a1.4_1.4.1_amd64.deb"
UDEV_RULE = """# Access to the Azure Kinect without root rights. Save as /etc/udev/rules.d/70-azure-kinect.rules
SUBSYSTEM=="usb", ATTR{idVendor}=="045e", ATTR{idProduct}=="097a|097b|097c|097d|097e", MODE="0660", GROUP="plugdev", TAG+="uaccess"
"""


class Configuration(Structure):
    """k4a_device_configuration_t. What is not set stays 0, and that means off."""
    _fields_ = [("color_format", c_int), ("color_resolution", c_int), ("depth_mode", c_int), ("camera_fps", c_int),
                ("synchronized_images_only", c_bool), ("depth_delay_off_color_usec", c_int32), ("wired_sync_mode", c_int),
                ("subordinate_delay_off_master_usec", c_uint32), ("disable_streaming_indicator", c_bool)]


def library():
    """libk4a with the types of its functions. OSError if it is not installed."""
    os.environ.setdefault("K4A_LOG_LEVEL", "c")          # otherwise it prints several lines whenever no camera is there
    for name in NAMES:
        try:
            k4a = CDLL(name)
            break
        except OSError as error:
            problem = error
    else:
        raise problem
    for name, result, *arguments in (
            ("k4a_device_get_installed_count", c_uint32),
            ("k4a_device_open", c_int, c_uint32, POINTER(c_void_p)),
            ("k4a_device_close", None, c_void_p),
            ("k4a_device_start_cameras", c_int, c_void_p, POINTER(Configuration)),
            ("k4a_device_stop_cameras", None, c_void_p),
            ("k4a_device_get_capture", c_int, c_void_p, POINTER(c_void_p), c_int32),
            ("k4a_capture_get_depth_image", c_void_p, c_void_p),
            ("k4a_capture_release", None, c_void_p),
            ("k4a_image_get_buffer", c_void_p, c_void_p),
            ("k4a_image_get_width_pixels", c_int, c_void_p),
            ("k4a_image_get_height_pixels", c_int, c_void_p),
            ("k4a_image_get_stride_bytes", c_int, c_void_p),
            ("k4a_image_release", None, c_void_p)):
        function = getattr(k4a, name)
        function.restype, function.argtypes = result, arguments
    return k4a


class Device:
    """The same three steps as a device of pyk4a: start, get_capture, stop."""

    def __init__(self):
        self._k4a, self._handle = library(), c_void_p()

    def start(self):
        if not self._k4a.k4a_device_get_installed_count():
            raise OSError(_("not found"))
        if self._k4a.k4a_device_open(0, byref(self._handle)):
            raise PermissionError(_("no access. Either another program uses it, or the rule is missing that the command udev prints"))
        # Depth image of 320 x 288 pixels at 5 frames per second, white LED off
        if self._k4a.k4a_device_start_cameras(self._handle, byref(Configuration(depth_mode=1, disable_streaming_indicator=True))):
            self._k4a.k4a_device_close(self._handle)
            raise OSError(_("the depth engine does not start. It needs a signed-in desktop and OpenGL 4.4"))

    def get_capture(self, timeout):
        capture = c_void_p()
        if self._k4a.k4a_device_get_capture(self._handle, byref(capture), timeout):
            raise TimeoutError
        image = self._k4a.k4a_capture_get_depth_image(capture)
        self._k4a.k4a_capture_release(capture)
        if not image:
            return SimpleNamespace(depth=None)
        try:
            width, height, stride = (getattr(self._k4a, f"k4a_image_get_{name}")(image) for name in ("width_pixels", "height_pixels", "stride_bytes"))
            depth = np.frombuffer(string_at(self._k4a.k4a_image_get_buffer(image), stride * height), np.uint16).reshape(height, -1)[:, :width]
        finally:
            self._k4a.k4a_image_release(image)
        return SimpleNamespace(depth=depth)

    def stop(self):
        self._k4a.k4a_device_stop_cameras(self._handle)
        self._k4a.k4a_device_close(self._handle)
