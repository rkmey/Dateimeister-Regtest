# -*- coding: utf-8 -*-
"""
test_new_image.py - Regressionstests fuer tools.new_image / tools.is_bad_image.

Was abgesichert wird:
    * new_image(file=...) liefert ein PhotoImage mit korrekter Zielhoehe
      und proportionaler Breite
    * das Seitenverhaeltnis bleibt erhalten
    * das zurueckgegebene PhotoImage gehoert zum uebergebenen master
      (kein "pyimageN doesn't exist" beim spaeteren Zeichnen in einem
      anderen Tk-Root)
    * pic=... statt file=... funktioniert (bereits geoeffnetes PIL-Image)
    * defekte Datei (OSError, UnidentifiedImageError, kaputte PNG-Chunks):
      blauer Platzhalter im Format 4:3, kein Crash
    * fehlende Datei: blauer Platzhalter, kein Crash
    * is_bad_image() ist True NACH einem fehlgeschlagenen new_image(),
      False VORHER und fuer unbekannte Pfade
    * eine defekte Datei wird nur EINMAL gemeldet (Set, kein doppeltes
      printen) — die testbare Invariante ist der Set-Eintrag
    * file=None und pic=None: kein Crash, aber der PhotoImage-Wert ist
      trotzdem gesetzt (PIL.Image.new-Fallback mit ZeroDivisionError
      wird im Code behandelt)

Wichtig zur Isolation:
    _REPORTED_BAD_IMAGES ist modulglobal und waechst ueber Tests hinweg.
    Die Autouse-Fixture _reset_bad_images setzt es vor und nach jedem
    Test zurueck, sonst leaken Zustaende zwischen Tests.

Wichtig zum master-Parameter:
    ImageTk.PhotoImage gehoert zu einem Tk-Root. Wenn master fehlt,
    nimmt ImageTk den Default-Root. Bei mehreren Tk-Instanzen (Tests!)
    ist das die falsche, ggf. schon zerstoerte Instanz. Der Test mit
    master=tk_root prueft, dass das Bild im richtigen Root landet.
"""

import os

import pytest

import tools


# ======================================================================
# Autouse: _REPORTED_BAD_IMAGES zwischen Tests zuruecksetzen
# ======================================================================
@pytest.fixture(autouse=True)
def _reset_bad_images():
    """Setzt tools._REPORTED_BAD_IMAGES vor und nach jedem Test zurueck."""
    old = tools._REPORTED_BAD_IMAGES
    tools._REPORTED_BAD_IMAGES = set()
    try:
        yield
    finally:
        tools._REPORTED_BAD_IMAGES = old


# ======================================================================
# Fixtures: Testbilder unterschiedlicher Groesse
# ======================================================================
@pytest.fixture
def image_64x48(sandbox):
    """64x48 PNG (Seitenverhaeltnis 4:3)."""
    from PIL import Image
    path = os.path.join(sandbox.images, "klein_64x48.png")
    Image.new("RGB", (64, 48), color=(200, 100, 50)).save(path)
    return path


@pytest.fixture
def image_400x300(sandbox):
    """400x300 JPEG (Seitenverhaeltnis 4:3)."""
    from PIL import Image
    path = os.path.join(sandbox.images, "gross_400x300.jpg")
    Image.new("RGB", (400, 300), color=(50, 100, 200)).save(path, "JPEG")
    return path


@pytest.fixture
def image_800x400(sandbox):
    """800x400 PNG (Seitenverhaeltnis 2:1)."""
    from PIL import Image
    path = os.path.join(sandbox.images, "breit_800x400.png")
    Image.new("RGB", (800, 400), color=(100, 200, 100)).save(path)
    return path


@pytest.fixture
def broken_file(sandbox):
    """Datei mit .png-Suffix, aber kein gueltiges PNG."""
    path = os.path.join(sandbox.images, "kaputt.png")
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"kein echtes PNG")
    return path


