# -*- coding: utf-8 -*-
# Stand: 2026-11-30 (Suffix-Zaehlung: dict_suffixes_count in den
# dg-Fixtures, 5-Tupel-Rueckgabe in test_dateimeister_with_select_list)
# Stand: 2026-11-02 (2. Korrekturlauf: 7 Testfehler behoben) -- aktuelle
# Version mit PROGRAM_HOME-Bootstrap.
# Erkennungszeichen: _PROJECT = (os.environ.get("PROGRAM_HOME") ...)
# steht kurz nach den Imports, VOR "import Undo_Redo as UR".
# TestFormatFocal enthaelt die Zeile: assert RL._format_focal(12.5) == "12 mm"
r"""
Pytest-Suite für die Dateimeister-Module (charakterisierende Tests).

Abgedeckte Module (ohne laufenden Tk-Event-Loop testbar):
    - Undo_Redo
    - dateimeister_config_xml
    - ini_validator (+ dateimeister_ini_properties)
    - dateimeister_generator (parse_dir_list / skip_dirs / process_file / dateimeister)
    - remove_rendertype_from_xml
    - rawpy_loader (mit Fake-rawpy, keine echten RAW-Dateien nötig)
    - tools (EventManager, parse_title, _case_walk, Konstanten)
    - print_utils (reine Hilfsfunktionen, Dry-Run)
    - Dateimeister_FSVideo.format_time

Die Hauptanwendung Dateimeister_support wird in der EIGENEN Datei
test_dateimeister_support.py getestet (siehe zweite Suite).

Diatisch ist derzeit bewusst NICHT abgedeckt (Wunsch des Autors).

Nicht abgedeckt (brauchen einen laufenden Tk-Event-Loop bzw. externe
Prozesse wie mpv/ffprobe und sind ohne Refactoring nicht sinnvoll
unit-testbar):
    MyFSImage, MyFSVideo (ausser format_time), MyDuplicates,
    MyCameraTreeview, MyMessagesWindow,
    MyProcesslistWindow, VideoPlayer, MpvIPC, PrintPreview, MyThumbnail,
    BusyDialog, DirChecker, create_widgets_from_dict.

Platzierung und Aufruf (pytest kann aus einem BELIEBIGEN Verzeichnis
gestartet werden):
    python -m pytest /pfad/zu/test_dateimeister_suite.py -v
    Die Dateimeister-Module werden in dieser Reihenfolge gesucht:
      1. Umgebungsvariable PROGRAM_HOME
         cmd:        set PROGRAM_HOME=C:\Arbeit\Python\Dateimeister
         PowerShell: $env:PROGRAM_HOME = "C:\Arbeit\Python\Dateimeister"
      2. Umgebungsvariable DATEIMEISTER_PROJECT (alter Name)
      3. das Verzeichnis, in dem diese Testdatei liegt (Datei einfach
         neben die Module legen, dann ist keine Variable nötig)

Sandbox: Alle Schreiboperationen dieser Suite laufen ausschließlich
    über tmp_path-Fixtures; die echte Dateimeister.ini und die darin
    bekannten Verzeichnisse werden nie geladen bzw. berührt. Zur
    Kontrolle prüft der autouse-Session-Fixture _project_dir_untouched
    nach dem Testlauf, dass sich im Projektverzeichnis (PROGRAM_HOME)
    keine Datei geändert hat (ausgenommen __pycache__ / .pytest_cache).

Hinweise zu Auffälligkeiten, die beim Schreiben der Tests aufgefallen
sind (die Tests dokumentieren das aktuelle Verhalten, siehe auch die
Kommentare an den betrollen Fällen):
    1. dateimeister_generator.process_file: dict_relpath wurde bis zum
       02.11.2026 als EIN Schluessel pro relpath angelegt (der Zerlegungs-
       regex konnte nie matchen, 'ext' waere undefiniert gewesen). Nach
       der Korrektur: relpath und alle Parent-Verzeichnisse werden re-
       gistriert ('a', 'a/b', ...), nur der volle Pfad zaehlt die Datei;
       'zu alt'-Dateien ('o') werden nicht mehr eingetragen, da nur
       kopierte Dateien Verzeichnisse anlegen. Die Tests pinnen fest:
       Trenner in dict_relpath ist '/' (Windows liefert '\' in relpath).
    2. tools.prune_dirs benutzt os.path.isjunction -> Python >= 3.12
       erforderlich. Auf älterem Python überspringt die Suite diese
       Tests automatisch.
    3. print_utils._file_printer_extension war nicht None-sicher: bei
       abgebrochenem Druckerdialog (choose_printer) oder Standarddrucker
       kam None herein und re.search(None) warf einen TypeError. Seit
       Korrektur vom 03.11.2026 faengt die Funktion None / leer ab und
       liefert None zurueck; test_file_printer_extension_none pinnt
       das fest.
    4. dateimeister_config_xml erzeugt <config_file>/<suffix>-Knoten
       über einen Tag-String inkl. "Attribute" ('suffix name="JPG"').
       Das funktioniert nur, weil ElementTree das beim Schreiben wie
       echte Attribute serialisiert und jede Funktion die Datei neu
       parst. Innerhalb EINES Baums im Speicher würden diese Knoten
       von findall() nicht gefunden.
    5. dateimeister_config_xml.new_camera_type_suffix berechnete rc,
       gab es aber nie zurueck (Rueckgabe immer None). Seit Korrektur
       vom 03.11.2026 werden die Rueckgabecodes 0 / 1 geliefert; die
       Aufrufer in MyCameraTreeview nehmen das Ergebnis ohnehin schon
       per rc = ... entgegen (verhaltenneutral). Die beiden Tests
       pinnen 0 und 1 fest.
"""

import configparser
import io
import os
import sys
import types
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest

# ---------------------------------------------------------------------------
# Projektverzeichnis in sys.path aufnehmen. Gesucht wird in dieser
# Reihenfolge (pytest kann aus einem beliebigen Verzeichnis laufen):
#   1. Umgebungsvariable PROGRAM_HOME (manuell gesetzt)
#   2. Umgebungsvariable DATEIMEISTER_PROJECT (alter Name)
#   3. das Verzeichnis dieser Datei (Datei neben die Module legen)
# ---------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJECT = (os.environ.get("PROGRAM_HOME")
            or os.environ.get("DATEIMEISTER_PROJECT")
            or _HERE)
if _PROJECT not in sys.path:
    sys.path.insert(0, _PROJECT)

# --- leichte Module (reine Logik bzw. nur Import von tkinter/PIL) -----------
import Undo_Redo as UR
import dateimeister_config_xml as DX
import ini_validator as IV
import print_utils as PU
import rawpy_loader as RL
import tools
from dateimeister_ini_properties import dict_ini_spec as INI_SPEC_DATEIMEISTER
import remove_rendertype_from_xml as RR

# --- schwere Module: Import kann je nach installierten Paketen schiefgehen ---
try:
    import dateimeister_generator as DG
except Exception:
    DG = None

try:
    import Dateimeister_FSVideo as FSV
except Exception:
    FSV = None

requires_dg = pytest.mark.skipif(
    DG is None,
    reason="dateimeister_generator (inkl. Importkette) konnte nicht importiert werden",
)
requires_fsv = pytest.mark.skipif(
    FSV is None,
    reason="Dateimeister_FSVideo konnte nicht importiert werden",
)
needs_isjunction = pytest.mark.skipif(
    not hasattr(os.path, "isjunction"),
    reason="os.path.isjunction gibt es erst ab Python 3.12",
)

