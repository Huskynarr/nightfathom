"""Test image for aligning the camera, on request with time to lie down."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from nightfathom.camera import CameraError, new_camera
from nightfathom.i18n import _, number
from nightfathom.settings import Settings, target_folder
from nightfathom.themes import active


def beep(count=1):
    for _beep in range(count):
        try:
            import winsound
            winsound.Beep(880, 300)
        except Exception:
            print("\a", end="", flush=True)
        time.sleep(0.15)


def preview(s: Settings, seconds=0, camera=None) -> Path | None:
    import matplotlib.pyplot as plt

    colors = plt.get_cmap("Blues_r").with_extremes(bad="#ffc9ae")
    camera = camera or new_camera()
    try:
        camera.open()
    except CameraError as error:
        raise SystemExit(f"{error}\n" + _("If the scheduled night is already waiting in the background, only the command stop "
                                          "frees the camera."))
    _theme, color = active()
    fig, ax = plt.subplots(figsize=(7, 6.6), facecolor=color["background"])
    window = plt.get_backend().lower() != "agg"          # without a window system only save an image
    image = ax.imshow(np.zeros((288, 320)), cmap=colors)
    ax.set(xticks=[], yticks=[])
    fig.text(0.5, 0.03, _("Upper body in the middle, 1 to 2 m away, seen at an angle from above.\n"
                          "Dark = close, orange = no measurement (always so in the corners). Close the window to finish."),
             ha="center", fontsize=9, color=color["ink"])
    if window:
        plt.show(block=False)
    if seconds:
        print(_("Test image in {seconds} seconds, lie down. You will hear a beep when it is taken.", seconds=seconds))
    latest, count, start = None, 0, time.time()
    try:
        while plt.fignum_exists(fig.number) and (window or seconds or count < 10):
            depth = camera.depth_image()
            if depth is None or not depth.any():
                continue
            count += 1
            latest = np.where(depth > 0, depth, np.nan)
            limits = np.nanpercentile(latest, [2, 98])
            image.set_data(latest)
            image.set_clim(*limits)
            left = start + seconds - time.time()
            if seconds and left > 0:
                ax.set_title(_("Test image in {seconds} s", seconds=f"{left:.0f}"), color=color["ink"])
            else:
                middle = depth[124:164, 140:180]
                valid = middle[middle > 0]
                meters = number(np.median(valid) / 1000 if valid.size else None, 2)
                ax.set_title(_("Distance in the middle: {meters} m", meters=meters), color=color["ink"])
            if window:
                plt.pause(0.05)
            if seconds and left <= 0:
                beep(2)
                break
    except CameraError as error:
        plt.close(fig)
        raise SystemExit(str(error)) from error
    except KeyboardInterrupt:
        pass
    except Exception:
        if plt.fignum_exists(fig.number):                # only ignore errors while the window is being closed
            raise
    finally:
        camera.close()
    file = None
    if latest is not None:
        file = target_folder(s) / "depth.png"
        plt.imsave(file, latest.repeat(3, 0).repeat(3, 1), cmap=colors, vmin=limits[0], vmax=limits[1])
        print(_("Test image saved: {file}", file=file))
    if seconds and window and plt.fignum_exists(fig.number):
        print(_("The image stays open until you close the window."))
        plt.show()
    plt.close(fig)
    return file
