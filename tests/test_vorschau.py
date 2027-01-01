import numpy as np

from conftest import uhr
from tiefschlaf.simulation import SimKinect
from tiefschlaf.vorschau import vorschau


class Volles(SimKinect):
    """Liefert wie die echte Kamera Tiefenbilder in voller Größe, ab und zu ein leeres."""

    anzahl = 0

    def tiefenbild(self):
        self.anzahl += 1
        return None if self.anzahl % 5 == 2 else np.kron(self.lies() // 10, np.ones((8, 8), np.uint16))


def test_testbild(e, capsys):
    kamera = Volles(uhr("20:00"), im_bett=((0, 10),))
    datei = vorschau(e, kamera=kamera)
    assert datei == e.ordner / "tiefenbild.png" and datei.stat().st_size > 5000
    assert not kamera._offen and "Testbild gespeichert" in capsys.readouterr().out
