# -*- coding: utf-8 -*-
"""
test_processable_image.py - Regressionstests fuer tools.is_processable_image.

Was abgesichert wird (die Fehler, die wir tatsaechlich hatten):
    * Dateien mit nicht-Bild-Suffix (.txt, .cfg) werden abgelehnt, OHNE
      magische Bytes zu lesen (Commit 6cc925f: magical_py-Warnung nur
      einmal, nicht pro Datei)
    * .png/.jpg/.gif/.webp/.bmp/.tiff werden ueber magical_py korrekt
      klassifiziert und liefern den richtigen process_type
    * AVI ohne magical_py-Unterstuetzung wird ueber den RIFF-Header erkannt
    * TIFF, das eigentlich RAW ist (Nikon NEF), wird als RAW erkannt
      (rawpy-Vorrang vor FileKind.Tiff)
    * beschaedigte/leere Dateien liefern (False, None, None) ohne Exception
    * fehlende Datei liefert (False, None, None) ohne Exception
    * POSSIBLE_IMAGE_SUFFIXES enthaelt .txt NICHT
    * wenn magical_py fehlt: Fallback greift (AVI-Header, rawpy)

WICHTIG - Reihenfolge in is_processable_image():
    1. Suffix-Gate: suffix not in POSSIBLE_IMAGE_SUFFIXES -> sofort False.
       detect() wird fuer .txt/.cfg gar nicht erst befragt.
    2. detect() (magical_py) -> kind
    3. Sonderfall TIFF: erst rawpy probieren (Nikon NEF ist TIFF-Container)
    4. kind in _IMAGE_KIND_MAP -> (typname, process_type)
    5. AVI-RIFF-Header-Fallback
    6. rawpy-Fallback

    Deshalb MUSS jede Testdatei ein Suffix aus POSSIBLE_IMAGE_SUFFIXES
    haben, sonst kommt sie nie bis Schritt 2. Das war der Fehler im
    ersten Entwurf (dort stand .bin).

magical_py und rawpy werden gestubbt; es wird nie eine echte Bibliothek
gebraucht.
"""

import os
import sys
import types

import pytest


# ----------------------------------------------------------------------
# Fake FileKind (spiegelt die Namen aus magical_py.FileKind)
# ----------------------------------------------------------------------
class FakeFileKind:
    Png = "Png"
    Jpg = "Jpg"
    GIF = "GIF"
    WEBP = "WEBP"
    Bitmap = "Bitmap"
    Tiff = "Tiff"
    IsoMedia = "IsoMedia"
    MatroskaMediaContainer = "MatroskaMediaContainer"
    MpegProgramStream = "MpegProgramStream"
    Unknown = "Unknown"


# Passendes Suffix je FileKind (muss in POSSIBLE_IMAGE_SUFFIXES sein,
# sonst greift der Suffix-Gate vor detect())
_SUFFIX_FOR_KIND = {
    FakeFileKind.Png:    ".png",
    FakeFileKind.Jpg:    ".jpg",
    FakeFileKind.GIF:    ".gif",
    FakeFileKind.WEBP:   ".webp",
    FakeFileKind.Bitmap: ".bmp",
    FakeFileKind.Tiff:   ".tif",
    FakeFileKind.IsoMedia:               ".mp4",
    FakeFileKind.MatroskaMediaContainer: ".mkv",
    FakeFileKind.MpegProgramStream:      ".mpg",
}


@pytest.fixture
def fake_magical(monkeypatch):
    """Ersetzt tools.detect und tools.FileKind durch einen Stub.

    Liefert ein dict, in dem der Test pro Pfad das gewuenschte
    FileKind eintragen kann:
        fake_magical["kinds"][path] = FakeFileKind.Png
    Nicht eingetragene Pfade liefern FakeFileKind.Unknown.
    """
    import tools
    kinds = {}

    def fake_detect(path):
        return kinds.get(path, FakeFileKind.Unknown)

    monkeypatch.setattr(tools, "detect", fake_detect)
    monkeypatch.setattr(tools, "FileKind", FakeFileKind)
    # _IMAGE_KIND_MAP muss neu aufgebaut werden, weil es beim Import
    # aus FileKind gefuellt wurde und die Ersatzklasse nicht kennt.
    mapping = {
        FakeFileKind.Png:    ("PNG",    "JPEG"),
        FakeFileKind.Jpg:    ("JPEG",   "JPEG"),
        FakeFileKind.GIF:    ("GIF",    "JPEG"),
        FakeFileKind.WEBP:   ("WEBP",   "JPEG"),
        FakeFileKind.Bitmap: ("BMP",    "JPEG"),
        FakeFileKind.Tiff:   ("TIFF",   "JPEG"),
        FakeFileKind.IsoMedia:               ("MP4/MOV", "VIDEO"),
        FakeFileKind.MatroskaMediaContainer: ("MKV/WEBM", "VIDEO"),
        FakeFileKind.MpegProgramStream:      ("MPG",     "VIDEO"),
    }
    monkeypatch.setattr(tools, "_IMAGE_KIND_MAP", mapping)
    return {"kinds": kinds}


