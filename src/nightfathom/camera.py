"""Azure Kinect: depth only, reduced at once to a coarse grid of 40 x 36 distances."""

from __future__ import annotations

import os
import sys
import time

import numpy as np

from nightfathom.i18n import _

FPS = 5                      # frames per second, plenty for breathing
TILE = 8                     # this many pixels squared are averaged into one value
UNIT_MM = 0.1                # stored resolution in mm
GRID = (36, 40)              # rows, columns
FIELD_OF_VIEW = (75, 65)     # degrees, horizontal and vertical


class CameraError(Exception):
    """Temporary, for example a USB dropout: try again later."""


class PackageMissing(SystemExit):
    """Needs a human: end the program with an explanation."""


def shrink(depth: np.ndarray) -> np.ndarray:
    """Depth image (mm, 0 = invalid) -> grid in steps of 0.1 mm (0 = invalid)."""
    k = TILE
    rows, columns = depth.shape[0] // k, depth.shape[1] // k
    b = depth[:rows * k, :columns * k].reshape(rows, k, columns, k).transpose(0, 2, 1, 3).reshape(rows, columns, k * k)
    b = np.sort(b, axis=2)                               # invalid pixels come first
    n = (b > 0).sum(axis=2)
    median = np.take_along_axis(b, (k * k - n + (n - 1) // 2)[..., None], axis=2).astype(np.float32)
    # Mean around the median. Pixels far away from it (edges) count less and less
    offset = b.astype(np.float32) - median
    weight = np.where(b > 0, np.clip(1 - (offset / 150) ** 2, 0, None) ** 2, 0)
    mean = median[..., 0] + (weight * offset).sum(axis=2) / np.maximum(weight.sum(axis=2), 1e-6)
    mean[n < k * k // 2] = 0
    units = np.round(mean / UNIT_MM)
    units[units > np.iinfo(np.uint16).max] = 0
    return units.astype(np.uint16)


def _device():
    """A Kinect that is not started yet."""
    if sys.platform != "win32":
        from nightfathom import kinect_linux
        try:
            return kinect_linux.Device()
        except OSError:
            file = kinect_linux.PACKAGE.rsplit("/", 1)[1]
            raise PackageMissing(_("Microsoft's Kinect library is missing. Install it with:")
                                 + f"\nwget {kinect_linux.PACKAGE}\nsudo apt install ./{file}")
    pyk4a = _pyk4a()
    return pyk4a.PyK4A(pyk4a.Config(
        color_resolution=pyk4a.ColorResolution.OFF,      # color camera stays off
        depth_mode=pyk4a.DepthMode.NFOV_2X2BINNED,       # 320 x 288 pixels, 0.5 to 5.5 m
        camera_fps=pyk4a.FPS[f"FPS_{FPS}"],
        synchronized_images_only=False,                  # required when color is off
        disable_streaming_indicator=True,                # white LED off
    ))


def _pyk4a():
    if sys.version_info < (3, 10) and int(np.__version__.split(".")[0]) >= 2:
        raise PackageMissing(_("With Python 3.9 the Kinect package needs NumPy 1, installed is {version}. Fix it with:",
                               version=np.__version__) + f'\n"{sys.executable}" -m pip install "numpy<2"')
    try:
        import pyk4a
    except ModuleNotFoundError:
        raise PackageMissing(_("The Kinect package is missing. Install it with:") + f'\n"{sys.executable}" -m pip install pyk4a-bundle')
    except ImportError as error:
        raise PackageMissing(_("pyk4a is installed but does not load. Usually the 'Microsoft Visual C++ Redistributable (x64)' "
                               "is missing.") + f"\n{error}")
    return pyk4a


class Kinect:
    """The clock belongs to the camera, so that the simulation can play a night in time lapse."""

    now = staticmethod(time.time)
    sleep = staticmethod(time.sleep)

    def __init__(self):
        self._device = None

    def open(self):
        device = _device()
        try:
            device.start()
        except Exception as error:
            raise CameraError(_("The Kinect does not start ({error}). Check its power supply and the USB 3 port, and close "
                                "other Kinect programs.", error=str(error) or type(error).__name__)) from error
        self._device = device

    def depth_image(self):
        """Full depth image in mm (only for the preview), None for an empty frame."""
        try:
            return self._device.get_capture(timeout=10000).depth
        except Exception as error:
            raise CameraError(_("Lost the connection to the Kinect ({error})", error=type(error).__name__)) from error

    def read(self):
        depth = self.depth_image()
        return None if depth is None else shrink(depth)

    def close(self):
        device, self._device = self._device, None
        if device is not None:
            try:
                device.stop()
            except Exception:                            # cable pulled: nothing left to save here
                pass


def new_camera(live=False):
    """The Kinect, or a simulated one if NIGHTFATHOM_CAMERA says so (for tests, and for trying things out without a camera).

    live: even the simulated one runs in real time."""
    kind = os.environ.get("NIGHTFATHOM_CAMERA")
    if kind:
        from nightfathom.simulation import simulated
        return simulated("live" if live else kind)
    return Kinect()
