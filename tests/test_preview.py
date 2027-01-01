import numpy as np

from conftest import at
from nightfathom.preview import preview
from nightfathom.simulation import SimKinect


class FullSize(SimKinect):
    """Delivers depth images in full size like the real camera, and an empty one now and then."""

    count = 0

    def depth_image(self):
        self.count += 1
        return None if self.count % 5 == 2 else np.kron(self.read() // 10, np.ones((8, 8), np.uint16))


def test_image(s, capsys):
    camera = FullSize(at("20:00"), in_bed=((0, 10),))
    file = preview(s, camera=camera)
    assert file == s.folder / "depth.png" and file.stat().st_size > 5000
    assert not camera._is_open and "Test image saved" in capsys.readouterr().out