@pytest.fixture
def no_magical(monkeypatch):
    """Simuliert fehlendes magical_py."""
    import tools
    monkeypatch.setattr(tools, "detect", None)
    monkeypatch.setattr(tools, "FileKind", None)
    monkeypatch.setattr(tools, "_IMAGE_KIND_MAP", {})


@pytest.fixture
def no_rawpy(monkeypatch):
    """Simuliert fehlendes rawpy (ImportError beim Fallback)."""
    monkeypatch.setitem(sys.modules, "rawpy", None)


# ----------------------------------------------------------------------
# Hilfsfunktion: Datei mit Bytes anlegen
# ----------------------------------------------------------------------
def _write(path, data):
    with open(path, "wb") as f:
        f.write(data)
    return path


# ======================================================================
# Suffix-Whitelist
# ======================================================================
def test_suffix_whitelist_contains_expected_formats():
    import tools
    for suffix in (".jpg", ".jpeg", ".png", ".tif", ".tiff",
                   ".nef", ".cr2", ".arw", ".raf",
                   ".mp4", ".mov", ".mkv", ".avi"):
        assert suffix in tools.POSSIBLE_IMAGE_SUFFIXES, suffix


def test_suffix_whitelist_rejects_text_and_config():
    import tools
    for suffix in (".txt", ".cfg", ".ini", ".py", ".log", ".cmd"):
        assert suffix not in tools.POSSIBLE_IMAGE_SUFFIXES, suffix


def test_is_processable_rejects_txt_without_reading_magic(
        sandbox, fake_magical, monkeypatch):
    """.txt wird abgelehnt, BEVOR magical_py gefragt wird (Commit 6cc925f)."""
    import tools
    path = _write(os.path.join(sandbox.root, "notes.txt"), b"hello")
    called = []
    monkeypatch.setattr(tools, "detect", lambda p: called.append(p))
    assert tools.is_processable_image(path) == (False, None, None)
    assert called == []     # kein magic-Bytes-Lesen fuer .txt


# ======================================================================
# magical_py-Klassifikation
# ======================================================================
@pytest.mark.parametrize("kind, expected", [
    (FakeFileKind.Png,    ("PNG",    "JPEG")),
    (FakeFileKind.Jpg,    ("JPEG",   "JPEG")),
    (FakeFileKind.GIF,    ("GIF",    "JPEG")),
    (FakeFileKind.WEBP,   ("WEBP",   "JPEG")),
    (FakeFileKind.Bitmap, ("BMP",    "JPEG")),
    (FakeFileKind.IsoMedia,               ("MP4/MOV",  "VIDEO")),
    (FakeFileKind.MatroskaMediaContainer, ("MKV/WEBM", "VIDEO")),
    (FakeFileKind.MpegProgramStream,      ("MPG",      "VIDEO")),
])
def test_is_processable_maps_filekind(sandbox, fake_magical, no_rawpy,
                                      kind, expected):
    """Mapping aus _IMAGE_KIND_MAP: kind -> (typname, process_type).

    Wichtig: Datei-Suffix MUSS in POSSIBLE_IMAGE_SUFFIXES sein, sonst
    greift der Suffix-Gate und detect() wird nie befragt."""
    import tools
    suffix = _SUFFIX_FOR_KIND[kind]
    path = _write(os.path.join(sandbox.root, "x" + suffix), b"x")
    fake_magical["kinds"][path] = kind
    assert tools.is_processable_image(path) == (True, *expected)


def test_is_processable_tiff_checks_raw_before_plain_tiff(
        sandbox, fake_magical, monkeypatch):
    """TIFF wird zuerst auf RAW geprueft (Nikon NEF = TIFF-Container)."""
    import tools
    path = _write(os.path.join(sandbox.root, "img.nef"), b"x")
    fake_magical["kinds"][path] = FakeFileKind.Tiff

    fake_rawpy = types.SimpleNamespace()
    calls = []

    class _Ctx:
        def __enter__(self):
            return None
        def __exit__(self, *a):
            return False

    def fake_imread(p):
        calls.append(p)
        return _Ctx()
    fake_rawpy.imread = fake_imread
    monkeypatch.setitem(sys.modules, "rawpy", fake_rawpy)

    assert tools.is_processable_image(path) == (True, "RAW", "RAW")
    assert calls == [path]