# ===========================================================================
# Sandbox: das Projektverzeichnis darf durch die Tests nicht verändert werden
# ---------------------------------------------------------------------------
# Die frueher hier definierte Session-Fixture _project_dir_untouched (samt
# _snapshot_tree) ist in die conftest.py hochgezogen - EIN Snapshot pro
# Session statt zwei (test_dateimeister_support.py hatte eine eigene Kopie).
# Der Sandbox-Schutz ist damit weiterhin aktiv, nur zentral.
# ===========================================================================


# ===========================================================================
# Undo_Redo
# ===========================================================================
class TestUndoRedo:

    @pytest.fixture
    def ur(self):
        return UR.Undo_Redo_Dateimeister(debug=False)

    def test_initial_state(self, ur):
        assert ur.processid_akt == 0
        assert ur.processid_high == 0
        assert ur.list_processids == []
        assert ur.stack_processids == []
        assert ur.get_processid_akt() == 0

    def test_undo_without_history(self, ur):
        rc, akt, undone = ur.process_undo()
        assert rc is False
        assert akt == 0
        assert undone == -1

    def test_redo_without_history(self, ur):
        rc, akt, predecessor = ur.process_redo()
        assert rc is False
        assert predecessor == -1

    def test_historize_undo_redo_flow(self, ur):
        ur.historize_process()
        assert ur.processid_akt == 10
        ur.historize_process("zweiter Schritt")
        assert ur.processid_akt == 20
        assert ur.list_processids == [10, 20]

        # Undo: 20 wandert auf den Redo-Stack, akt wird 10
        rc, akt, undone = ur.process_undo()
        assert rc is True
        assert akt == 10
        assert undone == 20
        assert ur.stack_processids == [20]

        # Redo: 20 kommt zurück, Vorgänger ist 10
        rc, akt, predecessor = ur.process_redo()
        assert rc is True
        assert akt == 20
        assert predecessor == 10
        assert ur.list_processids == [10, 20]
        assert ur.stack_processids == []

    def test_endis_buttons(self, ur):
        assert ur.endis_buttons() == (0, 0)          # nichts historisiert
        ur.historize_process()
        assert ur.endis_buttons() == (0, 0)          # nur 1 Element: kein Undo
        ur.historize_process()
        assert ur.endis_buttons() == (1, 0)
        ur.process_undo()
        assert ur.endis_buttons() == (0, 1)          # 1 Element, Redo möglich

    def test_reset(self, ur):
        ur.historize_process()
        ur.historize_process()
        ur.process_undo()
        ur.reset()
        assert ur.processid_akt == 0
        assert ur.processid_high == 0
        assert ur.list_processids == []
        assert ur.stack_processids == []

    def test_subclasses_are_independent(self):
        cam = UR.Undo_Redo_Camera(debug=False)
        dm = UR.Undo_Redo_Dateimeister(debug=False)
        cam.historize_process("Kamera")
        dm.historize_process("Dateimeister")
        assert cam.get_processid_akt() == 10
        assert dm.get_processid_akt() == 10
        assert cam.list_processids == [10]
        assert dm.list_processids == [10]


# ===========================================================================
# dateimeister_config_xml
# ===========================================================================
@pytest.fixture
def xmlfile(tmp_path):
    p = tmp_path / "config.xml"
    p.write_text("<config/>", encoding="utf-8")
    return str(p)


class TestConfigXmlIndirsOutdirs:

    def test_new_indir_create_and_update_usedate(self, xmlfile):
        DX.new_indir(xmlfile, "C:/fotos", "", "", "2024-01-01", 0)
        assert DX.get_indirs(xmlfile) == {"C:/fotos": {"usedate": "2024-01-01"}}
        DX.new_indir(xmlfile, "C:/fotos", "", "", "2024-02-02", 0)
        assert DX.get_indirs(xmlfile)["C:/fotos"]["usedate"] == "2024-02-02"

    def test_new_indir_with_type_and_config_file(self, xmlfile):
        DX.new_indir(xmlfile, "C:/fotos", "JPG", "cfg1.xml", "2024-01-01", 5)
        assert DX.get_indirs(xmlfile) == {"C:/fotos": {"usedate": "2024-01-01"}}
        cfgs = DX.get_cfgfiles(xmlfile, "C:/fotos", "JPG")
        assert cfgs == {"cfg1.xml": {"usedate": "2024-01-01", "num_images": "5"}}

    def test_new_type_adds_type_to_existing_indir(self, xmlfile):
        DX.new_indir(xmlfile, "C:/fotos", "", "", "2024-01-01", 0)
        DX.new_type(xmlfile, "C:/fotos", "RAW", "cfg2.xml", "2024-01-02", 3)
        assert DX.get_cfgfiles(xmlfile, "C:/fotos", "RAW") == {
            "cfg2.xml": {"usedate": "2024-01-02", "num_images": "3"}
        }

    def test_new_type_on_existing_type_does_nothing(self, xmlfile):
        DX.new_indir(xmlfile, "C:/fotos", "JPG", "cfg1.xml", "d1", 1)
        DX.new_type(xmlfile, "C:/fotos", "JPG", "other.xml", "d2", 9)
        assert "other.xml" not in DX.get_cfgfiles(xmlfile, "C:/fotos", "JPG")

    def test_new_type_creates_missing_indir(self, xmlfile):
        DX.new_type(xmlfile, "C:/neu", "JPG", "c.xml", "d", 1)
        assert DX.get_indirs(xmlfile) == {"C:/neu": {"usedate": "d"}}
        assert DX.get_cfgfiles(xmlfile, "C:/neu", "JPG")["c.xml"]["usedate"] == "d"

    def test_new_cfgfile_and_update_cfgfile(self, xmlfile):
        DX.new_indir(xmlfile, "in", "T", "cfg1", "d1", 1)
        # Existierenden Eintrag NICHT überschneiben (nur Meldung + num_images am type)
        DX.new_cfgfile(xmlfile, "in", "T", "cfg1", "d2", 2)
        assert DX.get_cfgfiles(xmlfile, "in", "T")["cfg1"]["usedate"] == "d1"
        # update_cfgfile ändert usedate und num_images
        DX.update_cfgfile(xmlfile, "in", "T", "cfg1", "d3", 7)
        assert DX.get_cfgfiles(xmlfile, "in", "T")["cfg1"] == {
            "usedate": "d3", "num_images": "7"
        }

    def test_delete_cfgfile(self, xmlfile):
        DX.new_indir(xmlfile, "in", "T", "cfg1", "d1", 1)
        DX.delete_cfgfile(xmlfile, "in", "T", "cfg1")
        assert DX.get_cfgfiles(xmlfile, "in", "T") == {}

    def test_delete_indir(self, xmlfile):
        DX.new_indir(xmlfile, "in", "T", "cfg1", "d1", 1)
        DX.delete_indir(xmlfile, "in")
        assert DX.get_indirs(xmlfile) == {}

    def test_outdir_create_update_delete(self, xmlfile):
        DX.new_outdir(xmlfile, "D:/ziel", "d1")
        assert DX.get_outdirs(xmlfile) == {"D:/ziel": {"usedate": "d1"}}
        DX.new_outdir(xmlfile, "D:/ziel", "d2")
        assert DX.get_outdirs(xmlfile)["D:/ziel"]["usedate"] == "d2"
        DX.delete_outdir(xmlfile, "D:/ziel")
        assert DX.get_outdirs(xmlfile) == {}