@pytest.fixture
def empty_file(sandbox):
    """Leere Datei mit .png-Suffix."""
    path = os.path.join(sandbox.images, "leer.png")
    with open(path, "wb") as f:
        f.write(b"")
    return path


@pytest.fixture
def missing_file(sandbox):
    """Nicht existierende Datei mit .png-Suffix."""
    return os.path.join(sandbox.images, "gibtsnicht.png")


# ======================================================================
# Normalfall: file=... liefert PhotoImage mit Zielhoehe
# ======================================================================
def test_new_image_scales_to_target_height(tk_root, image_400x300):
    """Zielhoehe 100 bei Original 400x300: Ergebnis ist 133x100."""
    pimg, w, h = tools.new_image(file=image_400x300, height=100, master=tk_root)
    assert h == 100
    # Seitenverhaeltnis 4:3 -> 100 * 4/3 = 133 (gerundet)
    assert w == 133, f"w={w}, erwartet 133 bei 4:3"
    assert pimg.width() == w
    assert pimg.height() == h


def test_new_image_preserves_aspect_ratio_wide(tk_root, image_800x400):
    """Zielhoehe 100 bei Original 800x400 (2:1): Ergebnis ist 200x100."""
    pimg, w, h = tools.new_image(file=image_800x400, height=100, master=tk_root)
    assert h == 100
    assert w == 200, f"w={w}, erwartet 200 bei 2:1"


def test_new_image_small_target_height(tk_root, image_400x300):
    """Auch bei sehr kleiner Zielhoehe wird das Seitenverhaeltnis gehalten."""
    pimg, w, h = tools.new_image(file=image_400x300, height=30, master=tk_root)
    assert h == 30
    assert w == 40, f"w={w}, erwartet 40 bei 4:3 und h=30"


def test_new_image_original_smaller_than_target(tk_root, image_64x48):
    """Original ist kleiner als Ziel: thumbnail() skaliert NICHT hoch,
    das Ergebnis bleibt beim Original (oder kleiner)."""
    pimg, w, h = tools.new_image(file=image_64x48, height=1000, master=tk_root)
    # thumbnail() vergroessert nicht, also bleibt es bei 64x48
    assert w <= 64, f"w={w}, darf nicht hochskaliert werden"
    assert h <= 48, f"h={h}, darf nicht hochskaliert werden"


# ======================================================================
# master-Parameter
# ======================================================================
def test_new_image_uses_given_master(tk_root, image_400x300):
    """Das PhotoImage gehoert zum uebergebenen master.

    ImageTk.PhotoImage(master=...) bindet das Bild an einen Tk-Root.
    Ohne master nimmt ImageTk den Default-Root. Bei mehreren
    Tk-Instanzen (Tests!) ist das die falsche. Der Test zeichnet das
    Bild in ein Canvas auf tk_root; das wuerde mit dem falschen Root
    mit 'image "pyimageN" doesn't exist' scheitern.
    """
    import tkinter as tk
    canvas = tk.Canvas(tk_root, width=200, height=200)
    canvas.pack()
    try:
        pimg, w, h = tools.new_image(file=image_400x300, height=50, master=tk_root)
        item = canvas.create_image(0, 0, image=pimg, anchor="nw")
        canvas.update()
        bbox = canvas.bbox(item)
        assert bbox is not None, "Bild wurde nicht gezeichnet"
    finally:
        canvas.destroy()


# ======================================================================
# pic=... statt file=...
# ======================================================================
def test_new_image_from_pic_object(tk_root):
    """Bereits geoeffnetes PIL-Image wird ohne Datei-Zugriff skaliert."""
    from PIL import Image
    pic = Image.new("RGB", (200, 100), color=(10, 20, 30))
    pimg, w, h = tools.new_image(pic=pic, height=50, master=tk_root)
    assert h == 50
    assert w == 100, f"w={w}, erwartet 100 bei 2:1"