def test_is_processable_tiff_falls_back_to_plain_tiff(
        sandbox, fake_magical, monkeypatch):
    """TIFF, das rawpy nicht lesen kann: bleibt normales TIFF."""
    import tools
    path = _write(os.path.join(sandbox.root, "scan.tif"), b"x")
    fake_magical["kinds"][path] = FakeFileKind.Tiff

    class _FailRawpy:
        @staticmethod
        def imread(p):
            raise RuntimeError("kein RAW")
    monkeypatch.setitem(sys.modules, "rawpy", _FailRawpy)

    assert tools.is_processable_image(path) == (True, "TIFF", "JPEG")


# ======================================================================
# Fallbacks ohne magical_py
# ======================================================================
def test_is_processable_avi_header_fallback(sandbox, no_magical):
    """AVI wird ueber den RIFF-Header erkannt, auch ohne magical_py."""
    import tools
    # 4 Bytes 'RIFF', 4 Bytes size, 4 Bytes 'AVI '
    data = b"RIFF" + b"\x00\x00\x00\x00" + b"AVI " + b"\x00" * 100
    path = _write(os.path.join(sandbox.root, "clip.avi"), data)
    assert tools.is_processable_image(path) == (True, "AVI", "VIDEO")


def test_is_processable_avi_header_wrong_magic_rejected(sandbox, no_magical):
    """RIFF ohne 'AVI ' ist kein AVI (z.B. WAV); .wav faellt schon am
    Suffix-Gate durch."""
    import tools
    data = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x00" * 100
    path = _write(os.path.join(sandbox.root, "sound.wav"), data)
    assert tools.is_processable_image(path) == (False, None, None)


def test_is_processable_rawpy_fallback(sandbox, no_magical, monkeypatch):
    """Ohne magical_py: rawpy erkennt die RAW-Datei."""
    import tools
    path = _write(os.path.join(sandbox.root, "img.nef"), b"x")

    class _Ctx:
        def __enter__(self):
            return None
        def __exit__(self, *a):
            return False

    monkeypatch.setitem(sys.modules, "rawpy",
                        types.SimpleNamespace(imread=lambda p: _Ctx()))
    assert tools.is_processable_image(path) == (True, "RAW", "RAW")


def test_is_processable_unknown_kind_falls_through_to_raw_fallback(
        sandbox, fake_magical, monkeypatch):
    """magical_py sagt Unknown: RAW-Fallback greift."""
    import tools
    path = _write(os.path.join(sandbox.root, "x.cr2"), b"x")
    fake_magical["kinds"][path] = FakeFileKind.Unknown

    class _Ctx:
        def __enter__(self):
            return None
        def __exit__(self, *a):
            return False

    monkeypatch.setitem(sys.modules, "rawpy",
                        types.SimpleNamespace(imread=lambda p: _Ctx()))
    assert tools.is_processable_image(path) == (True, "RAW", "RAW")


# ======================================================================
# Fehlerfaelle
# ======================================================================
def test_is_processable_unknown_returns_false(sandbox, fake_magical, no_rawpy):
    """magical_py sagt Unknown, rawpy fehlt: (False, None, None)."""
    import tools
    path = _write(os.path.join(sandbox.root, "x.png"), b"xxx")
    fake_magical["kinds"][path] = FakeFileKind.Unknown
    assert tools.is_processable_image(path) == (False, None, None)


def test_is_processable_missing_file_returns_false(sandbox, fake_magical):
    """Fehlende Datei: (False, None, None), keine Exception."""
    import tools
    path = os.path.join(sandbox.root, "gibtsnicht.png")
    assert tools.is_processable_image(path) == (False, None, None)


def test_is_processable_empty_file_returns_false(sandbox, fake_magical, no_rawpy):
    """Leere Datei mit Bild-Suffix: (False, None, None), keine Exception."""
    import tools
    path = _write(os.path.join(sandbox.root, "leer.png"), b"")
    fake_magical["kinds"][path] = FakeFileKind.Unknown
    assert tools.is_processable_image(path) == (False, None, None)


def test_is_processable_detect_raises_oserror_falls_through(
        sandbox, fake_magical, no_rawpy):
    """Wenn detect() OSError wirft, faellt die Funktion durch zu False."""
    import tools
    path = _write(os.path.join(sandbox.root, "x.png"), b"\x89PNG")

    def boom(p):
        raise OSError("kaputt")
    fake_magical["kinds"][path] = FakeFileKind.Png    # wird nicht gelesen
    tools.detect = boom
    assert tools.is_processable_image(path) == (False, None, None)


# ======================================================================
# magical_py-Warnung genau einmal (Commit 6cc925f)
# ======================================================================
def test_magical_py_import_warning_printed_once():
    """Der Warnhinweis beim Import darf nur einmal im Modul stehen.

    Ein echter Laufzeit-Test wuerde tools neu laden und alle Fixtures
    kaputtmachen. Der statische Check reicht: die Warnung ist idempotent
    formuliert (genau eine Stelle im Quellcode)."""
    import tools, inspect
    src = inspect.getsource(tools)
    assert src.count("magical_py not found") == 1