class TestConfigXmlLegacyFlatNodes:

    def test_new_subdir_and_get_subdirs(self, xmlfile):
        assert DX.new_subdir(xmlfile, "jpg", "Bilder") == 0
        # type_name wird beim Lesen grossgeschrieben
        assert DX.get_subdirs(xmlfile) == {"JPG": "Bilder"}
        assert DX.new_subdir(xmlfile, "jpg", "Neu") == 1
        assert DX.get_subdirs(xmlfile) == {"JPG": "Neu"}

    def test_new_process_image_and_get_process_image(self, xmlfile):
        assert DX.new_process_image(xmlfile, "jpg", "use_jpeg") == 0
        # suffix_name und process werden grossgeschrieben
        assert DX.get_process_image(xmlfile) == {"JPG": "USE_JPEG"}
        assert DX.new_process_image(xmlfile, "jpg", "raw") == 1
        assert DX.get_process_image(xmlfile) == {"JPG": "RAW"}


class TestConfigXmlCameras:

    def test_new_camera_create_and_update(self, xmlfile):
        assert DX.new_camera(xmlfile, "Nikon", "2024-01-01") == 0
        assert DX.new_camera(xmlfile, "Nikon", "2024-02-02") == 1
        assert DX.get_cameras(xmlfile) == {"Nikon": {"usedate": "2024-02-02"}}
        assert DX.get_cameras_usedate(xmlfile) == {"NIKON": "2024-02-02"}

    def test_new_camera_type_suffix(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        # seit Korrektur vom 03.11.2026: rc (0 = angelegt) wird zurueck-
        # gegeben - vorher lieferte die Funktion immer None, obwohl die
        # Aufrufer (MyCameraTreeview) das Ergebnis bereits per rc = ...
        # uebernahmen.
        assert DX.new_camera_type_suffix(xmlfile, "Nikon", "Photos", "JPG", "d2") == 0
        assert DX.get_cameras_types_suffixes(xmlfile) == {"NIKON": {"PHOTOS": ["JPG"]}}
        assert DX.get_cameras_usedate(xmlfile) == {"NIKON": "d2"}

    def test_new_camera_type_suffix_creates_camera(self, xmlfile):
        # Kamera fehlt: sie wird per Rekursion angelegt, rc ist 1
        assert DX.new_camera_type_suffix(xmlfile, "Fuji", "X", "RAF", "d") == 1
        assert DX.get_cameras_usedate(xmlfile) == {"FUJI": "d"}
        assert DX.get_cameras_types_suffixes(xmlfile) == {"FUJI": {"X": ["RAF"]}}

    def test_update_camera_type_suffix_rename(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        DX.new_camera_type_suffix(xmlfile, "Nikon", "Photos", "JPG", "d2")
        assert DX.update_camera_type_suffix(xmlfile, "Nikon", "Photos", "JPG", "JPEG", "d3") == 0
        assert DX.get_cameras_types_suffixes(xmlfile) == {"NIKON": {"PHOTOS": ["JPEG"]}}

    def test_update_camera_type_suffix_delete_with_empty_name(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        DX.new_camera_type_suffix(xmlfile, "Nikon", "Photos", "JPG", "d2")
        assert DX.update_camera_type_suffix(xmlfile, "Nikon", "Photos", "JPG", "", "d") == 0
        assert DX.get_cameras_types_suffixes(xmlfile) == {"NIKON": {"PHOTOS": []}}

    def test_update_camera_type_suffix_return_codes(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        DX.new_camera_type_suffix(xmlfile, "Nikon", "Photos", "JPG", "d2")
        assert DX.update_camera_type_suffix(xmlfile, "Nikon", "Photos", "XXX", "Y", "d") == 3
        assert DX.update_camera_type_suffix(xmlfile, "Nikon", "NoType", "JPG", "Y", "d") == 2
        assert DX.update_camera_type_suffix(xmlfile, "NoCam", "Photos", "JPG", "Y", "d") == 1

    def test_new_camera_type(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        assert DX.new_camera_type(xmlfile, "Nikon", "T2", "d2") == 0
        assert DX.get_cameras_types_suffixes(xmlfile) == {"NIKON": {"T2": []}}
        assert DX.new_camera_type(xmlfile, "Nikon", "T2", "d3") == 2
        assert DX.new_camera_type(xmlfile, "Nope", "T", "d") == 1

    def test_update_camera_type_rename_and_delete(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        DX.new_camera_type(xmlfile, "Nikon", "T2", "d2")
        assert DX.update_camera_type(xmlfile, "Nikon", "T2", "T3", "d") == 0
        assert "T3" in DX.get_cameras_types_suffixes(xmlfile)["NIKON"]
        assert DX.update_camera_type(xmlfile, "Nikon", "T3", "", "d") == 0
        assert DX.get_cameras_types_suffixes(xmlfile) == {"NIKON": {}}
        assert DX.update_camera_type(xmlfile, "Nikon", "T3", "X", "d") == 2
        assert DX.update_camera_type(xmlfile, "Nope", "T", "X", "d") == 1

    def test_update_camera_usedate(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        assert DX.update_camera_usedate(xmlfile, "Nikon", "2025") == 0
        assert DX.get_cameras(xmlfile)["Nikon"]["usedate"] == "2025"
        assert DX.update_camera_usedate(xmlfile, "Nope", "x") == 1

    def test_update_camera_rename_and_delete(self, xmlfile):
        DX.new_camera(xmlfile, "Nikon", "d1")
        DX.update_camera(xmlfile, "Nikon", "NikonZ")
        assert DX.get_cameras(xmlfile) == {"NikonZ": {"usedate": "d1"}}
        DX.update_camera(xmlfile, "NikonZ", "")
        assert DX.get_cameras(xmlfile) == {}


class TestConfigXmlPerCamera:

    def _setup_camera(self, xmlfile):
        DX.new_camera(xmlfile, "Canon", "d1")
        DX.new_camera_type(xmlfile, "Canon", "Photos", "d1")

    def test_new_subdir_camera(self, xmlfile):
        self._setup_camera(xmlfile)
        assert DX.new_subdir_camera(xmlfile, "Canon", "Photos", "Bilder") == 0
        assert DX.new_subdir_camera(xmlfile, "Canon", "Photos", "Neue") == 1
        assert DX.new_subdir_camera(xmlfile, "Canon", "X", "B") == 2
        assert DX.new_subdir_camera(xmlfile, "Nope", "Photos", "B") == 2
        assert DX.get_subdirs_per_camera(xmlfile) == {"CANON": {"PHOTOS": "Neue"}}

    def test_new_process_image_camera(self, xmlfile):
        DX.new_camera(xmlfile, "Canon", "d1")
        DX.new_camera_type_suffix(xmlfile, "Canon", "Photos", "CR2", "d2")
        assert DX.new_process_image_camera(xmlfile, "Canon", "Photos", "CR2", "USE_JPEG") == 0
        assert DX.new_process_image_camera(xmlfile, "Canon", "Photos", "CR2", "RAW") == 1
        assert DX.new_process_image_camera(xmlfile, "Canon", "Photos", "XX", "RAW") == 2
        assert DX.new_process_image_camera(xmlfile, "Nope", "Photos", "CR2", "RAW") == 2
        assert DX.get_process_image_per_camera(xmlfile) == {
            "CANON": {"PHOTOS": {"CR2": "RAW"}}
        }


class TestConfigXmlMisc:

    def test_indent_adds_newlines(self):
        root = ET.Element("root")
        child = ET.SubElement(root, "a")
        child.set("k", "v")
        ET.SubElement(child, "b")
        DX.indent(root)
        text = ET.tostring(root, encoding="unicode")
        assert "\n" in text
        # Round-Trip: Daten bleiben erhalten
        parsed = ET.fromstring(text)
        assert parsed.find("a").attrib == {"k": "v"}
        assert parsed.find("a/b") is not None


# ===========================================================================
# ini_validator
# ===========================================================================
INI_TEST_SPEC = {
    ("dirs", "indir"):   {"var": "indir",   "type": "str",  "checkdir": "yes", "checkfile": "no",  "action": "error"},
    ("dirs", "file"):    {"var": "afile",   "type": "str",  "checkdir": "no",  "checkfile": "yes", "action": "error"},
    ("misc", "count"):   {"var": "count",   "type": "int",  "action": "error"},
    ("misc", "flag"):    {"var": "flag",    "type": "bool", "action": "warn"},
    ("misc", "mapping"): {"var": "mapping", "type": "dict", "action": "warn"},
    ("misc", "emptyok"): {"var": "emptyok", "type": "str",  "action": "warn"},
    ("misc", "gvar"):    {"var": "gvar",    "type": "str",  "target": "Globals", "action": "error"},
}


def _write_ini(tmp_path, lines):
    p = tmp_path / "test.ini"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


class TestIniValidator:

    def test_all_entries_valid(self, tmp_path):
        good = tmp_path / "vorlage.txt"
        good.write_text("x", encoding="utf-8")
        ini = _write_ini(tmp_path, [
            "[dirs]",
            f"indir = {tmp_path}",
            f"file = {good}",
            "[misc]",
            "count = 5",
            "flag = ja",
            'mapping = {"a": 1}',
            "emptyok = text",
            "gvar = hello",
        ])
        target = SimpleNamespace()
        g = SimpleNamespace()
        cfg, errs, warns, problems = IV.load_and_validate_ini(
            ini, spec=INI_TEST_SPEC, target=target,
            target_registry={"Globals": g}, exit_on_error=False,
        )
        assert errs is False
        assert warns is False
        assert problems == []
        assert cfg.indir == str(tmp_path)
        assert cfg.count == 5 and isinstance(cfg.count, int)
        assert cfg.flag is True
        assert cfg.mapping == {"a": 1}
        assert cfg.emptyok == "text"
        # target-Objekt bekommt dieselben Attribute
        assert target.count == 5
        assert target.indir == str(tmp_path)
        # target_registry ("Globals") bekommt gvar
        assert g.gvar == "hello"

    def test_missing_entry_is_error(self, tmp_path):
        ini = _write_ini(tmp_path, ["[misc]", "flag = 1"])
        cfg, errs, warns, problems = IV.load_and_validate_ini(
            ini, spec=INI_TEST_SPEC, exit_on_error=False)
        assert errs is True
        kinds = {(p["section"], p["name"]): p["kind"] for p in problems}
        assert kinds[("misc", "count")] == "missing"

    def test_empty_entry_is_warning(self, tmp_path):
        ini = _write_ini(tmp_path, ["[misc]", "emptyok ="])
        cfg, errs, warns, problems = IV.load_and_validate_ini(
            ini, spec=INI_TEST_SPEC, exit_on_error=False)
        kinds = {(p["section"], p["name"]): p["kind"] for p in problems}
        assert kinds[("misc", "emptyok")] == "empty"

    def test_type_error_not_assigned(self, tmp_path):
        ini = _write_ini(tmp_path, ["[misc]", "count = abc"])
        cfg, errs, warns, problems = IV.load_and_validate_ini(
            ini, spec=INI_TEST_SPEC, exit_on_error=False)
        assert errs is True
        kinds = {(p["section"], p["name"]): p["kind"] for p in problems}
        assert kinds[("misc", "count")] == "type_error"
        assert hasattr(cfg, "count") is False

    @pytest.mark.parametrize("raw,expected", [
        ("1", True), ("true", True), ("yes", True), ("ja", True), ("on", True),
        ("0", False), ("no", False), ("aus", False),
    ])
    def test_bool_conversion(self, tmp_path, raw, expected):
        spec = {("misc", "flag"): {"var": "flag", "type": "bool", "action": "error"}}
        ini = _write_ini(tmp_path, ["[misc]", f"flag = {raw}"])
        cfg, errs, warns, _ = IV.load_and_validate_ini(ini, spec=spec, exit_on_error=False)
        assert errs is False
        assert cfg.flag is expected

    def test_checkdir_missing_flags_but_still_assigns(self, tmp_path):
        # Charakterisierung: bei fehlendem Verzeichnis wird der Wert
        # trotzdem zugewiesen; nur die Fehlermeldung wird erzeugt.
        spec = {("dirs", "indir"): {"var": "indir", "type": "str",
                                    "checkdir": "yes", "action": "error"}}
        ini = _write_ini(tmp_path, ["[dirs]", "indir = X:/gibtsnicht"])
        cfg, errs, warns, problems = IV.load_and_validate_ini(ini, spec=spec, exit_on_error=False)
        assert errs is True
        assert problems[0]["kind"] == "dir_missing"
        assert cfg.indir == "X:/gibtsnicht"

    def test_checkdir_existing_ok(self, tmp_path):
        spec = {("dirs", "indir"): {"var": "indir", "type": "str",
                                    "checkdir": "yes", "action": "error"}}
        ini = _write_ini(tmp_path, ["[dirs]", f"indir = {tmp_path}"])
        cfg, errs, warns, problems = IV.load_and_validate_ini(ini, spec=spec, exit_on_error=False)
        assert errs is False
        assert problems == []

    def test_checkfile_missing(self, tmp_path):
        spec = {("dirs", "file"): {"var": "afile", "type": "str",
                                   "checkfile": "yes", "action": "error"}}
        ini = _write_ini(tmp_path, ["[dirs]", "file = X:/gibtsnicht.txt"])
        cfg, errs, warns, problems = IV.load_and_validate_ini(ini, spec=spec, exit_on_error=False)
        assert problems[0]["kind"] == "file_missing"

    def test_warn_only_does_not_exit(self, tmp_path):
        spec = {("misc", "opt"): {"var": "opt", "type": "str", "action": "warn"}}
        ini = _write_ini(tmp_path, ["[misc]"])  # Key fehlt -> Warnung
        cfg, errs, warns, problems = IV.load_and_validate_ini(ini, spec=spec)  # exit_on_error=True
        assert errs is False
        assert warns is True

    def test_error_exits_with_rc_1(self, tmp_path):
        spec = {("misc", "must"): {"var": "must", "type": "str", "action": "error"}}
        ini = _write_ini(tmp_path, ["[misc]"])
        with pytest.raises(SystemExit):
            IV.load_and_validate_ini(ini, spec=spec)

    def test_missing_ini_file_exit_true(self, tmp_path):
        missing = str(tmp_path / "gibtsnicht.ini")
        with pytest.raises(SystemExit):
            IV.load_and_validate_ini(missing, spec=INI_TEST_SPEC)
        cfg, errs, warns, problems = IV.load_and_validate_ini(
            missing, spec=INI_TEST_SPEC, exit_on_error=False)
        assert errs is True
        assert problems == []

    def test_unsupported_type_exits(self):
        cp = configparser.ConfigParser()
        cp.read_string("[misc]\nx = 1\n")
        with pytest.raises(SystemExit):
            IV.check_ini_config(
                cp, {("misc", "x"): {"var": "x", "type": "float", "action": "error"}})

    def test_convert_value_directly(self):
        problems = []
        assert IV._convert_value("7", "int", "s", "n", "error", problems) == 7
        assert IV._convert_value("hallo", "str", "s", "n", "error", problems) == "hallo"
        assert IV._convert_value("[1, 2]", "dict", "s", "n", "error", problems) == [1, 2]
        assert IV._convert_value("abc", "int", "s", "n", "error", problems) is None
        assert problems[-1]["kind"] == "type_error"


class TestIniSpecsMeta:
    """Prüft die echten Spezifikationen auf strukturelle Gültigkeit."""

    @pytest.mark.parametrize("spec", [INI_SPEC_DATEIMEISTER],
                             ids=["dateimeister"])
    def test_spec_structure(self, spec):
        assert isinstance(spec, dict) and len(spec) > 0
        for key, rules in spec.items():
            assert isinstance(key, tuple) and len(key) == 2, key
            assert "var" in rules, key
            assert rules["action"] in ("error", "warn"), key
            assert rules.get("type", "str") in ("str", "int", "bool", "dict"), key
            assert rules.get("checkdir", "no") in ("yes", "no"), key
            assert rules.get("checkfile", "no") in ("yes", "no"), key

    def test_dateimeister_spec_marks_scan_keys_as_warn(self):
        # scan-Keys sind optional (Standardliste im Generator), also nur Warnung
        assert INI_SPEC_DATEIMEISTER[("scan", "skip_dirs_top")]["action"] == "warn"
        assert INI_SPEC_DATEIMEISTER[("scan", "skip_dirs_any")]["action"] == "warn"

    def test_dateimeister_spec_sends_paths_to_globals(self):
        for key in ("dirs", "mpv_path"), ("dirs", "ffprobe_path"):
            assert INI_SPEC_DATEIMEISTER[key]["target"] == "Globals"
            assert INI_SPEC_DATEIMEISTER[key]["checkfile"] == "yes"


# ===========================================================================
# dateimeister_generator
# ===========================================================================
@requires_dg
class TestGeneratorSkipDirs:

    @pytest.fixture
    def dg(self):
        saved = (DG.SKIP_DIRS_TOP, DG.SKIP_DIRS_ANY)
        yield DG
        DG.SKIP_DIRS_TOP, DG.SKIP_DIRS_ANY = saved

    def test_parse_dir_list_none_returns_default(self, dg):
        assert dg.parse_dir_list(None, ("a", "b")) == {"a", "b"}
        assert dg.parse_dir_list("", ("a",)) == {"a"}
        assert dg.parse_dir_list("   ", ("a",)) == {"a"}

    def test_parse_dir_list_none_literal_gives_empty_set(self, dg):
        assert dg.parse_dir_list("none", ("a",)) == set()
        assert dg.parse_dir_list(" NONE ", ("a",)) == set()

    def test_parse_dir_list_separators_and_quotes(self, dg):
        assert dg.parse_dir_list('A, "b"\nC', ("x",)) == {"a", "b", "c"}

    def test_configure_skip_dirs(self, dg):
        dg.configure_skip_dirs("windows", "appdata", verbose=False)
        assert dg.SKIP_DIRS_TOP == {"windows"}
        assert dg.SKIP_DIRS_ANY == {"appdata"}
        dg.configure_skip_dirs(None, None, verbose=False)
        assert dg.SKIP_DIRS_TOP == set(dg.DEFAULT_SKIP_DIRS_TOP)
        assert dg.SKIP_DIRS_ANY == set(dg.DEFAULT_SKIP_DIRS_ANY)

    def _make_tree(self, tmp_path):
        indir = tmp_path / "indir"
        (indir / "AppData" / "cache").mkdir(parents=True)
        (indir / "Windows").mkdir()
        (indir / "sub" / "Windows").mkdir(parents=True)
        (indir / "keep").mkdir()
        for d in (indir, indir / "AppData" / "cache", indir / "Windows",
                  indir / "sub" / "Windows", indir / "sub", indir / "keep"):
            (d / "f.txt").write_text("x", encoding="utf-8")
        return indir

    @needs_isjunction
    def test_walk_files_respects_skip_dirs(self, dg, tmp_path):
        indir = self._make_tree(tmp_path)
        dg.configure_skip_dirs(None, None, verbose=False)  # Standardwerte
        visited = {r for r, _dirs, _files in dg.walk_files(str(indir))}
        assert str(indir / "AppData") not in visited       # SKIP_DIRS_ANY
        assert str(indir / "Windows") not in visited       # SKIP_DIRS_TOP (nur direkt unter indir)
        assert str(indir / "sub" / "Windows") in visited   # tiefer gelegen: bleibt
        assert str(indir / "keep") in visited
        files = [f for _r, _d, fs in dg.walk_files(str(indir)) for f in fs]
        # 4 Dateien: indir, sub, sub/Windows und keep enthalten je eine
        # (AppData auf jeder Ebene und Windows direkt unter indir sind
        # ausgeschlossen)
        assert len(files) == 4

    @needs_isjunction
    def test_count_files_uses_same_skip_dirs(self, dg, tmp_path):
        indir = self._make_tree(tmp_path)
        assert dg.count_files(str(indir)) == 4

    @needs_isjunction
    def test_walk_files_with_empty_skip_config(self, dg, tmp_path):
        indir = self._make_tree(tmp_path)
        dg.configure_skip_dirs("none", "none", verbose=False)
        visited = {r for r, _dirs, _files in dg.walk_files(str(indir))}
        assert str(indir / "AppData") in visited
        assert str(indir / "Windows") in visited


@requires_dg
class TestGeneratorSort:

    @pytest.fixture
    def dg(self):
        return DG

    def test_compare_name(self, dg):
        a = SimpleNamespace(name="a")
        b = SimpleNamespace(name="b")
        assert dg.compare_name(a, b) == -1
        assert dg.compare_name(b, a) == 1
        assert dg.compare_name(a, a) == 0

    def test_sort_by_name(self, dg, tmp_path):
        f1 = tmp_path / "b.jpg"; f1.write_text("x", encoding="utf-8")
        f2 = tmp_path / "a.jpg"; f2.write_text("x", encoding="utf-8")
        d = {str(f1): "t1", str(f2): "t2"}
        d1, _d2, _d3 = dg._sort_results(1, d, dict(d), dict(d))
        assert list(d1) == [str(f2), str(f1)]
        d1, _d2, _d3 = dg._sort_results(2, d, dict(d), dict(d))
        assert list(d1) == [str(f1), str(f2)]

    def test_sort_by_mtime(self, dg, tmp_path):
        f_old = tmp_path / "alt.jpg"; f_old.write_text("x", encoding="utf-8")
        f_new = tmp_path / "neu.jpg"; f_new.write_text("x", encoding="utf-8")
        os.utime(f_old, (1000000, 1000000))
        os.utime(f_new, (2000000, 2000000))
        d = {str(f_old): "t1", str(f_new): "t2"}
        d1, _d2, _d3 = dg._sort_results(3, d, dict(d), dict(d))
        assert list(d1) == [str(f_old), str(f_new)]
        d1, _d2, _d3 = dg._sort_results(4, d, dict(d), dict(d))
        assert list(d1) == [str(f_new), str(f_old)]

    def test_sort_unknown_method_returns_same_dicts(self, dg, tmp_path):
        d = {"b": "t1", "a": "t2"}
        da, dt = dict(d), dict(d)
        d1, d2, d3 = dg._sort_results(0, d, da, dt)
        assert d1 is d and d2 is da and d3 is dt


@requires_dg
class TestGeneratorProcessFile:

    @pytest.fixture
    def dg(self):
        saved = (DG.SKIP_DIRS_TOP, DG.SKIP_DIRS_ANY)
        DG.dict_result = {}
        DG.dict_result_all = {}
        DG.dict_result_tooold = {}
        DG.dict_relpath = {}
        DG.dict_suffixes_count = {}  # seit 20261130: process_file zaehlt JEDE Datei pro Suffix
        yield DG
        DG.SKIP_DIRS_TOP, DG.SKIP_DIRS_ANY = saved
        for name in ("dict_result", "dict_result_all",
                     "dict_result_tooold", "dict_relpath",
                     "dict_suffixes_count"):
            if hasattr(DG, name):
                delattr(DG, name)

    def test_no_match_returns_empty(self, dg, tmp_path):
        src = tmp_path / "bild.gif"
        src.write_text("x", encoding="utf-8")
        sf, tf, docopy, process = dg.process_file(
            str(tmp_path), "bild.gif", str(src), "JPEG",
            str(tmp_path), str(tmp_path / "out"), ["jpg"], "n", False, "")
        assert (sf, tf, process, docopy) == ("", "", "n", "n")
        assert dg.dict_result == {}

    def test_match_copies_and_fills_dicts(self, dg, tmp_path):
        src = tmp_path / "bild.jpg"
        src.write_text("x", encoding="utf-8")
        sf, tf, docopy, process = dg.process_file(
            str(tmp_path), "bild.jpg", str(src), "JPEG",
            str(tmp_path), str(tmp_path / "out"), ["jpg"], "n", False, "PFX_")
        assert process == "j"
        assert docopy == "j"
        assert sf == str(src)
        # targetfile wird mit '/' statt '\' geschrieben
        assert tf == os.path.join(str(tmp_path / "out"), "PFX_bild.jpg").replace("\\", "/")
        assert dg.dict_result_all == {sf: tf}
        assert dg.dict_result == {sf: tf}
        assert dg.dict_result_tooold == {}

    def test_match_is_case_insensitive(self, dg, tmp_path):
        src = tmp_path / "bild.JPG"
        src.write_text("x", encoding="utf-8")
        sf, tf, docopy, process = dg.process_file(
            str(tmp_path), "bild.JPG", str(src), "JPEG",
            str(tmp_path), str(tmp_path / "out"), ["jpg", "png"], "n", False, "")
        assert process == "j" and docopy == "j"

    def test_newer_copies_when_target_is_older(self, dg, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        src = tmp_path / "neu.jpg"
        src.write_text("x", encoding="utf-8")
        tgt = out / "neu.jpg"
        tgt.write_text("alt", encoding="utf-8")
        os.utime(tgt, (1000000, 1000000))  # Ziel ist alt
        sf, tf, docopy, process = dg.process_file(
            str(tmp_path), "neu.jpg", str(src), "JPEG",
            str(tmp_path), str(out), ["jpg"], "n", True, "")
        assert docopy == "j"
        assert dg.dict_result_tooold == {}

    def test_newer_marks_too_old_when_target_is_newer(self, dg, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        src = tmp_path / "neu.jpg"
        src.write_text("x", encoding="utf-8")
        tgt = out / "neu.jpg"
        tgt.write_text("neu", encoding="utf-8")
        os.utime(src, (1000000, 1000000))
        os.utime(tgt, (2000000, 2000000))  # Ziel ist neuer
        sf, tf, docopy, process = dg.process_file(
            str(tmp_path), "neu.jpg", str(src), "JPEG",
            str(tmp_path), str(out), ["jpg"], "n", True, "")
        assert docopy == "o"
        # AUFFÄLLIGKEIT: process_file trägt "zu alt"-Dateien NUR in
        # dict_result und dict_result_all ein; dict_result_tooold füllt
        # ausschließlich dateimeister() selbst (dort entscheidet der
        # zurückgegebene docopy-Wert). "o" ist das einzige Signal an
        # den Aufrufer.
        assert dg.dict_result_tooold == {}
        assert dg.dict_result == {sf: tf}

    def test_addrelpath_builds_subdir_target(self, dg, tmp_path):
        indir = tmp_path / "in"
        sub = indir / "sub"
        sub.mkdir(parents=True)
        src = sub / "bild.jpg"
        src.write_text("x", encoding="utf-8")
        sf, tf, docopy, process = dg.process_file(
            str(sub), "bild.jpg", str(src), "JPEG",
            str(indir), str(tmp_path / "out"), ["jpg"], "j", False, "")
        assert tf == os.path.join(str(tmp_path / "out"), "sub", "bild.jpg").replace("\\", "/")
        # relpath mit einer Komponente: genau ein Eintrag, der die Datei
        # zaehlt (seit der Korrektur vom 02.11.2026 werden zusaetzlich alle
        # Parent-Verzeichnisse registriert, s. Test unten)
        assert dg.dict_relpath == {"sub": 1}

    def test_addrelpath_registers_all_parents(self, dg, tmp_path):
        indir = tmp_path / "in"
        sub = indir / "a" / "b"
        sub.mkdir(parents=True)
        src = sub / "bild.jpg"
        src.write_text("x", encoding="utf-8")
        sf, tf, docopy, process = dg.process_file(
            str(sub), "bild.jpg", str(src), "JPEG",
            str(indir), str(tmp_path / "out"), ["jpg"], "j", False, "")
        # alle Praefixe werden registriert, nur der volle Pfad zaehlt die
        # Datei -- und zwar mit '/' als Trenner (Windows liefert '\')
        assert dg.dict_relpath == {"a": 0, "a/b": 1}

    def test_addrelpath_too_old_registers_nothing(self, dg, tmp_path):
        indir = tmp_path / "in"
        sub = indir / "a"
        sub.mkdir(parents=True)
        out = tmp_path / "out"
        (out / "a").mkdir(parents=True)
        src = sub / "alt.jpg"
        src.write_text("x", encoding="utf-8")
        tgt = out / "a" / "alt.jpg"
        tgt.write_text("neu", encoding="utf-8")
        os.utime(src, (1000000, 1000000))
        os.utime(tgt, (2000000, 2000000))     # Ziel ist neuer
        sf, tf, docopy, process = dg.process_file(
            str(sub), "alt.jpg", str(src), "JPEG",
            str(indir), str(out), ["jpg"], "j", True, "")
        assert docopy == "o"
        # "zu alt" heisst: nicht kopiert -> hat kein Verzeichnis angelegt
        assert dg.dict_relpath == {}


@requires_dg
class TestGeneratorDateimeister:

    @pytest.fixture
    def dg(self):
        saved = (DG.SKIP_DIRS_TOP, DG.SKIP_DIRS_ANY)
        DG.dict_result = {}
        DG.dict_result_all = {}
        DG.dict_result_tooold = {}
        DG.dict_relpath = {}
        DG.dict_suffixes_count = {}  # seit 20261130: process_file zaehlt JEDE Datei pro Suffix
        yield DG
        DG.SKIP_DIRS_TOP, DG.SKIP_DIRS_ANY = saved
        for name in ("dict_result", "dict_result_all",
                     "dict_result_tooold", "dict_relpath",
                     "dict_suffixes_count"):
            if hasattr(DG, name):
                delattr(DG, name)

    def test_dateimeister_with_select_list(self, dg, tmp_path):
        src = tmp_path / "a.jpg"
        src.write_text("x", encoding="utf-8")
        out = tmp_path / "out"

        class FakeBusy:
            cancelled = False
            def __init__(self):
                self.calls = []
            def update_progress(self, current, total):
                self.calls.append((current, total))

        busy = FakeBusy()
        d1, d2, d3, drel, scount = dg.dateimeister(   # seit 20261130: 5. Rueckgabe = Suffix-Zaehlung
            "JPEG", "jpg", str(tmp_path), str(out), "n", "n", False, "",
            [str(src)], 0, busy, 1,
            top_text=None, any_text=None, debug=None,
        )
        assert list(d1) == [str(src)]
        assert d1[str(src)].endswith("0001_a.jpg")   # '{:04d}_'-Präfix
        assert list(d2) == [str(src)]
        assert drel == {}
        assert list(scount) == ["JPG"]               # Suffix GROSS
        # seit 20261204: Wert = MENGE der Dateipfade, keine Zahl mehr
        assert len(scount["JPG"]) == 1
        assert next(iter(scount["JPG"])) == str(src)
        assert busy.calls == [(1, 1)]

    def test_dateimeister_returns_false_when_cancelled(self, dg, tmp_path):
        src = tmp_path / "a.jpg"
        src.write_text("x", encoding="utf-8")

        class FakeBusy:
            cancelled = True
            def update_progress(self, current, total):
                pass

        result = dg.dateimeister(
            "JPEG", "jpg", str(tmp_path), str(tmp_path), "n", "n", False, "",
            [str(src)], 0, FakeBusy(), 1,
            top_text=None, any_text=None, debug=None,
        )
        assert result is False


# ===========================================================================
# remove_rendertype_from_xml
# ===========================================================================
class TestRemoveRendertype:

    def test_find_xml_from_ini(self, tmp_path):
        ini = tmp_path / "Dateimeister.ini"
        ini.write_text("[misc]\nconfig_files_xml = C:/x/y.xml\n", encoding="utf-8")
        assert RR.find_xml_from_ini(str(ini)) == "C:/x/y.xml"

    def test_find_xml_from_ini_missing_file(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            RR.find_xml_from_ini(str(tmp_path / "nein.ini"))

    def test_find_xml_from_ini_missing_key(self, tmp_path):
        ini = tmp_path / "Dateimeister.ini"
        ini.write_text("[misc]\n", encoding="utf-8")
        with pytest.raises(ValueError):
            RR.find_xml_from_ini(str(ini))

    def _write_xml_with_rendertype(self, path):
        path.write_text(
            '<?xml version="1.0"?>'
            '<config>'
            '<camera name="C" usedate="d">'
            '<type name="T">'
            '<rendertype name="r"/>'
            '<suffix name="JPG"/>'
            '</type>'
            '</camera>'
            '<rendertype type_name="legacy"/>'
            '</config>',
            encoding="utf-8",
        )

    def test_remove_rendertype_removes_nodes_and_creates_backup(self, tmp_path):
        p = tmp_path / "cfg.xml"
        self._write_xml_with_rendertype(p)
        assert RR.remove_rendertype(str(p)) == 0
        root = ET.parse(str(p)).getroot()
        assert root.findall(".//rendertype") == []
        assert root.findall(".//suffix")      # Rest bleibt erhalten
        bak = tmp_path / "cfg.xml.bak"
        assert bak.exists()
        root_bak = ET.parse(str(bak)).getroot()
        assert len(root_bak.findall(".//rendertype")) == 2  # Backup enthält den Originalstand

    def test_remove_rendertype_twice_keeps_backup(self, tmp_path):
        p = tmp_path / "cfg.xml"
        self._write_xml_with_rendertype(p)
        RR.remove_rendertype(str(p))
        bak_content = (tmp_path / "cfg.xml.bak").read_bytes()
        assert RR.remove_rendertype(str(p)) == 0  # zweiter Lauf: nichts zu entfernen
        assert (tmp_path / "cfg.xml.bak").read_bytes() == bak_content  # Backup unangetastet

    def test_remove_rendertype_missing_file(self, tmp_path):
        assert RR.remove_rendertype(str(tmp_path / "gibtsnicht.xml")) == 1


# ===========================================================================
# rawpy_loader
# ===========================================================================
class TestRawpyFormatters:

    def test_format_shutter(self):
        assert RL._format_shutter(0.0005) == "1/2000s"
        assert RL._format_shutter(0.002) == "1/500s"
        assert RL._format_shutter(2.0) == "2.00s"
        assert RL._format_shutter(0) == "0"
        assert RL._format_shutter(-1) == "-1"
        assert RL._format_shutter("abc") == "abc"

    def test_format_aperture(self):
        assert RL._format_aperture(4.0) == "f/4.0"
        assert RL._format_aperture(1.8) == "f/1.8"
        assert RL._format_aperture("x") == "x"

    def test_format_focal(self):
        assert RL._format_focal(59.0) == "59 mm"
        # .0f rundet zur nächsten GERADEN Zahl (Banker's Rounding):
        assert RL._format_focal(12.5) == "12 mm"
        assert RL._format_focal(13.5) == "14 mm"
        assert RL._format_focal(None) == "None"


class TestRawpyWithoutRawpy:

    @pytest.fixture
    def no_rawpy(self, monkeypatch):
        monkeypatch.setattr(RL, "rawpy", None)

    def test_thumbnail(self, no_rawpy):
        assert RL.load_raw_thumbnail("x.nef", 100) == (None, 0, 0)

    def test_embedded(self, no_rawpy):
        assert RL.load_raw_embedded("x.nef") is None

    def test_full_raises(self, no_rawpy):
        with pytest.raises(RuntimeError):
            RL.load_raw_full("x.nef")

    def test_metadata_returns_error_entry(self, no_rawpy):
        assert RL.load_raw_metadata("x.nef") == {"Error": {"Message": "rawpy nicht installiert"}}

    def test_all_exif_empty(self, no_rawpy):
        assert RL.load_raw_all_exif("x.nef") == {}

    def test_sensor_size_none(self, no_rawpy):
        assert RL.sensor_size("x.nef") is None


class _FakeThumbFormat:
    JPEG = "FAKE_JPEG"


class TestRawpyWithFakeRawpy:
    """rawpy wird durch einen Stub ersetzt; echte RAW-Dateien sind nicht nötig."""

    @staticmethod
    def _jpeg_bytes(w=40, h=20):
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (w, h), "red").save(buf, format="JPEG")
        return buf.getvalue()

    @staticmethod
    def _install_fake_rawpy(monkeypatch, raw_obj):
        import contextlib

        @contextlib.contextmanager
        def _imread(path):
            yield raw_obj

        fake = SimpleNamespace(
            ThumbFormat=_FakeThumbFormat,
            LibRawNoThumbnailError=type("LibRawNoThumbnailError", (Exception,), {}),
            imread=_imread,
        )
        monkeypatch.setattr(RL, "rawpy", fake)
        return fake

    @staticmethod
    def _rawfile(tmp_path):
        f = tmp_path / "bild.nef"
        f.write_bytes(b"fake raw data")
        return str(f)

    def test_load_raw_thumbnail_scales_to_height(self, monkeypatch, tmp_path):
        raw = SimpleNamespace(
            extract_thumb=lambda: SimpleNamespace(
                format=_FakeThumbFormat.JPEG, data=self._jpeg_bytes(40, 20)))
        self._install_fake_rawpy(monkeypatch, raw)
        img, w, h = RL.load_raw_thumbnail(self._rawfile(tmp_path), 10)
        assert h == 10
        assert w == 20          # 40x20 auf Hoehe 10 -> Faktor 0.5
        assert img.size == (w, h)

    def test_load_raw_embedded_full_size(self, monkeypatch, tmp_path):
        raw = SimpleNamespace(
            extract_thumb=lambda: SimpleNamespace(
                format=_FakeThumbFormat.JPEG, data=self._jpeg_bytes(40, 20)))
        self._install_fake_rawpy(monkeypatch, raw)
        img = RL.load_raw_embedded(self._rawfile(tmp_path))
        assert img is not None
        assert img.size == (40, 20)

    def test_load_raw_metadata_exposure(self, monkeypatch, tmp_path):
        other = SimpleNamespace(
            iso_speed=100, aperture=4.0, shutter_speed=0.002,
            focal_length=50.0, timestamp="2024-01-01",
        )
        raw = SimpleNamespace(
            extract_thumb=lambda: SimpleNamespace(
                format=_FakeThumbFormat.JPEG, data=self._jpeg_bytes()),
            other=other,
        )
        self._install_fake_rawpy(monkeypatch, raw)
        result = RL.load_raw_metadata(self._rawfile(tmp_path))
        assert result["Exposure"]["ISO"] == "100"
        assert result["Exposure"]["Aperture"] == "f/4.0"
        assert result["Exposure"]["Shutter"] == "1/500s"
        assert result["Exposure"]["Focal Length"] == "50 mm"
        assert result["Exposure"]["Date"] == "2024-01-01"
        # JPEG ohne EXIF -> keine Camera-Kategorie
        assert "Camera" not in result

    def test_sensor_size(self, monkeypatch, tmp_path):
        raw = SimpleNamespace(sizes=SimpleNamespace(width=6000, height=4000))
        self._install_fake_rawpy(monkeypatch, raw)
        assert RL.sensor_size(self._rawfile(tmp_path)) == (6000, 4000)

    def test_load_raw_full(self, monkeypatch, tmp_path):
        numpy = pytest.importorskip("numpy")
        arr = numpy.zeros((4, 6, 3), dtype="uint8")
        raw = SimpleNamespace(postprocess=lambda **kw: arr)
        self._install_fake_rawpy(monkeypatch, raw)
        img = RL.load_raw_full(self._rawfile(tmp_path))
        assert img.size == (6, 4)


# ===========================================================================
# tools (nicht-GUI-Teile)
# ===========================================================================
class TestToolsConstants:

    def test_include_exclude(self):
        assert tools.INCLUDE == 1
        assert tools.EXCLUDE == 2


class TestEventManager:

    def test_generate_calls_all_listeners_in_order(self):
        em = tools.EventManager()
        calls = []
        em.bind("evt", lambda e: calls.append(("a", e)))
        em.bind("evt", lambda e: calls.append(("b", e)))
        em.generate("evt", "payload")
        assert calls == [("a", "payload"), ("b", "payload")]

    def test_unbind_removes_only_given_callback(self):
        em = tools.EventManager()
        calls = []
        cb1 = lambda e: calls.append("a")
        cb2 = lambda e: calls.append("b")
        em.bind("evt", cb1)
        em.bind("evt", cb2)
        em.unbind("evt", cb1)
        em.generate("evt", None)
        assert calls == ["b"]

    def test_unbind_last_callback_removes_event(self):
        em = tools.EventManager()
        cb = lambda e: None
        em.bind("evt", cb)
        em.unbind("evt", cb)
        assert "evt" not in em.listeners

    def test_unbind_unknown_callback_is_noop(self):
        em = tools.EventManager()
        em.bind("evt", lambda e: None)
        em.unbind("evt", lambda e: None)      # nicht registriert
        assert len(em.listeners["evt"]) == 1

    def test_generate_without_listeners_is_noop(self):
        em = tools.EventManager()
        em.generate("unknown", None)          # kein Fehler
        em.generate("unknown", None)

    def test_bind_during_generate_starts_next_round(self):
        em = tools.EventManager()
        calls = []
        cb2 = lambda e: calls.append("b")

        def cb1(e):
            calls.append("a")
            em.bind("evt", cb2)               # generate läuft über eine Kopie

        em.bind("evt", cb1)
        em.generate("evt", None)
        assert calls == ["a"]                 # cb2 lief noch nicht
        em.generate("evt", None)
        assert calls == ["a", "a", "b"]       # jetzt läuft cb2 mit


class TestToolsParseTitle:

    def test_valid_single_quotes(self):
        assert tools.parse_title("'Camera', .3, END") == ("Camera", 0.3, "END")

    def test_valid_double_quotes(self):
        assert tools.parse_title('"Subdir", .25, START') == ("Subdir", 0.25, "START")

    @pytest.mark.parametrize("bad", [
        "Camera .3 END",           # keine Anführungszeichen
        "'X', .3, MIDDLE",         # falsche Position
        "'X', abc, END",           # keine Zahl
        "'X', .3, END, extra",     # Zusatzzeichen am Ende
    ])
    def test_invalid_returns_none(self, bad):
        assert tools.parse_title(bad) is None


class TestToolsCaseWalk:

    def test_replaces_components_with_lookup_result(self):
        # Lookup bekommt den partiellen Pfad (inkl. Laufwerk) und liefert die
        # echte Schreibweise NUR der letzten Komponente zurück -- genau so
        # arbeitet _win_find_real_name. Rückgabe None lässt die Komponente
        # unverändert. Achtung: Lieferte der Lookup einen kompletten Pfad,
        # würde _case_walk das Laufwerk doppelt voranstellen.
        def real_lookup(partial):
            return {"c:\\photos": "Photos"}.get(partial.lower())
        assert tools._case_walk("c:/photos/bilder", real_lookup) == "c:\\Photos\\bilder"

    def test_keeps_components_when_lookup_fails(self):
        assert tools._case_walk("c:\\a\\b", lambda p: None) == "c:\\a\\b"

    def test_unc_root_stays_untouched(self):
        assert tools._case_walk("\\\\nas\\photo\\dir", lambda p: None) == "\\\\nas\\photo\\dir"


# ===========================================================================
# print_utils (reine Hilfsfunktionen + Dry-Run)
# ===========================================================================
class TestPrintUtils:

    def test_file_printer_extension(self):
        assert PU._file_printer_extension("Microsoft Print to PDF") == ".pdf"
        assert PU._file_printer_extension("MICROSOFT XPS DOCUMENT WRITER") == ".xps"
        assert PU._file_printer_extension("Epson ET-2850") is None

    def test_file_printer_extension_none(self):
        # seit Korrektur vom 03.11.2026: None (Druckerdialog abgebrochen /
        # Standarddrucker) wird abgefangen, statt re.search(None) mit
        # TypeError abstuerzen zu lassen - schuetzt beide Aufrufer
        # (choose_printer und _build_file_printer_output)
        assert PU._file_printer_extension(None) is None
        assert PU._file_printer_extension("") is None

    def test_valid_extensions(self):
        assert PU.VALID_EXTENSIONS >= {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}

    def test_resolve_landscape(self):
        from PIL import Image
        wide = Image.new("RGB", (100, 50))
        tall = Image.new("RGB", (50, 100))
        assert PU._resolve_landscape(wide, "auto") is True
        assert PU._resolve_landscape(tall, "auto") is False
        assert PU._resolve_landscape(tall, "landscape") is True
        assert PU._resolve_landscape(wide, "portrait") is False

    def test_print_photos_dry_run_skips_invalid(self, monkeypatch, tmp_path):
        calls = []
        monkeypatch.setattr(
            PU, "_preview_photo",
            lambda path, orientation, preview_dir: calls.append(str(path)))
        good = tmp_path / "a.jpg"
        good.write_text("x", encoding="utf-8")
        missing = tmp_path / "fehlt.jpg"
        wrong = tmp_path / "b.txt"
        wrong.write_text("x", encoding="utf-8")
        n = PU.print_photos(
            [str(missing), str(wrong), str(good)], dry_run=True, delay=0)
        assert n == 1
        assert calls == [str(good)]


# ===========================================================================
# Dateimeister_FSVideo.format_time
# ===========================================================================
@requires_fsv
class TestFormatTime:

    def test_none_and_negative(self):
        assert FSV.format_time(None) == "00:00"
        assert FSV.format_time(-3) == "00:00"

    def test_under_a_minute(self):
        assert FSV.format_time(0) == "00:00"
        assert FSV.format_time(59.4) == "00:59"
        assert FSV.format_time(59.6) == "01:00"   # 59.6 wird zu 60 gerundet

    def test_minutes(self):
        assert FSV.format_time(65) == "01:05"
        assert FSV.format_time(600) == "10:00"

    def test_hours(self):
        assert FSV.format_time(3600) == "1:00:00"
        assert FSV.format_time(3661) == "1:01:01"