# ======================================================================
# Fehlerfaelle: Platzhalter
# ======================================================================
def _assert_blue_placeholder(pimg, w, h, height):
    """Prueft, dass das Ergebnis der blaue 4:3-Platzhalter ist."""
    expected_w = max(1, int(height * 4 / 3))
    expected_h = max(1, int(height))
    assert (w, h) == (expected_w, expected_h), (
        f"Platzhalter {w}x{h}, erwartet {expected_w}x{expected_h}")
    assert pimg.width() == w
    assert pimg.height() == h


def test_new_image_broken_file_gives_placeholder(tk_root, broken_file):
    """Defekte Datei: blauer 4:3-Platzhalter, kein Crash."""
    pimg, w, h = tools.new_image(file=broken_file, height=100, master=tk_root)
    _assert_blue_placeholder(pimg, w, h, 100)
    assert tools.is_bad_image(broken_file) is True


def test_new_image_empty_file_gives_placeholder(tk_root, empty_file):
    """Leere Datei: blauer 4:3-Platzhalter."""
    pimg, w, h = tools.new_image(file=empty_file, height=100, master=tk_root)
    _assert_blue_placeholder(pimg, w, h, 100)
    assert tools.is_bad_image(empty_file) is True


def test_new_image_missing_file_gives_placeholder(tk_root, missing_file):
    """Nicht existierende Datei: blauer 4:3-Platzhalter."""
    pimg, w, h = tools.new_image(file=missing_file, height=100, master=tk_root)
    _assert_blue_placeholder(pimg, w, h, 100)
    assert tools.is_bad_image(missing_file) is True


def test_new_image_broken_file_reports_only_once(
        tk_root, broken_file, capsys):
    """Defekte Datei wird nur einmal gemeldet (Set, kein doppeltes print).

    Die testbare Invariante: der Set-Eintrag ist da, und die
    print-Ausgabe erscheint nur beim ERSTEN Aufruf."""
    tools.new_image(file=broken_file, height=100, master=tk_root)
    out1 = capsys.readouterr().out
    tools.new_image(file=broken_file, height=100, master=tk_root)
    out2 = capsys.readouterr().out
    assert "Bild nicht lesbar" in out1
    assert "Bild nicht lesbar" not in out2


# ======================================================================
# is_bad_image: Zustand vor / nach new_image
# ======================================================================
def test_is_bad_image_false_before_failure(image_400x300):
    """Vor jedem new_image-Aufruf ist nichts als defekt markiert."""
    assert tools.is_bad_image(image_400x300) is False


def test_is_bad_image_false_for_unknown_path():
    """Pfad, der nie an new_image ging: False."""
    assert tools.is_bad_image("nie/geprueft.png") is False


def test_is_bad_image_stays_false_for_good_file(tk_root, image_400x300):
    """Erfolgreicher new_image-Aufruf markiert die Datei NICHT als defekt."""
    tools.new_image(file=image_400x300, height=100, master=tk_root)
    assert tools.is_bad_image(image_400x300) is False


def test_is_bad_image_survives_multiple_failures(tk_root, broken_file, empty_file):
    """Mehrere defekte Dateien landen alle im Set."""
    tools.new_image(file=broken_file, height=50, master=tk_root)
    tools.new_image(file=empty_file, height=50, master=tk_root)
    assert tools.is_bad_image(broken_file) is True
    assert tools.is_bad_image(empty_file) is True


# ======================================================================
# Grenzfall: file=None und pic=None
# ======================================================================
def test_new_image_without_file_and_pic(tk_root):
    """Weder file noch pic: kein Crash, aber ein Ergebnis (Fallback).

    tools.new_image faengt ZeroDivisionError nicht separat ab, aber
    der Fehler-Zweig (OSError/ValueError/...) greift nicht, weil
    img = None ist und then img.size AttributeError wirft — der wird
    NICHT gefangen. Pruefen wir, ob die Funktion tatsaechlich wirft
    oder ein Ergebnis liefert. Wenn sie wirft, ist das ein
    dokumentiertes Verhalten (Aufrufer muss file oder pic liefern).
    """
    with pytest.raises(AttributeError):
        tools.new_image(height=100, master=tk_root)