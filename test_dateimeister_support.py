# Stand: 2026-11-30 (Paket A: Include/Exclude-All, Undo/Redo-Integration,
# Player-Verwaltung, state_gen_required, Generate-Zweige, Cancel-Abbruch)
r"""
Pytest-Suite für die Hauptanwendung Dateimeister_support (charakterisierende
Tests: sie schreiben das JETZTIGE Verhalten fest, auch wo es merkwürdig ist).

Grundprinzip:
    __init__ von Dateimeister_support baut die komplette Tk-Oberfläche und
    braucht deshalb einen laufenden Tk-Root. Die Tests erzeugen die Instanz
    daher über __new__ (ohne __init__) und setzen nur die Attribute, die
    die jeweilige Methode wirklich braucht. Tk-Widgets werden durch kleine
    Fake-Klassen ersetzt (FakeListbox, FakeVar, FakeLabel, FakeMenu, ...).

    Import von Dateimeister_support zieht die komplette Importkette
    (tkinter, PIL, ffpyplayer, psutil, ...) nach sich. Fehlt ein Paket,
    werden alle Tests automatisch übersprungen (requires_ds). Der Import
    ersetzt nebenbei sys.excepthook und tk.Tk.report_callback_exception -
    das ist für pytest harmlos.

Abgedeckt (alles ohne laufenden Tk-Event-Loop):
    - companion_key (Modul-Funktion)
    - _combined_key, _norm_path, _SORT_*_VALUES, MENUITEM_*-Konstanten
    - _read_environment, _environment_snapshot, _compare_environment
    - _read_config (inkl. Format der regtest-config.xml), _preflight
    - _get_selected_types, _on_lb_gen_click, _update_lb_gen_labels,
      button_select_all, _select_camera, _set_cb_num
    - _have_data, _apply_states, _verify_against_cfg
    - get_dict_of_config_files, update_config_xml (inkl. Aufräumen und
      recent-Menu), new_dir_in_xml
    - get_camera_xml (flat dicts + Automatik-Kamera DIATISCH)
    - _sort_within_types, get_thumbnail_by_position
    - collect_jpeg_companions, _finalize_duplicates
    - write_config (+ Round-Trip über _read_config)
    - write_cmdfile (Copy/Delete/Delrelpath für WINDOWS und UNIX)
    - get_templates (Fehlende Datei, Sections, mehrzeilige Templates)
    - on_closing
    - Workflow-Integrationstest TestWorkflowOtherExec: die Kette Kamera
      OTHER -> Generate -> Exclude -> EXEC -> Copy im EXEC-Fenster laeuft
      mit ECHTEM Scan, ECHTEM cmd.exe und echten Dateien im Zielordner
      (siehe Kommentar am Ende der Datei)

Nicht abgedeckt: alles, was filedialog / echte Widgets / mpv / generate()
mit Oberfläche braucht (open_config, saveas_config, generate_from_config,
_restore_controls, display_images, tooltip_imagefile, ...).
Diatisch ist derzeit bewusst nicht getestet (Wunsch des Autors).

Fixtures:
    REGISTRY_XML und REGTEST_CONFIG_XML sind gekürzte, aber formal
    getreue Kopien der beiden hochgeladenen Beispieldateien
    (dateimeister_configfiles.xml und regtest-config.xml). Sie werden pro
    Test in ein temporäres Verzeichnis geschrieben, damit die Tests die
    Dateien verändern können, ohne die echten zu beschädigen.

Auffälligkeiten im Quellcode (Stand der Tests, siehe Kommentare):
    1. get_camera_xml legt bei JEDEM Aufruf die Kamera DIATISCH in der
       Registry-XML an, falls sie fehlt - auch wenn eine andere Kamera
       explizit angefordert wird. Seit der Korrektur vom 03.11.2026 wird
       sie VOLLSTAENDIG angelegt (Suffixe JPG/JPEG mit process_image
       "JPEG" und subdir "jpeg"); vorher entstanden nur nackte
       suffix-Knoten, was collect_jpeg_companions bei frischer Registry
       auf seinen exit()-Zweig fuehren konnte. Kameras ohne Typ / Typ
       ohne Suffix beenden weiterhin den Prozess per exit().
    2. _environment_snapshot griff case-sensitiv auf dict_cameras zu,
       obwohl get_camera_xml durchgehend GROSSBUCHSTABEN-Schlüssel
       liefert - gemischt geschriebene o_camera-Inhalte erzeugten
       Schein-Unterschiede in _compare_environment. Seit Korrektur
       vom 03.11.2026 wird der Kamera-Name für den Lookup normalisiert
       (.upper()); der Test test_snapshot_camera_lookup_case_insensitive
       pinnt das fest.
    3. collect_jpeg_companions rief bei unbekanntem Suffix messagebox
       .showerror und danach exit() auf und beendete damit den GESAMTEN
       Prozess. Seit Korrektur vom 03.11.2026: keine exit()-Beendung
       mehr - die betroffene Datei wird uebersprungen, alle Fehler
       werden gesammelt und EINMAL gemeldet, Rueckgabe False (True,
       wenn alles zugeordnet wurde); zudem wird der process_image-
       Lookup normalisiert, klein geschriebene Suffix-Schluessel sind
       damit unschaedlich. test_unknown_suffix_skipped_not_exit und
       test_lowercase_process_key_normalized pinnen das fest.
    4. update_config_xml ignorierte seinen Parameter config_file und
       benutzte stattdessen self.config_file (toter Parameter) - seit
       Korrektur vom 03.11.2026 wird der uebergebene Parameter
       verwendet; die Tests pinnen genau das fest.
    5. write_cmdfile öffnete die cmd-Dateien ohne encoding= (Locale-
       Codepage; Windows: cp1252) - ein Dateiname mit Zeichen ausserhalb
       der Codepage liess den Generate mit UnicodeEncodeError
       abstuermen. Seit Korrektur vom 03.11.2026 wird mit dem neuen
       tools.CMD_FILE_ENCODING ("utf-8") geschrieben; Dateimeister_exec
       liest mit demselben Wert (cmd-Dateien sind rein App-intern).
       test_utf8_non_cp1252_filenames pinnt das fest.
    6. write_cmdfile ersetzt den Platzhalter <trenner> nur für
       platform WINDOWS/UNIX; bei jedem anderen Wert bleibt er wörtlich
       in der Datei (praktisch folgenlos: platform wird beim Start auf
       WINDOWS/UNIX erzwungen).

Platzierung und Aufruf (pytest kann aus einem BELIEBIGEN Verzeichnis
gestartet werden):
    python -m pytest /pfad/zu/test_dateimeister_support.py -v
    Die Dateimeister-Module werden in dieser Reihenfolge gesucht:
      1. Umgebungsvariable PROGRAM_HOME
         cmd:        set PROGRAM_HOME=C:\Arbeit\Python\Dateimeister
         PowerShell: $env:PROGRAM_HOME = "C:\Arbeit\Python\Dateimeister"
      2. Umgebungsvariable DATEIMEISTER_PROJECT (alter Name)
      3. das Verzeichnis, in dem diese Testdatei liegt (Datei einfach
         neben die Module legen, dann ist keine Variable nötig)

Sandbox-Garantie (keine Test schreibt außerhalb des pytest-Temp-
verzeichnisses, weder Quellen noch INI-bekannte Verzeichnisse):
    1. Die Tests rufen NIE __init__ / init() von Dateimeister_support
       auf. Damit wird die echte Dateimeister.ini im Testprozess GAR
       NICHT geladen; alle daraus stammenden Pfade (datadir,
       config_files_xml, temp_files_path, cmd_files_subdir, ...)
       bleiben ungesetzt bzw. werden ausschließlich von den Tests
       selbst auf Kopien im pytest-Tempverzeichnis gesetzt. Die in der
       INI bekannten Verzeichnisse kann Testcode daher überhaupt nicht
       erreichen - schreibende Zugriffe auf echte Pfade gibt es nicht.
    2. Jede schreibende Operation (Registry-XML, config-xml,
       cmd-Dateien, Hash-/Sortier-Testdateien) läuft über die
       pytest-Fixtures tmp_path. Globals.config_files_xml wird
       ausschließlich vom Fixture registry_xml auf eine KOPIE in tmp
       gesetzt.
    3. Zur Laufzeitkontrolle prueft die autouse-Session-Fixture
       _project_dir_untouched (in conftest.py) nach dem Testlauf, dass
       sich im Projektverzeichnis (PROGRAM_HOME) keine Datei geändert
       hat. Einzige Ausnahme: __pycache__ / .pytest_cache (Bytecode-
       bzw. pytest-Cache, harmlose erwartete Nebeneffekte von Import
       und Testlauf).
"""

import os
import sys
import time
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest

_PROJECT = (os.environ.get("PROGRAM_HOME")            # bevorzugt: manuell setzen
            or os.environ.get("DATEIMEISTER_PROJECT")  # alter Name
            or os.path.dirname(os.path.abspath(__file__)))  # Datei neben Module
if _PROJECT not in sys.path:
    sys.path.insert(0, _PROJECT)

import tools
from tools import INCLUDE, EXCLUDE

try:
    import Dateimeister_support as DS
except Exception:
    DS = None

requires_ds = pytest.mark.skipif(
    DS is None,
    reason="Dateimeister_support konnte nicht importiert werden "
           "(Importkette inkl. tkinter/PIL/ffpyplayer/psutil)",
)

try:
    import Dateimeister_exec as DM
except Exception:
    DM = None


# ===========================================================================
# Sandbox: das Projektverzeichnis darf durch die Tests nicht verändert werden
# ---------------------------------------------------------------------------
# Die frueher hier definierte Session-Fixture _project_dir_untouched (samt
# _snapshot_tree) ist in die conftest.py hochgezogen - EIN Snapshot pro
# Session statt zwei (test_dateimeister.py hatte eine eigene Kopie). Der
# Sandbox-Schutz ist damit weiterhin aktiv, nur zentral.
# ===========================================================================


# ===========================================================================
# Eingebettete Beispiel-XMLs (gekürzte Kopien der hochgeladenen Dateien)
# ===========================================================================

# getreue Kopie von dateimeister_configfiles.xml (Auszug: Kameras Z7/OTHER/
# LEICA, der indir-Block mit den JPEG-config_files, 2 outdirs)
REGISTRY_XML = """<config_files>
  <camera name="Z7" usedate="20260522-00:22:55">
    <type name="JPEG">
      <suffix name="JPG">
        <process_image process="JPEG" />
      </suffix>
      <subdir subdir="jpeg" />
    </type>
    <type name="RAW">
      <suffix name="RW2">
        <process_image process="JPEG" />
      </suffix>
      <subdir subdir="nef" />
    </type>
  </camera>
  <camera name="OTHER" usedate="20261029-03:36:33">
    <type name="JPEG">
      <suffix name="JPG">
        <process_image process="JPEG" />
      </suffix>
      <suffix name="JPEG">
        <process_image process="JPEG" />
      </suffix>
      <subdir subdir="jpeg" />
    </type>
    <type name="RAW">
      <suffix name="RW2">
        <process_image process="RAW" />
      </suffix>
      <suffix name="NEF">
        <process_image process="USE_JPEG" />
      </suffix>
      <suffix name="RAF">
        <process_image process="RAW" />
      </suffix>
      <subdir subdir="raw" />
    </type>
    <type name="VIDEO">
      <suffix name="MP4">
        <process_image process="VIDEO" />
      </suffix>
      <suffix name="MOV">
        <process_image process="VIDEO" />
      </suffix>
      <suffix name="AVI">
        <process_image process="VIDEO" />
      </suffix>
      <subdir subdir="video" />
    </type>
  </camera>
  <camera name="LEICA" usedate="20260928-20:33:38">
    <type name="RAW">
      <suffix name="RRR">
        <process_image process="USE_JPEG" />
      </suffix>
      <subdir subdir="raw" />
    </type>
  </camera>
  <indir name="c:/fotos/dateimeister" usedate="20261012-22:48:09">
    <type name="JPEG" num_images="49">
      <config_file filename="c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg_test6.xml" usedate="20240125-22:48:56" num_images="49" />
      <config_file filename="c:/arbeit/python/dateimeister_vor_git/daten/config/333.xml" usedate="20240212-17:05:25" num_images="49" />
      <config_file filename="c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg.xml" usedate="20240217-00:18:14" num_images="49" />
      <config_file filename="c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg_test7.xml" usedate="20251001-23:45:58" num_images="49" />
    </type>
  </indir>
  <indir name="c:/fotos" usedate="20261012-22:43:38" />
  <indir name="c:/" usedate="20261012-23:04:35" />
  <outdir name="c:/arbeit/python/temp" usedate="20261101-22:55:37" />
  <outdir name="c:/fotos" usedate="20261029-02:07:57" />
</config_files>
"""

# getreue Kopie von regtest-config.xml (Kopf und environment identisch,
# thumbnail-Liste auf 8 Einträge gekürzt, Reihenfolge wie im Original)
REGTEST_CONFIG_XML = (
    '<?xml version="1.0" encoding="iso-8859-1"?>\n'
    '<thumbnails\n'
    '  time="20261101-01:26:47"\n'
    '  indir="C:/Arbeit/python/Dateimeister-Testdaten/fotos"\n'
    '  outdir="C:/Arbeit/python/temp"\n'
    '  camera="OTHER"\n'
    '  process_types="JPEG,RAW,VIDEO"\n'
    '  sort_method_g="1"\n'
    '  sort_method_m="1"\n'
    '  cb_recursive="1"\n'
    '  cb_prefix="0"\n'
    '  cb_newer="0"\n'
    '  cb_addrelpath="1"\n'
    '  cb_num="0"\n'
    '>\n'
    '    <environment skip_dirs_top="$recycle.bin,$windows.~bt,$windows.~ws,'
    'config.msi,program files,program files (x86),programdata,recovery,'
    'system volume information,windows" skip_dirs_any="appdata">\n'
    '        <type name="JPEG" subdir="jpeg" suffixes="JPEG,JPG" '
    'process="JPEG=JPEG,JPG=JPEG" />\n'
    '        <type name="RAW" subdir="raw" suffixes="NEF,RAF,RW2" '
    'process="NEF=USE_JPEG,RAF=RAW,RW2=RAW" />\n'
    '        <type name="VIDEO" subdir="video" suffixes="AVI,MOV,MP4" '
    'process="AVI=VIDEO,MOV=VIDEO,MP4=VIDEO" />\n'
    '    </environment>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos\\088.jpeg">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos\\088.jpeg</image>\n'
    '        <state>1</state>\n'
    '    </thumbnail>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos/DJI_0003.JPG">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos/DJI_0003.JPG</image>\n'
    '        <state>2</state>\n'
    '    </thumbnail>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos/IMG_5555.jpg">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos/IMG_5555.jpg</image>\n'
    '        <state>2</state>\n'
    '    </thumbnail>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos/V77b Peripherie.JPG">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos/V77b Peripherie.JPG</image>\n'
    '        <state>1</state>\n'
    '    </thumbnail>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos/PIC_GFX50S_DSCF0040.RAF">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos/PIC_GFX50S_DSCF0040.RAF</image>\n'
    '        <state>1</state>\n'
    '    </thumbnail>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos/PIC_Z7_DSC_2420.NEF">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos/PIC_Z7_DSC_2420.NEF</image>\n'
    '        <state>1</state>\n'
    '    </thumbnail>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos/Burda.mp4">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos/Burda.mp4</image>\n'
    '        <state>1</state>\n'
    '    </thumbnail>\n'
    '    <thumbnail filename="C:/Arbeit/python/Dateimeister-Testdaten/fotos/sample.avi">\n'
    '        <image>C:/Arbeit/python/Dateimeister-Testdaten/fotos/sample.avi</image>\n'
    '        <state>2</state>\n'
    '    </thumbnail>\n'
    '</thumbnails>\n'
)


# ===========================================================================
# Fakes
# ===========================================================================

class FakeListbox:
    """Minimal-Ersatz für tk.Listbox: genug für Auswahl- und Label-Logik."""

    def __init__(self, items=()):
        self.items = list(items)
        self.selection = set()
        self.see_calls = []

    def size(self):
        return len(self.items)

    def curselection(self):
        return tuple(sorted(self.selection))

    def get(self, i):
        return self.items[i]

    def delete(self, first, last=None):
        """wie tk.Listbox.delete: entfernt first..last (auch 'end').
        Kein Sonderfall fuer '1.0': clear_text() ruft delete(1.0, 'end')
        MIT last='end' auf, der Normalpfad leert dann korrekt. Ein
        Abfangen von first==1.0 waere fatal, weil int 1 == float 1.0
        und delete(1) ein ganz normales Einzelelement-Loeschen ist."""
        if last is None:
            last = first
        hi = len(self.items) - 1 if last == "end" else int(last)
        for i in range(hi, int(first) - 1, -1):
            if 0 <= i < len(self.items):
                del self.items[i]
                self.selection = {(s if s < i else s - 1)
                                  for s in self.selection if s != i}

    def insert(self, index, item):
        """wie tk.Listbox.insert: index kann 'end' sein."""
        if index == "end":
            self.items.append(item)
        else:
            i = int(index)
            self.items.insert(i, item)
            self.selection = {(s if s < i else s + 1) for s in self.selection}

    def selection_set(self, i):
        self.selection.add(i)

    def selection_clear(self, a, b=None):
        self.selection.clear()

    def see(self, i):
        self.see_calls.append(i)


class FakeVar:
    """Ersatz für tk.IntVar / tk.StringVar."""

    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, v):
        self.value = v


class FakeLabel:
    """Ersatz für tk.Label (cget('text') / config(text=...))."""

    def __init__(self, text=""):
        self.text = text
        self.config_calls = []

    def cget(self, key):
        return self.text

    def config(self, **kw):
        self.config_calls.append(kw)
        if "text" in kw:
            self.text = kw["text"]


class FakeEntry:
    """Ersatz für tk.Entry (o_camera)."""

    def __init__(self, text=""):
        self.text = text

    def get(self):
        return self.text

    def delete(self, a, b=None):
        self.text = ""

    def insert(self, pos, s):
        self.text += s


class FakeButton:
    def __init__(self):
        self.calls = []

    def config(self, **kw):
        self.calls.append(kw)


class FakeMenu:
    def __init__(self):
        self.items = []          # (label, command)
        self.entry_states = {}   # index -> state

    def delete(self, a, b=None):
        self.items = []

    def add_command(self, label="", command=None):
        self.items.append((label, command))

    def entryconfig(self, index, state=None):
        self.entry_states[index] = state


class FakeDirChecker:
    """Ersatz für tools.DirChecker: nur das cache-Dict wird gebraucht."""

    def __init__(self, cache=None):
        self.cache = dict(cache or {})


class FakeThumb:
    """Ersatz für tools.MyThumbnail: Datei, Status, Position."""

    def __init__(self, file, state=INCLUDE, start=0, end=0):
        self.file = file
        self.state = state
        self._start = start
        self._end = end

    def getFile(self):
        return self.file

    def getState(self):
        return self.state

    def setState(self, state, caller=None):
        self.state = state

    def getStart(self):
        return self._start

    def getEnd(self):
        return self._end

    # seit Paket A: Player-Interface fuer stop_all_players / release_players
    def getPlayer(self):
        return getattr(self, "player", None)

    def setPlayer(self, p):
        self.player = p

    # seit Paket B: Auswahlinterface - frame_selected ist das Sichtbar-
    # keits-Flag des Auswahlrahmens (wie MyThumbnail); set_selected ist
    # bewusst quiet (kein Canvas-Aufbau, scroll ignoriert)
    frame_selected = False

    def set_selected(self, selected, scroll = False):
        self.frame_selected = bool(selected)

    def is_selected(self):
        return self.frame_selected

    def scroll_text_to_line(self):
        pass   # selection_apply(scroll_thumbnail=...) ruft sie; Fake: no-op

    # seit 'show selected' / 'print selected' (20261203): _can_show /
    # _can_print fragen diese beiden ab; Default: zeigbar, heil, kein Video
    def getImage(self):
        return getattr(self, "_image", 1)   # MyThumbnail-Konvention: 0 = kein Bild

    def is_broken(self):
        return getattr(self, "broken", False)

    def is_video(self):
        return False

    def getShowfile(self):
        return getattr(self, "_showfile", "none")   # "none" = kein Sondername


# ===========================================================================
# Hilfsfunktionen und Fixtures
# ===========================================================================

def make_support(**attrs):
    """Dateimeister_support-Instanz OHNE Tk: __new__ statt __init__."""
    sup = DS.Dateimeister_support.__new__(DS.Dateimeister_support)
    sup.debug = False
    sup.lb_messages_suffix = {}
    sup.locked_lb_gen = False
    # seit 20261130: Instanzattribut aus __init__ (Suffix-Zaehlung pro
    # Typ beim Generate); ohne Default knallt der Generate-/Undo-Pfad
    # (state_gen_required pop't es mit) mit AttributeError.
    sup.dict_suffixes_count = {}
    # seit Paket B (Multi-Select): Auswahl-Zustand und Auswahl-Buttons
    # (update_selection_buttons / state_gen_required / Generate-Cleanup
    # konfigurieren die Buttons bedingungslos)
    sup.selection = set()
    sup.sel_anchor = None
    sup.sel_imagetype = None
    sup.button_include_sel = FakeButton()
    sup.button_exclude_sel = FakeButton()
    sup.button_show_sel = FakeButton()     # seit 'show selected' (20261203)
    sup.button_print_sel = FakeButton()    # seit 'print selected' (20261203)
    sup.button_cam_create = FakeButton()
    sup.button_cam_undo = FakeButton()
    sup.button_cam_redo = FakeButton()
    # seit 'reset_output_labels' (20261204): state_gen_required ruft
    # reset_output_labels(), das die Kopflabels ueber lb_messages /
    # t_text1 bedient. Defaults, damit Tests, die sie nicht uebergeben,
    # nicht mit AttributeError knallen.
    if not hasattr(sup, "label_messages"):
        sup.label_messages = FakeLabel("Messages")
    if not hasattr(sup, "l_label1"):
        sup.l_label1 = FakeLabel()
    # seit Messages-Listbox (20261204): Generate / state_gen_required
    # rufen clear_text(self.lb_messages) und lb_messages.insert(END, s)
    if not hasattr(sup, "lb_messages"):
        sup.lb_messages = FakeListbox()
    for k, v in attrs.items():
        setattr(sup, k, v)
    # Default wie Produktion auf dem Zielsystem (init() setzt platform aus
    # der ini und erzwingt WINDOWS/UNIX). Tests, die UNIX testen wollen,
    # uebergeben platform="UNIX" explizit (s. TestDupKey).
    if not hasattr(sup, "platform"):
        sup.platform = "WINDOWS"
    return sup


GLOBALS_ATTRS = ("imagetype", "imagetypes_selected", "generated", "gap",
                 "dict_thumbnails", "dict_duplicates", "list_result_diatisch",
                 "thumbnails", "uncomment", "config_files_xml",
                 "skip_dirs_top", "skip_dirs_any",
                 # Workflow-Test setzt auch diese (siehe TestWorkflowOtherExec):
                 "datadir", "cmd_files_subdir", "eventManager")


@pytest.fixture(autouse=True)
def _restore_globals():
    """Viele Tests setzen tools.Globals-Attribute -> danach zurücksetzen."""
    saved = {a: (hasattr(tools.Globals, a), getattr(tools.Globals, a, None))
             for a in GLOBALS_ATTRS}
    yield
    for a, (had, val) in saved.items():
        if had:
            setattr(tools.Globals, a, val)
        elif hasattr(tools.Globals, a):
            delattr(tools.Globals, a)


@pytest.fixture
def mb(silence_messageboxes):
    """..."""
    return [(args[0] if len(args) > 0 else "",
             args[1] if len(args) > 1 else "")
            for _kind, args, _kwargs in silence_messageboxes]

@pytest.fixture
def registry_xml(tmp_path):
    p = tmp_path / "dateimeister_configfiles.xml"
    p.write_text(REGISTRY_XML, encoding="utf-8")
    return p


@pytest.fixture
def regtest_config(tmp_path):
    p = tmp_path / "regtest-config.xml"
    p.write_text(REGTEST_CONFIG_XML, encoding="iso-8859-1")
    return p


def write_tmp(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


# ===========================================================================
# companion_key (Modul-Funktion)
# ===========================================================================
@requires_ds
class TestCompanionKey:

    def test_firstname_uppercased_and_folder_normalized(self):
        folder, first = DS.companion_key("c:/fotos/x/IMG_0001.NEF", "img_0001")
        assert first == "IMG_0001"
        assert folder == os.path.normcase(os.path.normpath("c:/fotos/x"))

    def test_same_folder_same_firstname_same_key(self):
        k1 = DS.companion_key("c:/fotos/a/IMG_0001.NEF", "IMG_0001")
        k2 = DS.companion_key("c:/fotos/a/IMG_0001.jpg", "img_0001")
        assert k1 == k2

    def test_different_folders_different_keys(self):
        k1 = DS.companion_key("c:/fotos/a/IMG_0001.NEF", "IMG_0001")
        k2 = DS.companion_key("c:/fotos/b/IMG_0001.NEF", "IMG_0001")
        assert k1 != k2

    @pytest.mark.skipif(os.name != "nt",
                        reason="Trennzeichen-/Case-Normierung präzise wie unter Windows")
    def test_separator_and_case_insensitive_on_windows(self):
        # unter Windows normiert normcase auf Kleinbuchstaben und '\'
        assert (DS.companion_key("C:/Fotos/A/IMG_0001.NEF", "img_0001")
                == DS.companion_key("c:\\fotos\\a\\img_0001.jpg", "IMG_0001"))


# ===========================================================================
# statische Helfer und Konstanten
# ===========================================================================
@requires_ds
class TestStaticHelpers:

    def test_combined_key(self):
        ck = DS.Dateimeister_support._combined_key
        assert ck([]) == ""
        assert ck(["JPEG"]) == "JPEG"
        assert ck(["RAW", "JPEG"]) == "JPEG-RAW"              # sortiert
        assert ck(["VIDEO", "RAW", "JPEG"]) == "JPEG-RAW-VIDEO"
        # unabhängig von der Reihenfolge der Übergabe:
        assert ck(["RAW", "JPEG"]) == ck(["JPEG", "RAW"])

    def test_norm_path(self):
        np_ = DS.Dateimeister_support._norm_path
        assert np_("C:\\Arbeit\\Temp\\X") == "c:/arbeit/temp/x"
        assert np_("C:/Arbeit/Temp") == "c:/arbeit/temp"
        assert np_(None) == ""
        assert np_("") == ""

    def test_sort_value_tuples(self):
        assert DS.Dateimeister_support._SORT_G_VALUES == ("1", "2")
        assert DS.Dateimeister_support._SORT_M_VALUES == ("1", "2", "3", "4")

    def test_menuitem_constants(self):
        assert DS.MENUITEM_FILE_NEW == 0
        assert DS.MENUITEM_FILE_OPEN_CONFIG == 1
        assert DS.MENUITEM_FILE_OPEN_APPLY_CONFIG == 2
        assert DS.MENUITEM_FILE_SAVE_CONFIG == 3
        assert DS.MENUITEM_FILE_SAVE_CONFIG_AS == 4
        assert DS.MENUITEM_FILE_APPLY_CONFIG == 5
        assert DS.MENUITEM_FILE_CHOOSE_PRINTER == 6
        assert DS.MENUITEM_FILE_PRINT == 7
        assert DS.MENUITEM_FILE_RECENT == 8


# ===========================================================================
# environment: lesen, snapshot, vergleichen
# ===========================================================================
ENV_XML = """<thumbnails>
  <environment skip_dirs_top="a,b" skip_dirs_any="c">
    <type name="JPEG" subdir="jpeg" suffixes="JPG,JPEG" process="JPG=JPEG,JPEG=JPEG" />
    <type name="RAW" subdir="raw" suffixes="NEF" process="NEF=USE_JPEG" />
  </environment>
</thumbnails>"""


@requires_ds
class TestReadEnvironment:

    def test_read_environment(self):
        sup = make_support()
        env = sup._read_environment(ET.fromstring(ENV_XML))
        assert env == {
            "skip_dirs_top": "a,b",
            "skip_dirs_any": "c",
            "types": {
                "JPEG": {"subdir": "jpeg", "suffixes": "JPG,JPEG",
                         "process": "JPG=JPEG,JPEG=JPEG"},
                "RAW": {"subdir": "raw", "suffixes": "NEF",
                        "process": "NEF=USE_JPEG"},
            },
        }

    def test_missing_environment_returns_none(self):
        sup = make_support()
        assert sup._read_environment(ET.fromstring("<thumbnails/>")) is None


@requires_ds
class TestEnvironmentSnapshot:

    def test_snapshot_with_ini_values(self):
        tools.Globals.skip_dirs_top = "zdir, adir"
        tools.Globals.skip_dirs_any = "none"      # 'none' -> leere Menge
        sup = make_support(
            dict_cameras={"OTHER": {"JPEG": "JPG, JPEG", "RAW": "NEF, RAF, RW2"}},
            dict_subdirs={"JPEG": "jpeg", "RAW": "raw"},
            dict_process_image={"JPG": "JPEG", "JPEG": "JPEG", "NEF": "USE_JPEG",
                                "RAF": "RAW", "RW2": "RAW"},
        )
        env = sup._environment_snapshot("OTHER", ["JPEG", "RAW"])
        assert env["skip_dirs_top"] == "adir,zdir"        # sortiert
        assert env["skip_dirs_any"] == ""
        assert env["types"]["JPEG"] == {
            "subdir": "jpeg", "suffixes": "JPEG,JPG",
            "process": "JPEG=JPEG,JPG=JPEG"}
        assert env["types"]["RAW"] == {
            "subdir": "raw", "suffixes": "NEF,RAF,RW2",
            "process": "NEF=USE_JPEG,RAF=RAW,RW2=RAW"}

    def test_snapshot_without_ini_uses_generator_defaults(self, monkeypatch):
        monkeypatch.delattr(tools.Globals, "skip_dirs_top", raising=False)
        monkeypatch.delattr(tools.Globals, "skip_dirs_any", raising=False)
        sup = make_support(
            dict_cameras={"OTHER": {"JPEG": "JPG"}},
            dict_subdirs={"JPEG": "jpeg"},
            dict_process_image={"JPG": "JPEG"},
        )
        env = sup._environment_snapshot("OTHER", ["JPEG"])
        assert env["skip_dirs_top"] == ",".join(sorted(DS.DG.DEFAULT_SKIP_DIRS_TOP))
        assert env["skip_dirs_any"] == ",".join(sorted(DS.DG.DEFAULT_SKIP_DIRS_ANY))

    def test_snapshot_camera_lookup_case_insensitive(self):
        # seit Korrektur vom 03.11.2026: der Kamera-Name wird für den
        # dict_cameras-Lookup normalisiert (GROSS, wie get_camera_xml
        # die Schlüssel liefert). Gemischt geschriebene o_camera-Inhalte
        # erzeugen damit keine Schein-Differenzen mehr in
        # _compare_environment.
        sup = make_support(
            dict_cameras={"OTHER": {"JPEG": "JPG"}},
            dict_subdirs={"JPEG": "jpeg"},
            dict_process_image={"JPG": "JPEG"},
        )
        env = sup._environment_snapshot("Other", ["JPEG"])
        assert env["types"]["JPEG"] == {"subdir": "jpeg", "suffixes": "JPG",
                                        "process": "JPG=JPEG"}


@requires_ds
class TestCompareEnvironment:

    def _make(self, cam_text="OTHER"):
        sup = make_support(
            o_camera=FakeEntry(cam_text),
            dict_cameras={"OTHER": {"JPEG": "JPG, JPEG"}},
            dict_subdirs={"JPEG": "jpeg"},
            dict_process_image={"JPG": "JPEG", "JPEG": "JPEG"},
        )
        tools.Globals.skip_dirs_top = "a,b"
        tools.Globals.skip_dirs_any = "none"
        return sup

    def _cfg(self, env):
        return {"types": ["JPEG"], "env": env}

    def test_identical_environment_no_diff(self):
        sup = self._make()
        cfg = self._cfg({
            "skip_dirs_top": "a,b", "skip_dirs_any": "",
            "types": {"JPEG": {"subdir": "jpeg", "suffixes": "JPEG,JPG",
                               "process": "JPEG=JPEG,JPG=JPEG"}},
        })
        assert sup._compare_environment(cfg) == []

    def test_ini_change_reported(self):
        sup = self._make()
        cfg = self._cfg({
            "skip_dirs_top": "a", "skip_dirs_any": "",
            "types": {"JPEG": {"subdir": "jpeg", "suffixes": "JPEG,JPG",
                               "process": "JPEG=JPEG,JPG=JPEG"}},
        })
        lines = sup._compare_environment(cfg)
        assert lines == ["ini skip_dirs_top changed: config = 'a', now = 'a,b'"]

    def test_camera_config_change_reported(self):
        sup = self._make()
        cfg = self._cfg({
            "skip_dirs_top": "a,b", "skip_dirs_any": "",
            "types": {"JPEG": {"subdir": "photos", "suffixes": "JPEG,JPG",
                               "process": "JPEG=JPEG,JPG=JPEG"}},
        })
        lines = sup._compare_environment(cfg)
        assert lines == ["camera config, type JPEG, subdir changed: "
                         "config = 'photos', now = 'jpeg'"]

    def test_type_missing_in_old_env_skipped(self):
        sup = self._make()
        cfg = {"types": ["RAW"], "env": {
            "skip_dirs_top": "a,b", "skip_dirs_any": "",
            "types": {"JPEG": {"subdir": "jpeg", "suffixes": "JPEG,JPG",
                               "process": "JPEG=JPEG,JPG=JPEG"}},
        }}
        # RAW fehlt im alten env -> o is None -> übersprungen
        assert sup._compare_environment(cfg) == []

    def test_no_env_no_diff(self):
        sup = self._make()
        assert sup._compare_environment({"types": ["JPEG"], "env": None}) == []


# ===========================================================================
# _read_config / _preflight
# ===========================================================================
@requires_ds
class TestReadConfig:

    def test_regtest_config_full_parse(self, regtest_config):
        sup = make_support()
        cfg = sup._read_config(str(regtest_config))
        assert cfg["indir"] == "C:/Arbeit/python/Dateimeister-Testdaten/fotos"
        assert cfg["outdir"] == "C:/Arbeit/python/temp"
        assert cfg["camera"] == "OTHER"
        assert cfg["types"] == ["JPEG", "RAW", "VIDEO"]
        assert cfg["sort_g"] == "1"
        assert cfg["sort_m"] == "1"
        assert cfg["cb_recursive"] == 1
        assert cfg["cb_prefix"] == 0
        assert cfg["cb_newer"] == 0
        assert cfg["cb_addrelpath"] == 1
        assert cfg["cb_num"] == 0
        assert cfg["complete"] is True
        assert cfg["diatisch"] == []
        # environment wie in der Datei
        assert cfg["env"]["skip_dirs_any"] == "appdata"
        assert cfg["env"]["types"]["RAW"] == {
            "subdir": "raw", "suffixes": "NEF,RAF,RW2",
            "process": "NEF=USE_JPEG,RAF=RAW,RW2=RAW"}
        # thumbnails in Dateireihenfolge, (image, state)
        assert len(cfg["thumbs"]) == 8
        assert cfg["thumbs"][0] == (
            "C:/Arbeit/python/Dateimeister-Testdaten/fotos\\088.jpeg", 1)
        assert cfg["thumbs"][3] == (
            "C:/Arbeit/python/Dateimeister-Testdaten/fotos/V77b Peripherie.JPG", 1)
        assert cfg["thumbs"][-1] == (
            "C:/Arbeit/python/Dateimeister-Testdaten/fotos/sample.avi", 2)

    def test_old_format_incomplete(self, tmp_path):
        p = write_tmp(tmp_path, "old.xml", '<thumbnails time="20240101-00:00:00" />')
        cfg = make_support()._read_config(str(p))
        assert cfg["indir"] is None
        assert cfg["types"] == []
        assert cfg["sort_g"] is None and cfg["sort_m"] is None
        assert cfg["cb_recursive"] is None
        assert cfg["thumbs"] == []
        assert cfg["env"] is None
        assert cfg["diatisch"] == []
        assert cfg["complete"] is False

    def test_missing_sort_m_marks_incomplete(self, tmp_path):
        p = write_tmp(tmp_path, "nosortm.xml",
                      '<thumbnails indir="i" outdir="o" camera="OTHER" '
                      'process_types="JPEG" sort_method_g="1" '
                      'cb_recursive="1" cb_prefix="0" cb_newer="0" '
                      'cb_addrelpath="1" />')
        cfg = make_support()._read_config(str(p))
        assert cfg["types"] == ["JPEG"]
        assert cfg["complete"] is False        # sort_m fehlt

    def test_bad_checkbox_value_marks_incomplete(self, tmp_path):
        p = write_tmp(tmp_path, "badcb.xml",
                      '<thumbnails indir="i" outdir="o" camera="OTHER" '
                      'process_types="JPEG" sort_method_g="1" sort_method_m="1" '
                      'cb_recursive="x" cb_prefix="0" cb_newer="0" '
                      'cb_addrelpath="1" />')
        cfg = make_support()._read_config(str(p))
        assert cfg["cb_recursive"] is None
        assert cfg["complete"] is False

    def test_malformed_thumbnails_skipped(self, tmp_path):
        body = (
            '<thumbnails indir="i" outdir="o" camera="OTHER" process_types="JPEG" '
            'sort_method_g="1" sort_method_m="1" cb_recursive="1" cb_prefix="0" '
            'cb_newer="0" cb_addrelpath="1" cb_num="0">'
            '<thumbnail filename="a.jpg"><image>a.jpg</image></thumbnail>'
            '<thumbnail filename="b.jpg"><state>1</state></thumbnail>'
            '<thumbnail filename="c.jpg"><image></image><state>1</state></thumbnail>'
            '<thumbnail filename="d.jpg"><image>d.jpg</image><state>xx</state></thumbnail>'
            '<thumbnail filename="e.jpg"><image>e.jpg</image><state>2</state></thumbnail>'
            '</thumbnails>')
        p = write_tmp(tmp_path, "thumbs.xml", body)
        cfg = make_support()._read_config(str(p))
        assert cfg["thumbs"] == [("e.jpg", 2)]

    def test_diatisch_list_parsed(self, tmp_path):
        body = ('<thumbnails indir="i" outdir="o" camera="OTHER" '
                'process_types="JPEG" sort_method_g="1" sort_method_m="1" '
                'cb_recursive="1" cb_prefix="0" cb_newer="0" cb_addrelpath="1">'
                '<diatisch_list><file>e:/d/1.jpg</file><file>e:/d/2.jpg</file>'
                '</diatisch_list></thumbnails>')
        p = write_tmp(tmp_path, "diat.xml", body)
        cfg = make_support()._read_config(str(p))
        assert cfg["diatisch"] == ["e:/d/1.jpg", "e:/d/2.jpg"]

    def test_broken_xml_returns_none_and_message(self, tmp_path, silence_messageboxes):
        p = write_tmp(tmp_path, "broken.xml", "<thumbnails>")
        cfg = make_support()._read_config(str(p))
        assert cfg is None
        assert len(silence_messageboxes) == 1
        assert silence_messageboxes[0][1][0] == "Apply config"

    def test_missing_file_returns_none_and_message(self, tmp_path, silence_messageboxes):
        cfg = make_support()._read_config(str(tmp_path / "gibt_es_nicht.xml"))
        assert cfg is None
        assert len(silence_messageboxes) == 1
        assert silence_messageboxes[0][1][0] == "Apply config"

@requires_ds
class TestPreflight:

    def _make(self, cameras):
        return make_support(dict_cameras=cameras)

    def test_known_camera_case_insensitive(self, monkeypatch):
        monkeypatch.setattr(tools, "isdir_fast", lambda p: True)
        sup = self._make({"OTHER": {"JPEG": ["JPG"]}})
        cam, problems = sup._preflight({"camera": "other", "types": ["JPEG"],
                                       "indir": "i", "outdir": "o"})
        assert cam == "OTHER"
        assert problems == []

    def test_unknown_camera(self, monkeypatch):
        monkeypatch.setattr(tools, "isdir_fast", lambda p: True)
        sup = self._make({"OTHER": {"JPEG": ["JPG"]}})
        cam, problems = sup._preflight({"camera": "XXX", "types": ["JPEG"],
                                        "indir": "i", "outdir": "o"})
        assert cam is None
        assert problems == ["camera 'XXX' is not defined"]

    def test_missing_type_reported(self, monkeypatch):
        monkeypatch.setattr(tools, "isdir_fast", lambda p: True)
        sup = self._make({"OTHER": {"JPEG": ["JPG"]}})
        cam, problems = sup._preflight({"camera": "OTHER",
                                        "types": ["JPEG", "RAW"],
                                        "indir": "i", "outdir": "o"})
        assert cam == "OTHER"
        assert problems == ["camera 'OTHER' has no type(s): RAW"]

    def test_unreachable_dirs_reported(self, monkeypatch):
        monkeypatch.setattr(tools, "isdir_fast", lambda p: False)
        sup = self._make({"OTHER": {"JPEG": ["JPG"]}})
        cam, problems = sup._preflight({"camera": "OTHER", "types": ["JPEG"],
                                        "indir": "i", "outdir": "o"})
        assert cam == "OTHER"
        assert problems == [
            "input directory 'i' does not exist or is not reachable",
            "output directory 'o' does not exist or is not reachable",
        ]


# ===========================================================================
# Typ-Auswahl in lb_gen (Multi-Selection)
# ===========================================================================
@requires_ds
class TestSelectedTypesAndLabels:

    def _make(self, keys=("JPEG", "RAW", "VIDEO")):
        lb = FakeListbox(list(keys))
        sup = make_support(lb_gen=lb, dict_gen_files_keys=list(keys),
                           imagetypes_click_order=[])
        return sup, lb

    def test_get_selected_types_empty_selection(self):
        sup, lb = self._make()
        assert sup._get_selected_types() == []

    def test_click_order_respected(self):
        sup, lb = self._make()
        lb.selection = {0, 2}
        sup.imagetypes_click_order = [2]
        assert sup._get_selected_types() == ["VIDEO", "JPEG"]

    def test_fallback_to_listbox_order(self):
        sup, lb = self._make()
        lb.selection = {1}                      # nie angeklickt
        assert sup._get_selected_types() == ["RAW"]

    def test_index_beyond_keys_ignored(self):
        sup, lb = self._make(keys=("JPEG", "RAW"))
        lb.selection = {2}                       # Listbox hat nur 2 Keys
        assert sup._get_selected_types() == []

    def test_on_click_tracks_order(self):
        sup, lb = self._make()
        lb.selection = {1}
        sup._on_lb_gen_click()
        assert sup.imagetypes_click_order == [1]
        lb.selection = {0, 1}
        sup._on_lb_gen_click()
        assert sup.imagetypes_click_order == [1, 0]   # 1 bleibt vorn
        lb.selection = {0}
        sup._on_lb_gen_click()
        assert sup.imagetypes_click_order == [0]      # abgewählt -> raus

    def test_update_labels_writes_position_numbers(self):
        sup, lb = self._make()
        sup.imagetypes_click_order = [2, 0]
        sup._update_lb_gen_labels()
        assert lb.items == ["JPEG (2)", "RAW", "VIDEO (1)"]
        assert sup.locked_lb_gen is False          # Guard zurückgesetzt

    def test_update_labels_without_keys_returns(self):
        sup, lb = self._make()
        sup.dict_gen_files_keys = []
        sup._update_lb_gen_labels()
        assert lb.items == ["JPEG", "RAW", "VIDEO"]

    def test_button_select_all(self):
        sup, lb = self._make()
        sup.button_select_all()
        assert sup.imagetypes_click_order == [0, 1, 2]
        assert lb.selection == {0, 1, 2}
        assert lb.items == ["JPEG (1)", "RAW (2)", "VIDEO (3)"]

    def test_button_select_all_empty_listbox(self):
        sup, lb = self._make(keys=())
        sup.button_select_all()
        assert sup.imagetypes_click_order == []
        assert lb.selection == set()


@requires_ds
class TestSelectCamera:

    def _make(self, items):
        lb = FakeListbox(list(items))
        calls = []
        sup = make_support(lb_camera=lb,
                           B_camera_press=lambda: calls.append(1))
        return sup, lb, calls

    def test_select_existing_case_insensitive(self):
        sup, lb, calls = self._make(["Z7", "OTHER", "LEICA"])
        assert sup._select_camera("other") is True
        assert lb.selection == {1}
        assert lb.see_calls == [1]
        assert calls == [1]

    def test_select_unknown_returns_false(self):
        sup, lb, calls = self._make(["Z7", "OTHER"])
        assert sup._select_camera("Nikon") is False
        assert lb.selection == set()
        assert calls == []

    def test_set_cb_num(self):
        sup = make_support(cb_num_var=FakeVar(0))
        sup._set_cb_num({"cb_num": 1})
        assert sup.cb_num_var.get() == 1
        sup._set_cb_num({"cb_num": None})         # None -> nicht anfassen
        assert sup.cb_num_var.get() == 1


# ===========================================================================
# Anzeige-Zustand: _have_data, _apply_states, _verify_against_cfg
# ===========================================================================
@requires_ds
class TestHaveData:

    def _make(self, **kw):
        return make_support(**kw)

    def test_false_without_generated(self):
        tools.Globals.generated = False
        tools.Globals.imagetype = "JPEG"
        sup = self._make(dict_source_target={"JPEG": {"a": "b"}})
        tools.Globals.dict_thumbnails = {"JPEG": {}}
        tools.Globals.thumbnails = {"JPEG": [object()]}
        assert sup._have_data() is False

    def test_false_without_imagetype(self):
        tools.Globals.generated = True
        tools.Globals.imagetype = ""
        sup = self._make(dict_source_target={})
        assert sup._have_data() is False

    def test_false_without_data_for_key(self):
        tools.Globals.generated = True
        tools.Globals.imagetype = "JPEG"
        sup = self._make(dict_source_target={})       # JPEG fehlt
        tools.Globals.dict_thumbnails = {"JPEG": {}}
        tools.Globals.thumbnails = {"JPEG": [object()]}
        assert sup._have_data() is False

    def test_false_without_thumbnails(self):
        tools.Globals.generated = True
        tools.Globals.imagetype = "JPEG"
        sup = self._make(dict_source_target={"JPEG": {"a": "b"}})
        tools.Globals.dict_thumbnails = {"JPEG": {"a": object()}}
        tools.Globals.thumbnails = {"JPEG": []}        # leere Liste
        assert sup._have_data() is False

    def test_true_when_everything_present(self):
        tools.Globals.generated = True
        tools.Globals.imagetype = "JPEG"
        sup = self._make(dict_source_target={"JPEG": {"a": "b"}})
        tools.Globals.dict_thumbnails = {"JPEG": {"a": object()}}
        tools.Globals.thumbnails = {"JPEG": [object()]}
        assert sup._have_data() is True


@requires_ds
class TestApplyStates:

    def test_states_set_and_missing_collected(self):
        th1 = FakeThumb("C:/Fotos/a.JPG", EXCLUDE)
        th2 = FakeThumb("c:/fotos/b.jpg", INCLUDE)
        key = "JPEG"
        tools.Globals.imagetype = key
        tools.Globals.thumbnails = {key: [th1, th2]}
        tools.Globals.dict_thumbnails = {
            key: {"C:\\Fotos\\A.JPG": th1, "c:/fotos/b.jpg": th2}}
        sup = make_support()
        cfg = {"thumbs": [("c:/fotos/a.jpg", INCLUDE),    # Treffer trotz Case/Slash
                          ("c:/fotos/b.jpg", EXCLUDE),
                          ("c:/fotos/missing.jpg", INCLUDE)]}
        missing = sup._apply_states(cfg)
        assert missing == ["c:/fotos/missing.jpg"]
        assert th1.state == INCLUDE        # state == 1 -> INCLUDE
        assert th2.state == EXCLUDE        # alles andere -> EXCLUDE

    def test_dict_entries_without_thumbnail_ignored(self):
        # Eintrag nur in dict_thumbnails, nicht in der thumbnails-Liste
        # -> zählt nicht als Treffer (id()-Filter in _apply_states).
        key = "JPEG"
        th_listed = FakeThumb("c:/fotos/x.jpg", INCLUDE)
        th_ghost = FakeThumb("c:/fotos/ghost.jpg", INCLUDE)
        tools.Globals.imagetype = key
        tools.Globals.thumbnails = {key: [th_listed]}
        tools.Globals.dict_thumbnails = {key: {"c:/fotos/x.jpg": th_listed,
                                               "c:/fotos/ghost.jpg": th_ghost}}
        sup = make_support()
        missing = sup._apply_states({"thumbs": [("c:/fotos/ghost.jpg", EXCLUDE)]})
        assert missing == ["c:/fotos/ghost.jpg"]
        assert th_ghost.state == INCLUDE          # nicht angefasst


@requires_ds
class TestVerifyAgainstCfg:

    def _setup(self, cur_files):
        key = "JPEG"
        tools.Globals.imagetype = key
        tools.Globals.thumbnails = {key: [FakeThumb(f) for f in cur_files]}
        return make_support()

    def test_identical(self):
        sup = self._setup(["c:/fotos/a.jpg", "c:/fotos/b.jpg"])
        cfg = {"thumbs": [("C:/Fotos/A.JPG", 1), ("c:/fotos/b.jpg", 2)]}
        assert sup._verify_against_cfg(cfg) == []

    def test_missing_and_extra(self):
        sup = self._setup(["c:/fotos/a.jpg", "c:/fotos/b.jpg"])
        cfg = {"thumbs": [("c:/fotos/a.jpg", 1), ("c:/fotos/c.jpg", 2)]}
        lines = sup._verify_against_cfg(cfg)
        assert len(lines) == 2
        assert "not in the current display" in lines[0]
        assert lines[0].startswith("1 file(s) of the config")
        assert lines[1].startswith("1 file(s) of the current display")

    def test_same_files_different_order(self):
        sup = self._setup(["c:/fotos/a.jpg", "c:/fotos/b.jpg"])
        cfg = {"thumbs": [("c:/fotos/b.jpg", 1), ("c:/fotos/a.jpg", 2)]}
        assert sup._verify_against_cfg(cfg) == [
            "same files, but the order differs from the config"]


# ===========================================================================
# config_files-Registry: get_dict_of_config_files, update_config_xml,
# new_dir_in_xml
# ===========================================================================
@requires_ds
class TestGetDictOfConfigFiles:

    def test_result_and_descending_order(self, registry_xml):
        tools.Globals.config_files_xml = str(registry_xml)
        sup = make_support()
        result, sorted_d = sup.get_dict_of_config_files(
            "C:/Fotos/Dateimeister", "JPEG")
        # alle 4 config_files des indirs
        assert len(result) == 4
        assert result["c:/arbeit/python/dateimeister_vor_git/daten/config/333.xml"] \
            == {"usedate": "20240212-17:05:25", "num_images": "49"}
        # absteigend nach usedate
        assert list(sorted_d) == [
            "c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg_test7.xml",
            "c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg.xml",
            "c:/arbeit/python/dateimeister_vor_git/daten/config/333.xml",
            "c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg_test6.xml",
        ]

    def test_unknown_indir_or_type_empty(self, registry_xml):
        tools.Globals.config_files_xml = str(registry_xml)
        sup = make_support()
        result, sorted_d = sup.get_dict_of_config_files("e:/gibtsnicht", "JPEG")
        assert result == {} and sorted_d == {}


@requires_ds
class TestUpdateConfigXml:

    def _make(self, registry_xml, config_file):
        tools.Globals.config_files_xml = str(registry_xml)
        tools.Globals.imagetype = "JPEG"
        sup = make_support(
            label_indir=FakeLabel("C:/Fotos/Dateimeister"),
            config_file=config_file,
            max_configfiles=4,
            num_images=99,
        )
        sup.recentmenu = FakeMenu()
        sup.filemenu = FakeMenu()
        return sup

    def test_new_config_file_prunes_oldest(self, registry_xml, monkeypatch):
        # seit Korrektur vom 03.11.2026 wird der PARAMETER von
        # update_config_xml verwendet (vorher wurde er ignoriert und
        # stattdessen self.config_file benutzt). self.config_file steht
        # hier absichtlich auf einem ANDEREN Pfad, um das festzupinnen.
        # Die eingebetteten Registry-Pfade stammen aus der echten
        # dateimeister_configfiles.xml - auf dem Entwicklungsrechner EXISTIEREN
        # einige davon. Damit der Aufräum-Algorithmus deterministisch testbar
        # ist, wird os.path.isfile auf "nicht vorhanden" gefaked (1. Durchlauf
        # löscht dann den ältesten Eintrag, 2. Durchlauf läuft leer).
        monkeypatch.setattr(os.path, "isfile", lambda p: False)
        sup = self._make(registry_xml,
                         "c:/arbeit/python/daten/config/selbst_nicht_benutzt.xml")
        sup.update_config_xml("c:/arbeit/python/daten/config/my_new.xml")
        result, _ = sup.get_dict_of_config_files(
            "c:/fotos/dateimeister", "JPEG")
        # ältester Eintrag (cfg_other_jpeg_test6) wurde entfernt, neuer dazu
        assert len(result) == 4
        assert "c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg_test6.xml" \
            not in result
        new = result["c:/arbeit/python/daten/config/my_new.xml"]
        assert new["usedate"].startswith(time.strftime("%Y%m%d"))
        assert new["num_images"] == "99"
        # recent-Menu: 4 Einträge, alle Dateien existieren nicht -> disabled
        assert len(sup.recentmenu.items) == 4
        assert sup.recentmenu.entry_states == {0: "disabled", 1: "disabled",
                                               2: "disabled", 3: "disabled"}
        assert sup.filemenu.entry_states == {DS.MENUITEM_FILE_RECENT: "normal"}

    def test_existing_config_file_only_updated(self, registry_xml):
        sup = self._make(registry_xml,
                        "c:/arbeit/python/daten/config/selbst_nicht_benutzt.xml")
        sup.update_config_xml(
            "c:/arbeit/python/dateimeister_vor_git/daten/config/333.xml")
        result, _ = sup.get_dict_of_config_files(
            "c:/fotos/dateimeister", "JPEG")
        # nichts gelöscht, usedate + num_images von 333.xml aktualisiert
        assert len(result) == 4
        assert "c:/arbeit/python/dateimeister_vor_git/daten/config/cfg_other_jpeg_test6.xml" \
            in result
        old = result["c:/arbeit/python/dateimeister_vor_git/daten/config/333.xml"]
        assert old["usedate"].startswith(time.strftime("%Y%m%d"))
        assert old["num_images"] == "99"


@requires_ds
class TestNewDirInXml:

    def _make(self, registry_xml, cache=None):
        tools.Globals.config_files_xml = str(registry_xml)
        return make_support(dirchk=FakeDirChecker(cache=cache))

    def test_existing_indir_updates_usedate_only(self, registry_xml):
        sup = self._make(registry_xml)
        before = set(DXget_indirs(registry_xml))
        sup.new_dir_in_xml("indir", 10, "c:/fotos", "20261101-10:00:00")
        indirs = DXget_indirs(registry_xml)
        assert set(indirs) == before
        assert indirs["c:/fotos"]["usedate"] == "20261101-10:00:00"

    def test_new_indir_prunes_oldest_nonexistent(self, registry_xml):
        # c:/ ist laut DirChecker-cache nicht vorhanden -> als erstes weg
        sup = self._make(registry_xml, cache={"c:/": False})
        sup.new_dir_in_xml("indir", 3, "e:/neu", "20261101-10:00:00")
        indirs = DXget_indirs(registry_xml)
        assert set(indirs) == {"c:/fotos/dateimeister", "c:/fotos", "e:/neu"}
        assert indirs["e:/neu"]["usedate"] == "20261101-10:00:00"

    def test_new_indir_prunes_existing_when_necessary(self, registry_xml):
        # cache leer -> alle unbekannten Verzeichnisse gelten als vorhanden;
        # im 2. Durchlauf wird dann das älteste EXISTIERENDE gelöscht
        # (c:/fotos hat den ältesten usedate, nicht c:/).
        sup = self._make(registry_xml)
        sup.new_dir_in_xml("indir", 3, "e:/neu", "20261101-10:00:00")
        indirs = DXget_indirs(registry_xml)
        assert set(indirs) == {"c:/fotos/dateimeister", "c:/", "e:/neu"}

    def test_new_outdir(self, registry_xml):
        sup = self._make(registry_xml, cache={"c:/fotos": False})
        sup.new_dir_in_xml("outdir", 2, "e:/out", "20261101-11:00:00")
        outdirs = DXget_outdirs(registry_xml)
        assert set(outdirs) == {"c:/arbeit/python/temp", "e:/out"}
        assert outdirs["e:/out"]["usedate"] == "20261101-11:00:00"


def DXget_indirs(path):
    import dateimeister_config_xml as DX
    return DX.get_indirs(str(path))


def DXget_outdirs(path):
    import dateimeister_config_xml as DX
    return DX.get_outdirs(str(path))


# ===========================================================================
# get_camera_xml
# ===========================================================================
@requires_ds
class TestGetCameraXml:

    def _make(self, registry_xml):
        tools.Globals.config_files_xml = str(registry_xml)
        sup = make_support(
            diatisch_camera_name="DIATISCH",
            lb_camera=FakeListbox(),
            dict_lb_camera_index={},
            o_camera=FakeEntry(""),
            button_generate=FakeButton(),
        )
        return sup

    def test_explicit_camera_builds_flat_dicts(self, registry_xml):
        sup = self._make(registry_xml)
        dict_t, dict_s, dict_pi = sup.get_camera_xml("OTHER")
        # DIATISCH-Kamera wird als Seiteneffekt in die Registry-XML
        # geschrieben - seit der Korrektur vom 03.11.2026 VOLLSTAENDIG:
        # Suffixe mit process_image "JPEG" und subdir "jpeg" (vorher nur
        # nackte suffix-Knoten, was collect_jpeg_companions bei frischer
        # Registry auf den exit()-Zweig fuehren konnte)
        assert dict_t["DIATISCH"] == {"JPEG": "JPG, JPEG"}
        import dateimeister_config_xml as DX
        assert DX.get_process_image_per_camera(str(registry_xml))["DIATISCH"] \
            == {"JPEG": {"JPG": "JPEG", "JPEG": "JPEG"}}
        assert DX.get_subdirs_per_camera(str(registry_xml))["DIATISCH"] \
            == {"JPEG": "jpeg"}
        # Suffix-Reihenfolge wie in der XML (nicht sortiert!):
        assert dict_t["OTHER"] == {"JPEG": "JPG, JPEG",
                                   "RAW": "RW2, NEF, RAF",
                                   "VIDEO": "MP4, MOV, AVI"}
        assert dict_t["Z7"] == {"JPEG": "JPG", "RAW": "RW2"}
        assert dict_t["LEICA"] == {"RAW": "RRR"}
        # subdirs und process_image sind FLACH und nur für die angegebene
        # Kamera: dict_s = {typ: subdir} OHNE Kamera-Ebene (so greift auch
        # generate() darauf zu: dict_subdirs[type])
        assert dict_s == {"JPEG": "jpeg", "RAW": "raw", "VIDEO": "video"}
        # dict_pi ist nach SUFFIX geflattet: {suffix: process}
        assert dict_pi == {
            "JPG": "JPEG", "JPEG": "JPEG",
            "RW2": "RAW", "NEF": "USE_JPEG", "RAF": "RAW",
            "MP4": "VIDEO", "MOV": "VIDEO", "AVI": "VIDEO",
        }
        # bei explizitem Aufruf werden listbox/entry NICHT angetastet
        assert sup.o_camera.text == ""
        assert sup.lb_camera.selection == set()
        assert sup.button_generate.calls == [{"state": "normal"}]
        # DIATISCH steht jetzt in der Registry-Datei
        import dateimeister_config_xml as DX
        assert "DIATISCH" in DX.get_cameras_usedate(str(registry_xml))

    def test_initial_call_picks_most_recent_camera(self, registry_xml):
        sup = self._make(registry_xml)
        dict_t, dict_s, dict_pi = sup.get_camera_xml(None)
        # OTHER hat den höchsten usedate (20261029-03:36:33)
        assert sup.o_camera.text == "OTHER"
        assert sup.lb_camera.items == ["Z7", "OTHER", "LEICA"]
        assert sup.lb_camera.selection == {1}
        assert sup.dict_lb_camera_index == {"Z7": 0, "OTHER": 1, "LEICA": 2}
        assert dict_pi["JPG"] == "JPEG"          # flat dicts für OTHER
        # zweiter Aufruf: DIATISCH steht jetzt in der Registry-Datei - mit
        # dem usedate von HEUTE, ist also "die jüngste Kamera" und wird
        # beim Initial-Aufruf automatisch ausgewählt!
        sup.get_camera_xml(None)
        assert sup.lb_camera.items == ["Z7", "OTHER", "LEICA", "DIATISCH"]
        assert sup.o_camera.text == "DIATISCH"
        assert sup.lb_camera.selection == {3}


# ===========================================================================
# _sort_within_types
# ===========================================================================
@requires_ds
class TestSortWithinTypes:

    COMBINED = "JPEG-RAW"

    def _make(self, tmp_path, entries):
        """entries: Liste von (dateiname, typ, mtime)."""
        combined = self.COMBINED
        typemap = {}
        src_tgt = {}
        for name, typ, mtime in entries:
            p = tmp_path / name
            p.write_text(name, encoding="utf-8")
            os.utime(str(p), (mtime, mtime))
            typemap[str(p)] = typ
            src_tgt[str(p)] = "t/" + name
        sup = make_support(
            dict_sourcefile_to_type={combined: typemap},
            dict_source_target={combined: dict(src_tgt)},
            dict_source_target_jpeg={combined: dict(src_tgt)},
            dict_source_target_tooold={combined: dict(src_tgt)},
        )
        tools.Globals.imagetypes_selected = ["RAW", "JPEG"]   # RAW zuerst
        return sup, [str(tmp_path / n) for n, _, _ in entries]

    def test_grouped_by_type_then_name_asc(self, tmp_path):
        sup, _ = self._make(tmp_path, [
            ("b.jpg", "JPEG", 100), ("a.jpg", "JPEG", 100),
            ("y.RAW", "RAW", 100), ("x.RAW", "RAW", 100)])
        sup._sort_within_types(self.COMBINED, 1)
        expected = [str(tmp_path / n) for n in ("x.RAW", "y.RAW",
                                                "a.jpg", "b.jpg")]
        assert list(sup.dict_source_target[self.COMBINED]) == expected
        # alle drei dicts gleich sortiert
        assert list(sup.dict_source_target_jpeg[self.COMBINED]) == expected
        assert list(sup.dict_source_target_tooold[self.COMBINED]) == expected

    def test_grouped_by_type_name_desc(self, tmp_path):
        sup, _ = self._make(tmp_path, [
            ("a.jpg", "JPEG", 100), ("b.jpg", "JPEG", 100),
            ("x.RAW", "RAW", 100), ("y.RAW", "RAW", 100)])
        sup._sort_within_types(self.COMBINED, 2)
        expected = [str(tmp_path / n) for n in ("y.RAW", "x.RAW",
                                                "b.jpg", "a.jpg")]
        assert list(sup.dict_source_target[self.COMBINED]) == expected

    def test_mtime_asc_and_desc(self, tmp_path):
        sup, _ = self._make(tmp_path, [
            ("a.jpg", "JPEG", 200), ("b.jpg", "JPEG", 10),
            ("x.RAW", "RAW", 100), ("y.RAW", "RAW", 50)])
        sup._sort_within_types(self.COMBINED, 3)      # mtime aufsteigend
        expected = [str(tmp_path / n) for n in ("y.RAW", "x.RAW",
                                                "b.jpg", "a.jpg")]
        assert list(sup.dict_source_target[self.COMBINED]) == expected
        sup2, _ = self._make(tmp_path, [
            ("a.jpg", "JPEG", 200), ("b.jpg", "JPEG", 10),
            ("x.RAW", "RAW", 100), ("y.RAW", "RAW", 50)])
        sup2._sort_within_types(self.COMBINED, 4)     # mtime absteigend
        expected_desc = [str(tmp_path / n) for n in ("x.RAW", "y.RAW",
                                                    "a.jpg", "b.jpg")]
        assert list(sup2.dict_source_target[self.COMBINED]) == expected_desc

    def test_unknown_type_sorts_last(self, tmp_path):
        sup, _ = self._make(tmp_path, [("a.jpg", "JPEG", 100),
                                       ("z.TIF", "EXOTIC", 100)])
        sup._sort_within_types(self.COMBINED, 1)
        expected = [str(tmp_path / n) for n in ("a.jpg", "z.TIF")]
        assert list(sup.dict_source_target[self.COMBINED]) == expected

    def test_empty_typemap_falls_back_to_resort(self, tmp_path):
        combined = self.COMBINED
        src_tgt = {"c:/in/x.jpg": "c:/out/x.jpg"}
        sup = make_support(
            dict_sourcefile_to_type={},                # kein Mapping
            dict_source_target={combined: dict(src_tgt)},
            dict_source_target_jpeg={combined: dict(src_tgt)},
            dict_source_target_tooold={combined: dict(src_tgt)},
        )
        calls = []
        sup.resort = lambda *a: calls.append(a)        # GUI-Methode ersetzt
        sup._sort_within_types(combined, 2)
        assert calls == [(combined, 2)]
        assert list(sup.dict_source_target[combined]) == ["c:/in/x.jpg"]


# ===========================================================================
# get_thumbnail_by_position
# ===========================================================================
@requires_ds
class TestGetThumbnailByPosition:

    def _setup(self, thumbs):
        key = "JPEG"
        tools.Globals.imagetype = key
        tools.Globals.gap = 10
        tools.Globals.thumbnails = {key: thumbs}
        return make_support()

    def test_hit_and_miss(self):
        th1 = FakeThumb("a.jpg", start=110, end=210)
        th2 = FakeThumb("b.jpg", start=230, end=330)
        sup = self._setup([th1, th2])
        assert sup.get_thumbnail_by_position(100, 0) == (th1, 0)   # 110-11
        assert sup.get_thumbnail_by_position(210, 0) == (th1, 0)   # rechte Kante
        assert sup.get_thumbnail_by_position(220, 0) == (th2, 1)   # 230-11
        assert sup.get_thumbnail_by_position(215, 0) == (None, None)
        assert sup.get_thumbnail_by_position(500, 0) == (None, None)

    def test_empty_imagetype(self):
        tools.Globals.imagetype = ""
        sup = make_support()
        assert sup.get_thumbnail_by_position(10, 10) == (None, None)


# ===========================================================================
# collect_jpeg_companions / _finalize_duplicates
# ===========================================================================
@requires_ds
class TestCollectJpegCompanions:

    def test_jpegs_grouped_by_folder_and_firstname(self):
        sup = make_support(
            dict_source_target_jpeg={
                "JPEG": ["c:/fotos/a/img.jpg", "c:/fotos/a/img.jpeg",
                         "c:/fotos/b/img.jpg", "no_path.jpg"],
                "RAW": ["c:/fotos/a/img.nef"],
            },
            dict_process_image={"JPG": "JPEG", "JPEG": "JPEG",
                                "NEF": "USE_JPEG"},
            dict_firstname_fullname={},
        )
        sup.collect_jpeg_companions()
        k1 = DS.companion_key("c:/fotos/a/img.jpg", "img")
        k2 = DS.companion_key("c:/fotos/b/img.jpg", "img")
        # gleicher Ordner + gleicher Vorname -> eine Liste, beide Dateien
        assert sup.dict_firstname_fullname[k1] == [
            "c:/fotos/a/img.jpg", "c:/fotos/a/img.jpeg"]
        assert sup.dict_firstname_fullname[k2] == ["c:/fotos/b/img.jpg"]
        # USE_JPEG (RAW-Typ) und Pfad ohne Verzeichnistrenner: nicht drin
        assert len(sup.dict_firstname_fullname) == 2
        # unbekannter Suffix: seit Korrektur vom 03.11.2026 kein exit()
        # mehr, die Datei wird uebersprungen
        # (s. test_unknown_suffix_skipped_not_exit)

    def test_unknown_suffix_skipped_not_exit(self, silence_messageboxes):
        sup = make_support(
            dict_source_target_jpeg={
                "JPEG": ["c:/fotos/a/img.jpg", "c:/fotos/a/img.jxl"],
            },
            dict_process_image={"JPG": "JPEG"},
            dict_firstname_fullname={},
        )
        assert sup.collect_jpeg_companions() is False
        k = DS.companion_key("c:/fotos/a/img.jpg", "img")
        assert sup.dict_firstname_fullname[k] == ["c:/fotos/a/img.jpg"]
        assert len(sup.dict_firstname_fullname) == 1
        assert len(silence_messageboxes) == 1
        assert silence_messageboxes[0][1][0] == "GENERATE"
        assert "img.jxl" in silence_messageboxes[0][1][1]

    def test_lowercase_process_key_normalized(self, silence_messageboxes):
        sup = make_support(
            dict_source_target_jpeg={
                "JPEG": ["c:/fotos/a/img.jpg"],
            },
            dict_process_image={"jpg": "JPEG"},
            dict_firstname_fullname={},
        )
        assert sup.collect_jpeg_companions() is True
        k = DS.companion_key("c:/fotos/a/img.jpg", "img")
        assert sup.dict_firstname_fullname[k] == ["c:/fotos/a/img.jpg"]
        assert silence_messageboxes == []


@requires_ds
class TestDupKey:
    # _dup_key ist die EINZIGE Stelle, an der die Schluessel-Konvention
    # von Globals.dict_duplicates lebt (s. KONVENTION-Kommentar in
    # TestFinalizeDuplicates). Plattform-abhaengig: WINDOWS -> GROSS,
    # UNIX -> Original-Schreibweise.

    def test_windows_upper(self):
        sup = make_support(platform="WINDOWS")
        assert sup._dup_key("t/Urlaub.jpg") == "T/URLAUB.JPG"

    def test_unix_original(self):
        sup = make_support(platform="UNIX")
        assert sup._dup_key("a/File1.jpg") == "a/File1.jpg"
        # case-sensitiv: andere Schreibweise = anderer Schluessel
        assert sup._dup_key("a/File1.jpg") != sup._dup_key("a/file1.jpg")


@requires_ds
class TestFinalizeDuplicates:

    # KONVENTION: die Schluessel von Globals.dict_duplicates entstehen
    # ueber EINE Stelle, Dateimeister_support._dup_key: WINDOWS -> GROSS
    # (case-insensitives Dateisystem: IMG_0001.JPG und img_0001.jpg sind
    # dasselbe Ziel), UNIX -> Original-Schreibweise (case-sensitiv:
    # a/File1 und a/file1 sind verschiedene Ziele). Der Scan, die
    # Umbenennungs-Schluessel in _finalize_duplicates und der DUP-RENAME-
    # Canvas-Check rufen alle _dup_key auf. macOS (APFS, case-insensitiv)
    # gehoert kuenftig in den WINDOWS-Zweig. Die Fixtures hier verwenden
    # absichtlich Kleinbuchstaben, um zu zeigen, dass _finalize_duplicates
    # bestehende Schluessel unveraendert laesst.

    COMBINED = "JPEG"

    def _make(self, tmp_path, names_contents):
        combined = self.COMBINED
        paths = {}
        for name, content in names_contents:
            p = tmp_path / name
            p.write_text(content, encoding="utf-8")
            paths[name] = str(p)
        return paths

    def test_single_removed_identical_stays(self, tmp_path):
        paths = self._make(tmp_path, [("d1.txt", "same"), ("d2.txt", "same"),
                                      ("s1.txt", "single")])
        tools.Globals.dict_duplicates = {self.COMBINED: {
            "t/target.txt": [paths["d1.txt"], paths["d2.txt"]],
            "t/single.txt": [paths["s1.txt"]]}}
        sup = make_support(
            dict_duplicates_sourcefiles={self.COMBINED: {}},
            dict_source_target={self.COMBINED: {
                paths["d1.txt"]: "t/target.txt",
                paths["d2.txt"]: "t/target.txt",
                paths["s1.txt"]: "t/single.txt"}},
        )
        sup._finalize_duplicates(self.COMBINED)
        # Single raus, echtes Duplikat bleibt
        assert tools.Globals.dict_duplicates[self.COMBINED] == {
            "t/target.txt": [paths["d1.txt"], paths["d2.txt"]]}
        assert sup.dict_duplicates_sourcefiles[self.COMBINED] == {
            paths["d1.txt"]: "t/target.txt",
            paths["d2.txt"]: "t/target.txt"}
        assert sup.dict_source_target[self.COMBINED][paths["d1.txt"]] == "t/target.txt"

    def test_different_content_gets_numbered_targets(self, tmp_path):
        paths = self._make(tmp_path, [("d1.txt", "same"), ("d2.txt", "same"),
                                      ("o1.txt", "different")])
        tools.Globals.dict_duplicates = {self.COMBINED: {
            "t/target.txt": [paths["d1.txt"], paths["d2.txt"],
                             paths["o1.txt"]]}}
        sup = make_support(
            dict_duplicates_sourcefiles={self.COMBINED: {}},
            dict_source_target={self.COMBINED: {
                paths["d1.txt"]: "t/target.txt",
                paths["d2.txt"]: "t/target.txt",
                paths["o1.txt"]: "t/target.txt"}},
        )
        sup._finalize_duplicates(self.COMBINED)
        dd = tools.Globals.dict_duplicates[self.COMBINED]
        # alter Schlüssel weg, neuer Schlüssel ist GROSSBUCHSTABEN
        assert "t/target.txt" not in dd
        assert len(dd) == 1
        new_key = list(dd)[0]
        assert new_key in ("T/TARGET_001.TXT", "T/TARGET_002.TXT")
        # die 2er-Gruppe (identischer Inhalt) steht im dict_duplicates
        assert sorted(dd[new_key]) == sorted([paths["d1.txt"], paths["d2.txt"]])
        # Ziele: _001 und _002, identische Gruppe teilt sich eines davon
        st = sup.dict_source_target[self.COMBINED]
        assert {st[paths["d1.txt"]], st[paths["o1.txt"]]} == {
            "t/target_001.txt", "t/target_002.txt"}
        assert st[paths["d1.txt"]] == st[paths["d2.txt"]]
        # sourcefiles-Map: seit Korrektur vom 03.11.2026 stehen ALLE
        # umbenannten Dateien darin - auch Einzeldateien: sie waren Teil
        # einer Zielnamen-Kollision, die fuer den User sonst unsichtbar
        # bliebe (Gallery zeigt QUELLnamen, Badge duplicate='j',
        # Verbraucher Zeile ~2514). Nur MEHRDATEIEN-Gruppen landen
        # zusaetzlich in Globals.dict_duplicates.
        dsf = sup.dict_duplicates_sourcefiles[self.COMBINED]
        assert dsf[paths["d1.txt"]] == st[paths["d1.txt"]]
        assert dsf[paths["d2.txt"]] == st[paths["d2.txt"]]
        assert dsf[paths["o1.txt"]] == st[paths["o1.txt"]]
        assert len(dsf) == 3

    def test_two_hash_groups_both_registered(self, tmp_path):
        # f4-Fall aus der Diskussion: zwei Paare mit jeweils identischem
        # Inhalt - beide Gruppen sind echte Duplikate und landen in
        # dict_duplicates UND in der Badge-Map
        paths = self._make(tmp_path, [("p1.txt", "a"), ("p2.txt", "a"),
                                      ("q1.txt", "b"), ("q2.txt", "b")])
        tools.Globals.dict_duplicates = {self.COMBINED: {
            "t/target.txt": [paths["p1.txt"], paths["p2.txt"],
                             paths["q1.txt"], paths["q2.txt"]]}}
        sup = make_support(
            dict_duplicates_sourcefiles={self.COMBINED: {}},
            dict_source_target={self.COMBINED: {
                paths["p1.txt"]: "t/target.txt",
                paths["p2.txt"]: "t/target.txt",
                paths["q1.txt"]: "t/target.txt",
                paths["q2.txt"]: "t/target.txt"}},
        )
        sup._finalize_duplicates(self.COMBINED)
        dd = tools.Globals.dict_duplicates[self.COMBINED]
        assert len(dd) == 2                      # beide 2er-Gruppen bleiben
        st = sup.dict_source_target[self.COMBINED]
        dsf = sup.dict_duplicates_sourcefiles[self.COMBINED]
        assert len(dsf) == 4                     # alle 4 in der Badge-Map
        assert {st[paths["p1.txt"]], st[paths["q1.txt"]]} == {
            "t/target_001.txt", "t/target_002.txt"}
        assert st[paths["p1.txt"]] == st[paths["p2.txt"]]
        assert st[paths["q1.txt"]] == st[paths["q2.txt"]]

    def test_dup_key_platform_dependent(self, tmp_path):
        # WINDOWS (case-insensitiv): Umbenennungs-Schluessel GROSS,
        # UNIX (case-sensitiv): Original-Schreibweise. s. _dup_key.
        paths = self._make(tmp_path, [("d1.txt", "same"), ("d2.txt", "same"),
                                     ("o1.txt", "different")])
        for platform, expected_key in (("WINDOWS", "T/TARGET_001.TXT"),
                                       ("UNIX", "t/target_001.txt")):
            tools.Globals.dict_duplicates = {self.COMBINED: {
                "t/target.txt": [paths["d1.txt"], paths["d2.txt"],
                                 paths["o1.txt"]]}}
            sup = make_support(
                platform=platform,
                dict_duplicates_sourcefiles={self.COMBINED: {}},
                dict_source_target={self.COMBINED: {
                    paths["d1.txt"]: "t/target.txt",
                    paths["d2.txt"]: "t/target.txt",
                    paths["o1.txt"]: "t/target.txt"}},
            )
            sup._finalize_duplicates(self.COMBINED)
            dd = tools.Globals.dict_duplicates[self.COMBINED]
            # nur die Mehrfachgruppe bleibt unter dem _dup_key-Schluessel
            assert list(dd) == [expected_key]
            assert dd[expected_key] == [paths["d1.txt"], paths["d2.txt"]]
            # Zielnamen selbst bleiben in Original-Schreibweise
            st = sup.dict_source_target[self.COMBINED]
            assert {st[paths["d1.txt"]], st[paths["o1.txt"]]} == {
                "t/target_001.txt", "t/target_002.txt"}


# ===========================================================================
# write_config (+ Round-Trip über _read_config)
# ===========================================================================
@requires_ds
class TestWriteConfigRoundtrip:

    def _make(self, thumbs, diatisch=None):
        tools.Globals.imagetypes_selected = ["JPEG", "RAW", "VIDEO"]
        tools.Globals.imagetype = "JPEG-RAW-VIDEO"
        tools.Globals.skip_dirs_top = "none"      # -> leer im environment
        tools.Globals.skip_dirs_any = "none"
        tools.Globals.list_result_diatisch = list(diatisch or [])
        tools.Globals.thumbnails = {"JPEG-RAW-VIDEO": thumbs}
        sup = make_support(
            label_indir=FakeLabel("C:/Arbeit/python/Dateimeister-Testdaten/fotos"),
            label_outdir=FakeLabel("C:/Arbeit/Temp"),
            o_camera=FakeEntry("OTHER"),
            rbg=FakeVar("1"), rbvalue=FakeVar("1"),
            cb_recursive_var=FakeVar(1), cb_prefix_var=FakeVar(0),
            cb_newer_var=FakeVar(0), cb_addrelpath_var=FakeVar(1),
            cb_num_var=FakeVar(0),
            dict_cameras={"OTHER": {"JPEG": "JPG, JPEG",
                                    "RAW": "NEF, RAF, RW2",
                                    "VIDEO": "AVI, MOV, MP4"}},
            dict_subdirs={"JPEG": "jpeg", "RAW": "raw", "VIDEO": "video"},
            dict_process_image={"JPG": "JPEG", "JPEG": "JPEG",
                                "NEF": "USE_JPEG", "RAF": "RAW", "RW2": "RAW",
                                "AVI": "VIDEO", "MOV": "VIDEO", "MP4": "VIDEO"},
        )
        return sup

    def test_roundtrip(self, tmp_path):
        f1 = "C:/Fotos/IMG_5555.jpg"
        f2 = "C:/Fotos/Bearbeitet/B&a \"x\".JPG"     # Sonderzeichen im Namen
        sup = self._make([FakeThumb(f1, EXCLUDE), FakeThumb(f2, INCLUDE)])
        path = tmp_path / "test-config.xml"
        sup.write_config(str(path))
        # deklarierte Codierung wie im Original
        assert b'encoding="iso-8859-1"' in path.read_bytes()
        cfg = sup._read_config(str(path))
        assert cfg["indir"] == "C:/Arbeit/python/Dateimeister-Testdaten/fotos"
        assert cfg["outdir"] == "C:/Arbeit/Temp"
        assert cfg["camera"] == "OTHER"
        assert cfg["types"] == ["JPEG", "RAW", "VIDEO"]
        assert cfg["sort_g"] == "1" and cfg["sort_m"] == "1"
        assert cfg["cb_recursive"] == 1 and cfg["cb_prefix"] == 0
        assert cfg["cb_newer"] == 0 and cfg["cb_addrelpath"] == 1
        assert cfg["cb_num"] == 0
        assert cfg["complete"] is True
        assert cfg["thumbs"] == [(f1, EXCLUDE), (f2, INCLUDE)]
        assert cfg["env"]["skip_dirs_top"] == ""
        assert cfg["env"]["types"]["RAW"] == {
            "subdir": "raw", "suffixes": "NEF,RAF,RW2",
            "process": "NEF=USE_JPEG,RAF=RAW,RW2=RAW"}
        assert cfg["diatisch"] == []

    def test_diatisch_list_written_and_read_back(self, tmp_path):
        sup = self._make([FakeThumb("C:/Fotos/a.jpg", INCLUDE)],
                         diatisch=["e:/dias/a.jpg", "e:/dias/b.jpg"])
        path = tmp_path / "diat-config.xml"
        sup.write_config(str(path))
        cfg = sup._read_config(str(path))
        assert cfg["diatisch"] == ["e:/dias/a.jpg", "e:/dias/b.jpg"]

    def test_umlaut_filename_roundtrip(self, tmp_path):
        f1 = "C:/Fotos/Müller/ä_ö.JPG"
        sup = self._make([FakeThumb(f1, INCLUDE)])
        path = tmp_path / "umlaut-config.xml"
        sup.write_config(str(path))
        cfg = sup._read_config(str(path))
        assert cfg["thumbs"] == [(f1, INCLUDE)]


# ===========================================================================
# get_templates
# ===========================================================================
@requires_ds
class TestGetTemplates:
    # get_templates liest die Template-Datei in self.dict_templates.
    # Seit der Korrektur vom 05.11.2026 gilt: fehlt die Datei, nur Meldung
    # auf stdout + leerer dict und die Funktion kehrt ZURUECK (with/return
    # wie in show_script). Vorher lief file.read() nach der except-
    # Behandlung weiter -> NameError ('file' ist dann ungebunden).
    # Die Aufrufer (generate) laufen dann weiter; write_cmdfile meldet
    # spaeter einen fehlenden COPY-Schluessel, wenn keiner gesetzt ist.

    def test_missing_file_no_exception(self, tmp_path, capsys):
        sup = make_support(templatefile=str(tmp_path / "gibt_es_nicht.txt"))
        sup.get_templates()
        assert sup.dict_templates == {}
        assert "gibt_es_nicht.txt" in capsys.readouterr().out

    def test_sections_and_multiline(self, tmp_path):
        p = tmp_path / "templates.txt"
        p.write_text('[COPY]copy "<source>" "<target>"[/COPY]\n'
                     '[MULTI]zeile1\nzeile2[/MULTI]\n',
                     encoding="utf-8")
        sup = make_support(templatefile=str(p))
        sup.get_templates()
        assert sup.dict_templates["COPY"] == 'copy "<source>" "<target>"'
        # Zeilenumbrueche innerhalb eines Templates bleiben als <<<NL>>>
        # erhalten; write_cmdfile setzt sie spaeter zurueck
        assert sup.dict_templates["MULTI"] == "zeile1<<<NL>>>zeile2"


# ===========================================================================
# write_cmdfile
# ===========================================================================
@requires_ds
class TestWriteCmdfile:

    KEY = "JPEG-RAW"
    TEMPLATES = {
        "COPY":       "copy <source> <target><<<NL>>>rem copied",
        "DELETE":     "del <target>",
        "DELRELPATH": "del %OUTDIR%<trenner><relpath>",
        "EMPTY":      "rem finished<<<NL>>>exit",
    }

    def _make(self, tmp_path, platform):
        copy_f = tmp_path / "copy.cmd"
        del_f = tmp_path / "delete.cmd"
        relp_f = tmp_path / "delrelpath.cmd"
        key = self.KEY
        tools.Globals.uncomment = "::"
        tools.Globals.imagetypes_selected = ["JPEG", "RAW"]
        tools.Globals.dict_thumbnails = {
            key: {"c:/in/a.jpg": FakeThumb("c:/in/a.jpg", EXCLUDE),
                  "c:/in/b.jpg": FakeThumb("c:/in/b.jpg", INCLUDE)}}
        sup = make_support(
            dict_templates=dict(self.TEMPLATES),
            dict_gen_files={key: str(copy_f)},
            dict_gen_files_delete={key: str(del_f)},
            dict_gen_files_delrelpath={key: str(relp_f)},
            dict_source_target={key: {
                "c:/in/a.jpg": "c:/out/jpeg/a.jpg",
                "c:/in/b.jpg": "c:/out/jpeg/b.jpg",
                "c:/in/c.jpg": "c:/out/jpeg/c.jpg"}},   # c: kein Thumbnail
            dict_source_target_tooold={key: {"c:/in/c.jpg": "c:/out/jpeg/c.jpg"}},
            dict_outdirs_by_type={"JPEG": "c:/out/jpeg", "RAW": "c:/out/raw"},
            dict_relpath_by_type={"JPEG": {"sub/x.jpg": 1}, "RAW": {"y.RW2": 1}},
            platform=platform,
        )
        return sup, copy_f, del_f, relp_f

    def test_windows(self, tmp_path):
        sup, copy_f, del_f, relp_f = self._make(tmp_path, "WINDOWS")
        sup.write_cmdfile(self.KEY)
        # Copy: header, exclude auskommentiert, include aktiv.
        #Seit dem Umbau 20261120 landen nur Dateien MIT Thumbnail-Eintrag
        # in den cmd-Dateien (Dateien ohne Thumbnail sind nach dem neuen
        # Ablauf gar nicht mehr moeglich: Cancel beim Laden/Generieren
        # verwirft komplett; cmd-Dateien werden frisch beim Exec geschrieben).
        # c.jpg hat keinen Thumbnail-Eintrag -> wird nicht geschrieben.
        lines = copy_f.read_text(encoding="utf-8").split("\n")
        assert lines[0].startswith(":: generated by dateimeister ")
        assert lines[1:] == [
            ":: copy c:/in/a.jpg c:\\out\\jpeg\\a.jpg",
            "rem copied",
            " copy c:/in/b.jpg c:\\out\\jpeg\\b.jpg",
            "rem copied",
            "",
        ]
        # Delete: nur die include-Datei ist aktiv; c.jpg (kein Thumbnail)
        # wird nicht geschrieben
        lines = del_f.read_text(encoding="utf-8").split("\n")
        assert lines[0].startswith(":: generated by dateimeister ")
        assert lines[1:] == [
            ":: del c:\\out\\jpeg\\a.jpg",
            " del c:\\out\\jpeg\\b.jpg",
            "",
        ]
        # Delrelpath: @set OUTDIR je Typgruppe, <trenner> = Backslash
        lines = relp_f.read_text(encoding="utf-8").split("\n")
        assert lines[0].startswith(":: generated by dateimeister ")
        assert lines[1:] == [
            "@set OUTDIR=c:\\out\\jpeg",
            "del %OUTDIR%\\sub\\x.jpg",
            "@set OUTDIR=c:\\out\\raw",
            "del %OUTDIR%\\y.RW2",
            "rem finished",
            "exit",
            "",
        ]

    def test_unix(self, tmp_path):
        sup, copy_f, del_f, relp_f = self._make(tmp_path, "UNIX")
        sup.write_cmdfile(self.KEY)
        lines = copy_f.read_text(encoding="utf-8").split("\n")
        assert lines[0].startswith(":: generated by dateimeister ")
        assert lines[1] == ":: copy c:/in/a.jpg c:/out/jpeg/a.jpg"
        lines = relp_f.read_text(encoding="utf-8").split("\n")
        assert lines[2] == "del %OUTDIR%/sub/x.jpg"      # trenner = /
        # encoding seit Korrektur vom 03.11.2026: tools.CMD_FILE_ENCODING
        # (utf-8), s. test_utf8_non_cp1252_filenames. <trenner> für
        # platform außer WINDOWS/UNIX unersetzt - praktisch folgenlos,
        # da platform beim Start erzwungen wird.

    def test_utf8_non_cp1252_filenames(self, tmp_path):
        # seit Korrektur vom 03.11.2026: cmd-Dateien werden mit
        # tools.CMD_FILE_ENCODING ("utf-8") geschrieben. Dateinamen mit
        # Zeichen ausserhalb der System-Codepage (hier chinesisch)
        # erzeugen keinen UnicodeEncodeError mehr und überleben das
        # Round-Trip in die Datei. Vor der Korrektur bricht dieser Test
        # auf cp1252-Systemen mit UnicodeEncodeError ab.
        src = "c:/in/照片.jpg"
        tgt = "c:/out/jpeg/照片.jpg"
        key = self.KEY
        copy_f = tmp_path / "copy.cmd"
        del_f = tmp_path / "delete.cmd"
        relp_f = tmp_path / "delrelpath.cmd"
        tools.Globals.uncomment = "::"
        tools.Globals.imagetypes_selected = ["JPEG"]
        # Seit dem Umbau 20261120 schreibt write_cmdfile nur Dateien MIT
        # Thumbnail-Eintrag. Damit der UTF8-Round-Trip weiterhin testbar
        # bleibt, bekommt die nicht-cp1252-Datei hier einen (FakeThumb).
        tools.Globals.dict_thumbnails = {key: {src: FakeThumb(src, INCLUDE)}}
        sup = make_support(
            dict_templates=dict(self.TEMPLATES),
            dict_gen_files={key: str(copy_f)},
            dict_gen_files_delete={key: str(del_f)},
            dict_gen_files_delrelpath={key: str(relp_f)},
            dict_source_target={key: {src: tgt}},
            dict_source_target_tooold={key: {}},
            dict_outdirs_by_type={},
            dict_relpath_by_type={},
            platform="UNIX",
        )
        sup.write_cmdfile(key)
        text = copy_f.read_text(encoding="utf-8")
        assert "copy c:/in/照片.jpg c:/out/jpeg/照片.jpg" in text


# ===========================================================================
# on_closing
# ===========================================================================
@requires_ds
class TestOnClosing:

    def test_matching_object_removed(self):
        obj = object()
        sup = make_support(dict_file_image={"f.jpg": obj})
        sup.on_closing(SimpleNamespace(filename="f.jpg", obj=obj))
        assert sup.dict_file_image == {}

    def test_foreign_object_kept(self):
        obj = object()
        sup = make_support(dict_file_image={"f.jpg": obj})
        sup.on_closing(SimpleNamespace(filename="f.jpg", obj=object()))
        assert sup.dict_file_image == {"f.jpg": obj}

    def test_unknown_filename_ignored(self):
        obj = object()
        sup = make_support(dict_file_image={"f.jpg": obj})
        sup.on_closing(SimpleNamespace(filename="g.jpg", obj=obj))
        assert sup.dict_file_image == {"f.jpg": obj}


# ===========================================================================
# Workflow-Integrationstest
#
# Start -> Kamera OTHER -> Generate -> die ersten 3 JPEGs excluden ->
# EXEC-Button -> im EXEC-Fenster copy -> die nicht excludeten Dateien
# sind im richtigen Verzeichnis angekommen.
#
# Anders als die Charakterisierungs-Tests oben laeuft hier der KOMPLETTE
# Ablauf mit echter Logik und echten Dateien:
#   - echter Scan (dateimeister_generator.dateimeister) ueber ein eigens
#     angelegtes indir mit 5 JPEGs (unterschiedlicher Inhalt)
#   - echte Exclude-Events (FileStateChanged, genau wie
#     canvas_gallery_exclude / Kontextmenue sie feuern) auf echten
#     MyThumbnail-Objekten
#   - echte cmd-Datei (write_cmdfile) aus einer minimalen Template-Datei
#     mit echtem, ausfuehrbarem copy-Befehl
#   - echtes EXEC: MyExecWindow ist das ECHTE Fenster mit echtem Tk
#     (Absprache mit dem Autor: es darf kurz aufblitzen, haengt nie),
#     exec_handler fuehrt die cmd-Datei ueber cmd.exe aus - die Dateien
#     werden WIRKLICH kopiert.
# Einziger Ersatz: display_images_prepare. Statt der PIL-/Canvas-Anzeige
# registriert der Test echte MyThumbnail-Objekte in Anzeige-Reihenfolge;
# die Include-/Exclude-Logik (write_cmdfile, Event) arbeitet damit auf
# exakt denselben Objekten wie in der Produktion.
#
# Die echten Dateimeister-Testdaten und die NAS werden NICHT angefasst:
# indir, outdir (inkl. jpeg-Subdir), datadir mit cmd-Subdir, Template-
# Datei und Registry-XML-Kopie liegen alle unter Dateimeister-regtest/
# temp/run-<n>/<testname>/ (conftest.py lenkt das pytest-tmp_path dorthin
# um, die letzten 3 Laeufe bleiben liegen).
#
# Hinweis: cmd 'copy' legt keine Verzeichnisse an - das jpeg-Subdir im
# outdir muss wie in der Produktion bereits existieren (der Test legt
# es an).
# ===========================================================================

# minimale Template-Datei: echte, ausfuehrbare cmd-Befehle
WORKFLOW_TEMPLATES = (
    "[COPY]copy /Y \"<source>\" \"<target>\"[/COPY]\n"
    "[DELETE]del \"<target>\"[/DELETE]\n"
    "[DELRELPATH]rd /S /Q \"%OUTDIR%<trenner><relpath>\"[/DELRELPATH]\n"
    "[EMPTY]rem nothing to do[/EMPTY]\n"
)


class FakeBusy:
    """Ersatz fuer tools.BusyDialog (Tk-Dialog): der Generator braucht nur
    cancelled / update_progress / close."""

    def __init__(self, root, title="", text="", *args, **kw):
        # *args/**kw: die Produktion uebergibt inzwischen auch
        # position="CENTER", relative_to="root" - hier bewusst ignoriert
        self.cancelled = False
        self.progress_calls = []

    def update_progress(self, done, total):
        self.progress_calls.append((done, total))

    def close(self):
        pass


class FakeUR:
    """Ersatz fuer Undo_Redo.Undo_Redo_Dateimeister: fuer den Workflow
    reicht ein Stub, die Undo-/Redo-Tiefe ist nicht Gegenstand des Tests."""

    def reset(self):
        pass

    def historize_process(self):
        pass

    def get_processid_akt(self):
        return 1

    def endis_buttons(self):
        return 1, 1


class FakeCanvas:
    """Ersatz fuer tk.Canvas: canvas_gallery (delete / update_idletasks /
    focus_set) und der MyThumbnail-Canvas (itemconfigure) brauchen nur
    no-ops."""

    def delete(self, *args):
        pass

    def update_idletasks(self):
        pass

    def itemconfigure(self, *args, **kw):
        pass

    def focus_set(self):
        pass   # _set_state_selected haelt Strg+Z / Strg+A am Canvas


@requires_ds
@pytest.mark.skipif(DM is None,
                    reason="Dateimeister_exec konnte nicht importiert werden")
@pytest.mark.skipif(sys.platform != "win32",
                    reason="Workflow-Test braucht true_case_path und cmd.exe")
class TestWorkflowOtherExec:

    NAMES = ["img_001.jpg", "img_002.jpg", "img_003.jpg",
             "img_004.jpg", "img_005.jpg"]

    def _make(self, tmp_path, monkeypatch):
        """Baut Umgebung (echter Testbestand, siehe Abschnittskommentar)
        und App-Instanz. Rueckgabe: (sup, indir, outdir)."""
        monkeypatch.setattr(tools, "BusyDialog", FakeBusy)
        # echter Testbestand: 5 JPEGs mit unterschiedlichem Inhalt
        indir = tmp_path / "in"
        indir.mkdir()
        for i, name in enumerate(self.NAMES, 1):
            (indir / name).write_text("foto%d" % i, encoding="utf-8")
        outdir = tmp_path / "out"
        (outdir / "jpeg").mkdir(parents=True)   # Subdir aus der Registry-XML
        datadir = tmp_path / "daten"
        (datadir / "cmd").mkdir(parents=True)
        (datadir / "templates.txt").write_text(WORKFLOW_TEMPLATES,
                                               encoding="ascii")
        registry = tmp_path / "dateimeister_configfiles.xml"
        registry.write_text(REGISTRY_XML, encoding="utf-8")

        tools.Globals.config_files_xml = str(registry)
        tools.Globals.datadir = str(datadir)
        tools.Globals.cmd_files_subdir = "cmd"
        tools.Globals.uncomment = "@REM"
        tools.Globals.generated = False
        tools.Globals.imagetype = ""
        tools.Globals.imagetypes_selected = []
        tools.Globals.thumbnails = {}
        tools.Globals.dict_thumbnails = {}
        tools.Globals.dict_duplicates = {}
        tools.Globals.list_result_diatisch = None
        # wie __init__: frischer EventManager, dann Handler binden
        tools.Globals.eventManager = tools.EventManager()

        sup = make_support(
            lb_camera=FakeListbox(),
            o_camera=FakeEntry(),
            lb_gen=FakeListbox(),
            dict_lb_camera_index={},
            diatisch_camera_name="DIATISCH",
            label_indir=FakeLabel(str(indir)),
            label_outdir=FakeLabel(str(outdir)),
            label_num=FakeLabel("0"),
            l_label1=FakeLabel(),
            t_text1=FakeEntry(),
            canvas_gallery=FakeCanvas(),
            filemenu=FakeMenu(),
            button_generate=FakeButton(),
            button_select_all=FakeButton(),
            button_undo=FakeButton(),
            button_redo=FakeButton(),
            button_include=FakeButton(),
            button_exclude=FakeButton(),
            button_exec=FakeButton(),
            button_duplicates=FakeButton(),
            b_button1=FakeButton(),
            b_button_outdir=FakeButton(),
            cb_recursive_var=FakeVar(False),
            cb_prefix_var=FakeVar(False),
            cb_addrelpath_var=FakeVar(False),
            cb_newer_var=FakeVar(False),
            rbg=FakeVar("1"),        # sort within type
            rbvalue=FakeVar("1"),    # name asc
            dict_sort_method={},
            # wie __init__ (Zeile ~166): nur das Dict selbst; die
            # combined-Schluessel darin legt generate() an
            dict_duplicates_sourcefiles={},
            dict_status_image={},
            max_indirs=20,
            max_outdirs=15,
            UR=FakeUR(),
            dirchk=FakeDirChecker(),
            win_exec=None,
            win_duplicates=None,
            dict_file_image={},
            active_video_player=None,
            oldcamera="",
            # Platzhalter: BusyDialog ist gefakt, aber der Aufruf
            # tools.BusyDialog(self.root, ...) wertet das Attribut trotzdem
            # aus. Der Tk-Test setzt danach den echten Root (sup.root = root)
            root=None,
            _generate_in_progress=False,    # wie __init__: Re-Entry-Sperre
            templatefile=str(datadir / "templates.txt"),
        )
        tools.Globals.eventManager.bind("FileStateChanged",
                                        sup.on_file_state_changed)
        tools.Globals.eventManager.bind("Closing", sup.on_closing)
        # wie init() beim Start der Anwendung: Registry-XML laden,
        # lb_camera fuellen und die zuletzt benutzte Kamera eintragen.
        # Ohne diesen Schritt waere lb_camera leer und _select_camera
        # wuerde OTHER nicht finden.
        sup.dict_cameras, sup.dict_subdirs, sup.dict_process_image = \
            sup.get_camera_xml()

        # display_images_prepare ersetzt: echte MyThumbnail-Objekte in
        # Anzeige-Reihenfolge registrieren (statt PIL-/Canvas-Aufbau).
        def register_thumbnails(*args):
            combined = tools.Globals.imagetype
            tools.Globals.dict_thumbnails[combined] = {}
            tools.Globals.thumbnails[combined] = []
            for lineno, (src, tgt) in enumerate(
                    sup.dict_source_target[combined].items()):
                th = tools.MyThumbnail(
                    None, sup, 0, 0, src, 0, src, None, None, None, [],
                    lineno, None, "n", FakeCanvas(), tgt, "JPEG")
                tools.Globals.dict_thumbnails[combined][src] = th
                tools.Globals.thumbnails[combined].append(th)

        sup.display_images_prepare = register_thumbnails
        return sup, indir, outdir

    def _select_other_and_generate(self, sup):
        """Schritte 1-3: Kamera OTHER auswaehlen, nur JPEG selektieren,
        Generate druecken (der echte Button-Callback)."""
        assert sup._select_camera("OTHER") is True
        assert sup.o_camera.get() == "OTHER"
        assert sup.dict_gen_files_keys == ["JPEG", "RAW", "VIDEO"]
        # nur JPEG: RAW und VIDEO abwaehlen (wie per Klick in lb_gen)
        sup.lb_gen.selection_clear(0, "end")
        sup.lb_gen.selection_set(0)
        sup.imagetypes_click_order = [0]
        sup.Button_generate_pressed()          # der echte Button-Callback
        assert tools.Globals.imagetype == "JPEG"
        assert tools.Globals.generated is True

    def _exclude_first_three(self, sup):
        """Schritt 4: die ersten 3 JPEGs der Anzeige excluden - ueber den
        echten Event-Mechanismus."""
        thumbs = tools.Globals.thumbnails["JPEG"]
        assert [os.path.basename(t.getFile()) for t in thumbs] == self.NAMES
        for th in thumbs[:3]:
            tools.Globals.eventManager.generate(
                "FileStateChanged",
                tools.FileStateEvent(th.getFile(), EXCLUDE))
        assert [t.getState() for t in thumbs] == [EXCLUDE] * 3 + [INCLUDE] * 2

    def test_generate_exclude_cmdfile(self, tmp_path, monkeypatch):
        """Schritte 1-4 + cmd-Datei (noch ohne exec): Scan-Ergebnis,
        Anzeige-Reihenfolge, Exclude und die @REM-Zeilen der frisch
        geschriebenen copy-Datei."""
        sup, indir, outdir = self._make(tmp_path, monkeypatch)
        try:
            self._select_other_and_generate(sup)
            # Scan: 5 JPEGs, Ziele im jpeg-Subdir (aus der Registry-XML)
            st = sup.dict_source_target["JPEG"]
            assert len(st) == 5
            assert [os.path.basename(f) for f in st] == self.NAMES
            for tgt, name in zip(st.values(), self.NAMES):
                assert tgt.lower().endswith("/jpeg/" + name)
            self._exclude_first_three(sup)
            # cmd-Datei frisch schreiben, wie button_exec_pressed es tut
            sup.write_cmdfile("JPEG")
            with open(sup.dict_gen_files["JPEG"],
                      encoding=tools.CMD_FILE_ENCODING) as f:
                lines = f.read().splitlines()
            copy_lines = [l for l in lines if "copy /Y" in l]
            assert len(copy_lines) == 5
            commented = [l for l in copy_lines
                         if l.lstrip().startswith("@REM")]
            assert len(commented) == 3
            for line, name in zip(commented, self.NAMES[:3]):
                assert name in line
        finally:
            tools.Globals.eventManager = tools.EventManager()   # Listener entfernen

    def test_full_workflow_exec_copy(self, tmp_path, monkeypatch):
        """Alle 7 Schritte inkl. echtem EXEC-Fenster: die 2 nicht
        excludeten JPEGs muessen im jpeg-Subdir des outdir ankommen
        (echtes cmd.exe), die 3 excludeten nicht."""
        try:
            import tkinter as tk
        except Exception:
            pytest.skip("tkinter nicht verfuegbar")
        try:
            root = tk.Tk()
        except Exception as exc:
            pytest.skip("Tk-Root nicht initialisierbar: %s" % exc)
        root.withdraw()
        sup, indir, outdir = self._make(tmp_path, monkeypatch)
        sup.root = root
        try:
            self._select_other_and_generate(sup)
            self._exclude_first_three(sup)
            # Schritt 5: EXEC-Button (schreibt die cmd-Datei frisch und
            # oeffnet das ECHTE EXEC-Fenster)
            sup.button_exec_pressed()
            win = sup.win_exec
            assert isinstance(win, DM.MyExecWindow)
            win.root.withdraw()                # kurz aufblitzen ist ok
            # Schritt 6: im EXEC-Fenster 'copy' (Radiobutton) + Execute
            win.rb_value.set("copy")
            win.script_select()
            assert win.action == "copy"
            win.exec_handler()                 # echtes cmd.exe
            # Schritt 7: nicht excludete Dateien im richtigen Verzeichnis
            copied = sorted(p.name for p in (outdir / "jpeg").iterdir())
            assert copied == ["img_004.jpg", "img_005.jpg"]
            assert (outdir / "jpeg" / "img_004.jpg").read_text(
                encoding="utf-8") == "foto4"
            assert (outdir / "jpeg" / "img_005.jpg").read_text(
                encoding="utf-8") == "foto5"
            for name in self.NAMES[:3]:
                assert not (outdir / "jpeg" / name).exists()
            # cmd-Ausgabe ist im Messages-Fenster gelandet
            assert len(win.Text_messages.get("1.0", "end").strip()) > 0
            win.close_handler()
        finally:
            tools.Globals.eventManager = tools.EventManager()
            root.destroy()


# ===========================================================================
# Paket A (20261130): Include/Exclude-All, Undo/Redo-Integration,
# Player-Verwaltung, state_gen_required, Generate-Zweige, Cancel-Abbruch
# ===========================================================================

class FakeURChain:
    """Undo_Redo-Ersatz mit steuerbarer Prozesskette: historize_process
    vergibt aufsteigende Prozess-IDs, process_undo/-redo wandern in der
    Kette und melden an den Raendern rc=False."""

    def __init__(self):
        self.akt = 1

    def reset(self):
        self.akt = 1

    def historize_process(self):
        self.akt += 1

    def get_processid_akt(self):
        return self.akt

    def endis_buttons(self):
        return (self.akt > 1, True)

    def process_undo(self):
        if self.akt <= 1:
            return (False, self.akt, self.akt)
        self.akt -= 1
        return (True, self.akt, self.akt + 1)

    def process_redo(self):
        self.akt += 1
        return (True, self.akt, self.akt - 1)


class FakePlayer:
    """VideoPlayer-Ersatz: pstop/destroy/getRun werden mitgezaehlt.
    Nach pstop meldet getRun False (wie der echte Player)."""

    def __init__(self, running=True):
        self.running = running
        self.stops = 0
        self.destroyed = False

    def getRun(self):
        return self.running and self.stops == 0

    def pstop(self):
        self.stops += 1

    def destroy(self):
        self.destroyed = True


def _make_edit_env():
    """Gemeinsame Umgebung fuer Include/Exclude-All und Undo/Redo:
    3 Thumbnails (2x INCLUDE, 1x EXCLUDE) unter dem Display-Key 'JPEG',
    echter EventManager mit gebundenem on_file_state_changed."""
    tools.Globals.imagetype = "JPEG"
    tools.Globals.generated = False
    tools.Globals.eventManager = tools.EventManager()
    t1 = FakeThumb("c:/in/a.jpg", INCLUDE)
    t2 = FakeThumb("c:/in/b.jpg", EXCLUDE)
    t3 = FakeThumb("c:/in/c.jpg", INCLUDE)
    tools.Globals.thumbnails = {"JPEG": [t1, t2, t3]}
    tools.Globals.dict_thumbnails = {"JPEG": {t.file: t
                                              for t in (t1, t2, t3)}}
    sup = make_support(
        UR=FakeURChain(),
        dict_status_image={},
        button_exclude=FakeButton(),
        button_include=FakeButton(),
        button_undo=FakeButton(),
        button_redo=FakeButton(),
        label_num=FakeLabel("0"),
        t_text1=FakeEntry(),
        canvas_gallery=FakeCanvas(),
        active_video_player=None,
        root=None,   # process_undo nennt messagebox.showinfo(parent=self.root)
    )
    tools.Globals.eventManager.bind("FileStateChanged",
                                    sup.on_file_state_changed)
    return sup, [t1, t2, t3]


@requires_ds
class TestIncludeExcludeAll:
    """button_exclude_all / button_include_all: nur abweichende States
    feuern ein Event, am Ende GENAU EIN Historize-Eintrag fuer die
    Sammel-Aktion (die Events tragen do_historize=False)."""

    def test_exclude_all_flips_only_includes(self):
        sup, thumbs = _make_edit_env()
        sup.button_exclude_all()
        t1, t2, t3 = thumbs
        # t2 war schon EXCLUDE -> unveraendert, kein Event dafuer
        assert [t.getState() for t in thumbs] == [EXCLUDE, EXCLUDE, EXCLUDE]
        # EIN Historize-Eintrag fuer die Sammel-Aktion, nicht einer pro Datei
        assert sup.UR.akt == 2

    def test_include_all_flips_only_excludes(self):
        sup, thumbs = _make_edit_env()
        sup.button_include_all()
        t1, t2, t3 = thumbs
        # t1/t3 waren schon INCLUDE -> unveraendert
        assert [t.getState() for t in thumbs] == [INCLUDE, INCLUDE, INCLUDE]
        assert sup.UR.akt == 2

    def test_all_already_in_state_no_historize(self):
        sup, thumbs = _make_edit_env()
        for t in thumbs:
            t.setState(EXCLUDE)
        sup.button_exclude_all()
        # nichts zu aendern -> kein Event, kein Historize-Eintrag
        assert sup.UR.akt == 1


@requires_ds
class TestUndoRedoIntegration:
    """Historisierung ueber FileStateEvents und Wiederherstellung via
    process_undo / process_redo (apply_process_id + endis_buttons)."""

    def test_historize_snapshots_states_and_enables_undo(self):
        sup, thumbs = _make_edit_env()
        sup.historize_process()   # -> Prozess-ID 2
        t1, t2, t3 = thumbs
        assert sup.dict_status_image[2] == {t1.file: INCLUDE,
                                            t2.file: EXCLUDE,
                                            t3.file: INCLUDE}
        # undo moeglich (akt > 1), redo wie von der Kette gemeldet
        # (Tk-Konstanten: tk.NORMAL == "normal")
        assert sup.button_undo.calls[-1]["state"] == "normal"
        assert sup.button_redo.calls[-1]["state"] == "normal"

    def test_event_historizes_and_undo_restores(self):
        sup, thumbs = _make_edit_env()
        t1, t2, t3 = thumbs
        sup.historize_process()                     # ID 2
        tools.Globals.eventManager.generate(
            "FileStateChanged", tools.FileStateEvent(t1.file, EXCLUDE))
        # Einzel-Event historisiert selbst -> ID 3 mit neuem Zustand
        assert sup.dict_status_image[3][t1.file] == EXCLUDE
        sup.process_undo((0, 0))                    # zurueck zu ID 2
        assert [t.getState() for t in thumbs] == [INCLUDE, EXCLUDE, INCLUDE]

    def test_redo_after_undo_reapplies(self):
        sup, thumbs = _make_edit_env()
        t1, t2, t3 = thumbs
        sup.historize_process()
        tools.Globals.eventManager.generate(
            "FileStateChanged", tools.FileStateEvent(t1.file, EXCLUDE))
        sup.process_undo((0, 0))
        sup.process_redo((0, 0))
        assert [t.getState() for t in thumbs] == [EXCLUDE, EXCLUDE, INCLUDE]

    def test_undo_at_boundary_shows_info_and_keeps_state(self, silence_messageboxes):
        sup, thumbs = _make_edit_env()
        sup.process_undo((0, 0))
        assert len(silence_messageboxes) == 1
        assert silence_messageboxes[0][1][0] == "UNDO"
        assert [t.getState() for t in thumbs] == [INCLUDE, EXCLUDE, INCLUDE]

@requires_ds
class TestStopReleasePlayers:
    """stop_all_players stoppt nur LAUFENDE Player ueber alle Display-
    Keys und raeumt active_video_player auf; release_players stoppt und
    zerstoert und haengt die Player von den Thumbnails ab."""

    def _env(self):
        tools.Globals.imagetype = "JPEG"
        tools.Globals.thumbnails = {
            "JPEG": [FakeThumb("a", INCLUDE), FakeThumb("b", INCLUDE)],
            "JPEG-RAW": [FakeThumb("c", INCLUDE)],
        }
        p1 = FakePlayer(running=True)
        p2 = FakePlayer(running=False)
        p3 = FakePlayer(running=True)
        tools.Globals.thumbnails["JPEG"][0].setPlayer(p1)
        tools.Globals.thumbnails["JPEG"][1].setPlayer(p2)
        tools.Globals.thumbnails["JPEG-RAW"][0].setPlayer(p3)
        sup = make_support(active_video_player=FakePlayer(running=True))
        return sup, p1, p2, p3

    def test_stop_all_players_stops_only_running(self):
        sup, p1, p2, p3 = self._env()
        stopped = sup.stop_all_players()
        assert stopped == [p1, p3]          # nur laufende Player
        assert p1.stops == 1 and p2.stops == 0 and p3.stops == 1
        # active_video_player: gestoppt und vergessen
        assert sup.active_video_player is None

    def test_release_players_all(self):
        sup, p1, p2, p3 = self._env()
        sup.release_players()
        assert p1.destroyed and p2.destroyed and p3.destroyed
        for key in ("JPEG", "JPEG-RAW"):
            assert all(t.getPlayer() is None
                       for t in tools.Globals.thumbnails[key])
        assert sup.active_video_player is None

    def test_release_players_subset_keeps_rest(self):
        sup, p1, p2, p3 = self._env()
        sup.release_players(keys=["JPEG-RAW"])
        assert p3.destroyed
        assert not p1.destroyed and not p2.destroyed
        assert tools.Globals.thumbnails["JPEG"][0].getPlayer() is p1


@requires_ds
class TestStateGenRequired:
    """state_gen_required verwirft ALLE Daten des Display-Keys (auch die
    neue Suffix-Zaehlung), disablet alle Folge-Buttons und laesst andere
    Keys sowie die lb_gen-Auswahl unberuehrt."""

    def _sup(self):
        tools.Globals.imagetype = "JPEG"
        tools.Globals.generated = True
        tools.Globals.thumbnails = {
            "JPEG": [FakeThumb("a", EXCLUDE)],
            "RAW": [FakeThumb("b", INCLUDE)],
        }
        tools.Globals.dict_thumbnails = {
            "JPEG": {"a": tools.Globals.thumbnails["JPEG"][0]},
            "RAW": {"b": tools.Globals.thumbnails["RAW"][0]},
        }
        tools.Globals.dict_duplicates = {"JPEG": {"t.jpg": ["a"]}}
        return make_support(
            dict_source_target={"JPEG": {"a": "b"}, "RAW": {"c": "d"}},
            dict_source_target_jpeg={"JPEG": {}, "RAW": {}},
            dict_source_target_tooold={"JPEG": {}, "RAW": {}},
            dict_suffixes_count={"JPEG": {"JPG": {"x.jpg"}}},
            dict_relpath={"JPEG": {}, "RAW": {}},
            dict_gen_files={"JPEG": "copy.cmd"},
            dict_gen_files_delete={"JPEG": "delete.cmd"},
            dict_gen_files_delrelpath={"JPEG": "delrel.cmd"},
            dict_sort_method={"JPEG": "1"},
            button_undo=FakeButton(), button_redo=FakeButton(),
            button_exclude=FakeButton(), button_include=FakeButton(),
            button_exec=FakeButton(), button_duplicates=FakeButton(),
            label_num=FakeLabel("5"),
            t_text1=FakeEntry(),
            canvas_gallery=FakeCanvas(),
            filemenu=FakeMenu(),   # state_gen_required entryconfig't das Filemenu
            active_video_player=None,
        )

    def test_discard_pops_key_disables_buttons(self):
        sup = self._sup()
        sup.state_gen_required()
        # combined-Key ist komplett weg, auch die Suffix-Zaehlung
        assert "JPEG" not in sup.dict_source_target
        assert "JPEG" not in sup.dict_suffixes_count
        # andere Keys bleiben unberuehrt
        assert "RAW" in sup.dict_source_target
        assert tools.Globals.dict_duplicates == {}
        # globals: kein 'bereits generiert' mehr
        assert tools.Globals.generated is False
        # alle Folge-Buttons DISABLE
        for btn in (sup.button_undo, sup.button_redo, sup.button_exclude,
                    sup.button_include, sup.button_exec,
                    sup.button_duplicates):
            assert btn.calls[-1]["state"] == "disabled"   # tk.DISABLED
        # Zaehleranzeige und Anzeige geleert
        assert sup.label_num.text == "0"
        assert tools.Globals.thumbnails["JPEG"] == []
        assert tools.Globals.dict_thumbnails["JPEG"] == {}
        # RAW-Anzeige bleibt bestehen
        assert len(tools.Globals.thumbnails["RAW"]) == 1


@requires_ds
class TestGenerateBranches:
    """Button_generate_pressed: die drei Zweige - keine Auswahl
    (messagebox, kein Generate), bereits generiert (nur Re-Sort und
    Anzeige) und Neugenerierung."""

    def _sup(self, generated, combined_in_dict=True):
        tools.Globals.generated = generated
        tools.Globals.imagetype = ""
        tools.Globals.imagetypes_selected = []
        return make_support(
            lb_gen=FakeListbox(),
            label_indir=FakeLabel("c:/in"),
            label_outdir=FakeLabel("c:/out"),
            o_camera=FakeEntry("OTHER"),
            rbg=FakeVar("1"),
            rbvalue=FakeVar("1"),
            dict_sort_method={},
            dict_source_target={"JPEG": {"a": "b"}} if combined_in_dict else {},
            dict_source_target_jpeg={},
            dict_source_target_tooold={},
            dict_gen_files={},
            dict_gen_files_delete={},
            dict_gen_files_delrelpath={},
            dict_gen_files_keys=["JPEG", "RAW", "VIDEO"],
            imagetypes_click_order=[],
            dict_status_image={},
            UR=FakeURChain(),
            button_undo=FakeButton(), button_redo=FakeButton(),
            button_exclude=FakeButton(), button_include=FakeButton(),
            button_exec=FakeButton(), button_duplicates=FakeButton(),
            label_num=FakeLabel("0"),
            t_text1=FakeEntry(),
            canvas_gallery=FakeCanvas(),
            b_button1=FakeButton(),
            b_button_outdir=FakeButton(),
            button_select_camera=FakeButton(),
            _generate_in_progress=False,
        )

    def test_no_type_selected_shows_info(self, silence_messageboxes):
        sup = self._sup(False)
        sup._get_selected_types = lambda: []
        gen_calls = []
        sup.generate = lambda *a: gen_calls.append(a)
        rc = sup.Button_generate_pressed()
        assert rc is None
        assert len(silence_messageboxes) == 1
        assert silence_messageboxes[0][1][0] == "Generate"
        assert gen_calls == []

    def test_already_generated_resorts_and_displays(self):
        sup = self._sup(True)
        sup._get_selected_types = lambda: ["JPEG"]
        sort_calls = []
        sup._sort_within_types = lambda combined, m: sort_calls.append((combined, m))
        display_calls = []
        sup.display_images_prepare = lambda *a: display_calls.append(a)
        gen_calls = []
        sup.generate = lambda *a: gen_calls.append(a)
        rc = sup.Button_generate_pressed()
        assert rc is None
        # kein neuer Scan, nur Re-Sort mit Default-Methode und Anzeige
        assert gen_calls == []
        assert sort_calls == [("JPEG", 1)]
        assert len(display_calls) == 1
        assert tools.Globals.imagetype == "JPEG"
        assert tools.Globals.imagetypes_selected == ["JPEG"]

    def test_not_generated_calls_generate(self):
        sup = self._sup(False)
        sup._get_selected_types = lambda: ["JPEG"]
        gen_calls = []
        sup.generate = lambda *a: gen_calls.append(a)
        sup.Button_generate_pressed()
        assert len(gen_calls) == 1
        assert tools.Globals.generated is False


@requires_ds
@pytest.mark.skipif(DM is None,
                    reason="Dateimeister_exec konnte nicht importiert werden")
@pytest.mark.skipif(sys.platform != "win32",
                    reason="Workflow-Test braucht true_case_path und cmd.exe")
class TestGenerateCancel:
    """Cancel beim Generieren (BusyDialog.cancelled): die Teilergebnisse
    werden komplett verworfen - wie nach einem Kamera-Wechsel. Es wird
    keine cmd-Datei geschrieben, generated bleibt False."""

    def test_cancel_discards_everything(self, tmp_path, monkeypatch):
        wf = TestWorkflowOtherExec()
        sup, indir, outdir = wf._make(tmp_path, monkeypatch)
        try:
            assert sup._select_camera("OTHER") is True
            # nur JPEG selektieren (wie per Klick in lb_gen), sonst
            #combined = "JPEG-RAW-VIDEO"
            sup.lb_gen.selection_clear(0, "end")
            sup.lb_gen.selection_set(0)
            sup.imagetypes_click_order = [0]
            # sofort gecancelter BusyDialog statt des echten; Achtung:
            # FakeBusy.__init__ setzt self.cancelled = False, deshalb
            # MUSS der Wert im __init__ (nicht als Klassenattribut) stehen
            class CancelBusy(FakeBusy):
                def __init__(self, *a, **kw):
                    super().__init__(*a, **kw)
                    self.cancelled = True
            monkeypatch.setattr(tools, "BusyDialog", CancelBusy)
            # kein echter Scan - Gegenstand des Tests ist der Abbruch-Pfad
            monkeypatch.setattr(DS.DG, "dateimeister",
                                lambda *a, **kw: ({}, {}, {}, {}, {}))
            combined = sup._combined_key(["JPEG"])
            sup.generate()
            # verworfen: der combined-Key ist aus allen Dicts weg
            assert combined not in sup.dict_source_target
            assert combined not in sup.dict_suffixes_count
            assert tools.Globals.generated is False
            # alle Folge-Buttons DISABLE
            for btn in (sup.button_exec, sup.button_duplicates,
                        sup.button_undo, sup.button_redo):
                assert btn.calls and btn.calls[-1].get("state") == "disabled"
            # es wurde KEINE cmd-Datei angelegt
            assert list((tmp_path / "daten" / "cmd").iterdir()) == []
        finally:
            tools.Globals.eventManager = tools.EventManager()


# ===========================================================================
# Paket B (20261202): Multi-Select im Explorer-Modus
#
# Der Auswahlzustand liegt dateinamenbasiert auf der Support-Instanz
# (selection / sel_anchor / sel_imagetype), das Sichtbarkeits-Flag des
# Rahmens am Thumbnail (frame_selected). getestet werden: Klick / Strg /
# Umschalt-Semantik, Auswahl-Buttons, Batch-Exclude/Include (GENAU EIN
# Undo-Schritt), Strg+A und die Reparatur durch _selection_sync.
# ===========================================================================

@requires_ds
class TestMultiSelect:

    def _env(self):
        tools.Globals.imagetype = "JPEG"
        tools.Globals.generated = False
        tools.Globals.eventManager = tools.EventManager()
        t1 = FakeThumb("c:/in/a.jpg", INCLUDE)
        t2 = FakeThumb("c:/in/b.jpg", EXCLUDE)
        t3 = FakeThumb("c:/in/c.jpg", INCLUDE)
        tools.Globals.thumbnails = {"JPEG": [t1, t2, t3]}
        tools.Globals.dict_thumbnails = {"JPEG": {t.file: t
                                                  for t in (t1, t2, t3)}}
        sup = make_support(
            UR=FakeURChain(),
            dict_status_image={},
            button_exclude=FakeButton(),
            button_include=FakeButton(),
            button_undo=FakeButton(),
            button_redo=FakeButton(),
            label_num=FakeLabel("0"),
            t_text1=FakeEntry(),
            canvas_gallery=FakeCanvas(),
            active_video_player=None,
            root=None,
        )
        tools.Globals.eventManager.bind("FileStateChanged",
                                        sup.on_file_state_changed)
        return sup, [t1, t2, t3]

    def test_click_selects_single_and_sets_anchor(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t1, 0)
        assert sup.selection == {t1.file}
        assert sup.sel_anchor == t1.file
        assert sup.sel_imagetype == "JPEG"
        assert [t.frame_selected for t in (t1, t2, t3)] == [True, False, False]
        # a ist INCLUDE -> "exclude selected" moeglich, "include selected" nicht
        assert sup.button_exclude_sel.calls[-1]["state"] == "normal"
        assert sup.button_include_sel.calls[-1]["state"] == "disabled"

    def test_ctrl_click_toggles_in_and_out(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t1, sup.SEL_CTRL)
        assert sup.selection == {t1.file}
        sup.select_click(t1, sup.SEL_CTRL)
        assert sup.selection == set()
        assert [t.frame_selected for t in (t1, t2, t3)] == [False, False, False]

    def test_shift_click_selects_range(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t1, 0)                       # Anker
        sup.select_click(t3, sup.SEL_SHIFT, index=2)  # Bereich 0..2
        assert sup.selection == {t1.file, t2.file, t3.file}
        assert [t.frame_selected for t in (t1, t2, t3)] == [True, True, True]

    def test_shift_without_anchor_selects_single(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t2, sup.SEL_SHIFT, index=1)  # noch kein Anker
        assert sup.selection == {t2.file}

    def test_select_all(self):
        sup, (t1, t2, t3) = self._env()
        assert sup.select_all() == "break"
        assert sup.selection == {t1.file, t2.file, t3.file}
        assert sup.sel_anchor == t1.file

    def test_exclude_selected_is_one_history_step(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t1, 0)
        sup.select_click(t3, sup.SEL_CTRL)            # Auswahl = {a, c}, beide INCLUDE
        sup.exclude_selected()
        assert [t.getState() for t in (t1, t2, t3)] == [EXCLUDE, EXCLUDE, EXCLUDE]
        # GENAU EIN Historize-Eintrag fuer den Batch (nicht einer pro Datei)
        assert sup.UR.akt == 2

    def test_include_selected_touches_only_selected(self):
        sup, (t1, t2, t3) = self._env()
        sup.selection_apply({t2.file}, t2.file)       # nur b ist EXCLUDE
        sup.include_selected()
        assert [t.getState() for t in (t1, t2, t3)] == [INCLUDE, INCLUDE, INCLUDE]
        assert sup.UR.akt == 2

    def test_batch_no_change_no_history_entry(self):
        sup, (t1, t2, t3) = self._env()
        sup.selection_apply({t2.file}, t2.file)       # b ist schon EXCLUDE
        sup.exclude_selected()
        assert sup.UR.akt == 1                        # kein Event, kein Eintrag

    def test_selection_buttons_follow_states(self):
        sup, (t1, t2, t3) = self._env()
        sup.selection_apply({t2.file}, t2.file)       # b EXCLUDE -> include moeglich
        assert sup.button_include_sel.calls[-1]["state"] == "normal"
        assert sup.button_exclude_sel.calls[-1]["state"] == "disabled"
        sup.include_selected()
        sup.update_selection_buttons()                # alles INCLUDE
        assert sup.button_include_sel.calls[-1]["state"] == "disabled"

    def test_selection_sync_drops_vanished_files(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_all()
        # b verschwindet aus der Anzeige (z.B. nach Sortierwechsel)
        tools.Globals.thumbnails["JPEG"] = [t1, t3]
        sup._selection_sync("JPEG")
        assert sup.selection == {t1.file, t3.file}
        # t2 ist nicht mehr in der Anzeige: sein Flag bleibt unaufgeraeumt
        # zurueck (harmlos, das Thumbnail ist weg) - gepinnt als Verhalten
        assert [t.frame_selected for t in (t1, t2, t3)] == [True, True, True]

    def test_selection_sync_resets_foreign_imagetype(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t1, 0)
        tools.Globals.thumbnails["RAW"] = []
        sup._selection_sync("RAW")
        assert sup.selection == set()
        assert sup.sel_imagetype == "RAW"
        assert sup.sel_anchor is None

    def test_clear_and_reset(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t1, 0)
        sup.selection_clear()
        assert sup.selection == set()
        assert t1.frame_selected is False
        # selection_reset vergisst OHNE die Thumbnails anzufassen
        sup.select_click(t1, 0)
        sup.selection_reset()
        assert sup.selection == set()
        assert t1.frame_selected is True

    def test_show_print_buttons_follow_capability(self):
        sup, (t1, t2, t3) = self._env()
        sup.select_click(t1, 0)     # FakeThumb-Default: zeigbar, heil, kein Video
        assert sup.button_show_sel.calls[-1]["state"] == "normal"
        assert sup.button_print_sel.calls[-1]["state"] == "normal"
        t1.broken = True            # defekte Datei: weder zeigen noch drucken
        sup.update_selection_buttons()
        assert sup.button_show_sel.calls[-1]["state"] == "disabled"
        assert sup.button_print_sel.calls[-1]["state"] == "disabled"

    def test_show_button_disabled_when_no_image(self):
        sup, (t1, t2, t3) = self._env()
        t1._image = 0               # MyThumbnail-Konvention: 0 = kein Bild geladen
        sup.select_click(t1, 0)
        assert sup.button_show_sel.calls[-1]["state"] == "disabled"
        # aber druckbar (nicht broken, kein Video)
        assert sup.button_print_sel.calls[-1]["state"] == "normal"


# ===========================================================================
# Paket B-Erweiterung (20261203): Button 'show selected'
#
# show_selected_images: Detailfenster fuer alle ZEIGBAREN ausgewaehlten
# Thumbnails in ANZEIGE-Reihenfolge; Rueckfrage (askyesno) erst oberhalb
# SHOW_SELECTED_WARN und nur fuer NOCH NICHT offene Detailfenster
# (bereits offene werden nur aktiviert, zaehlen aber nicht als neu).
# display_image ist gefakt (Recorder), messagebox ueber das mb-Fixture
# (askyesno-Default: ja).
# ===========================================================================

@requires_ds
class TestShowSelected:

    def _env(self, count=3):
        tools.Globals.imagetype = "JPEG"
        tools.Globals.eventManager = tools.EventManager()
        thumbs = [FakeThumb("c:/in/img_%03d.jpg" % i, INCLUDE)
                  for i in range(1, count + 1)]
        tools.Globals.thumbnails = {"JPEG": list(thumbs)}
        tools.Globals.dict_thumbnails = {"JPEG": {t.file: t for t in thumbs}}
        sup = make_support(
            UR=FakeURChain(),
            dict_status_image={},
            dict_file_image={},           # showfile -> offenes Detailfenster
            button_exclude=FakeButton(),
            button_include=FakeButton(),
            button_undo=FakeButton(),
            button_redo=FakeButton(),
            button_exclude_sel=FakeButton(),
            button_include_sel=FakeButton(),
            label_num=FakeLabel("0"),
            t_text1=FakeEntry(),
            canvas_gallery=FakeCanvas(),
            active_video_player=None,
            root=None,
        )
        sup.display_calls = []
        sup.display_image = lambda t: sup.display_calls.append(t)
        tools.Globals.eventManager.bind("FileStateChanged",
                                        sup.on_file_state_changed)
        return sup, thumbs

    def test_opens_all_in_display_order_without_asking(self, silence_messageboxes):
        sup, thumbs = self._env(3)
        sup.selection_apply({thumbs[2].file, thumbs[0].file}, thumbs[2].file)
        sup.show_selected_images()
        assert [t.file for t in sup.display_calls] == \
               [thumbs[0].file, thumbs[2].file]
        assert silence_messageboxes == []

    def test_warning_above_limit_accepted(self, silence_messageboxes):
        sup, thumbs = self._env(12)
        sup.select_all()
        sup.show_selected_images()
        assert len(sup.display_calls) == 12
        assert len(silence_messageboxes) == 1
        assert "12" in silence_messageboxes[0][1][1]

    def test_warning_declined_opens_nothing(self, silence_messageboxes, monkeypatch):
        sup, thumbs = self._env(12)
        monkeypatch.setattr(DS.messagebox, "askyesno",
                            lambda *a, **kw: False)
        sup.select_all()
        sup.show_selected_images()
        assert sup.display_calls == []

    def test_already_open_are_not_new_but_activated(self, silence_messageboxes):
        sup, thumbs = self._env(12)
        for t in thumbs[:11]:
            sup.dict_file_image[t.file] = object()
        sup.select_all()
        sup.show_selected_images()
        assert silence_messageboxes == []
        assert len(sup.display_calls) == 12

    def test_unshowable_skipped(self, silence_messageboxes):
        sup, thumbs = self._env(3)
        thumbs[1].broken = True
        sup.select_all()
        sup.show_selected_images()
        assert [t.file for t in sup.display_calls] == \
               [thumbs[0].file, thumbs[2].file]

# ===========================================================================
# CameraAutoCreate (Dateimeister_camera_autocreate, 20261208):
# Suffix-Zuweisung aus lb_messages + eigene Undo/Redo-Historie (XML-Snapshots)
# ===========================================================================

CAM_AUTO_XML = """<config_files>
  <camera name="OTHER" usedate="20261208-10:00:00">
    <type name="JPEG">
      <suffix name="JPG">
        <process_image process="JPEG" />
      </suffix>
      <subdir subdir="jpeg" />
    </type>
  </camera>
</config_files>
"""


class TestCameraAutoCreate:
    """Charakterisierende Tests fuer das Mixin Dateimeister_camera_autocreate.

    Aufbau wie make_support: Instanz OHNE Tk, Fake-Widgets. Die
    XML-Schreib- und Snapshot-Logik laeuft ECHT gegen eine XML in
    tmp_path; gefaked sind nur die UI-Ränder (messagebox, _reg_refresh).
    """

    @pytest.fixture
    def camauto(self, tmp_path, monkeypatch):
        """(sup, xml_pfad, boxes, refreshes) - fertig verdrahtetes Objekt."""
        CAMAUTO = pytest.importorskip("Dateimeister_camera_autocreate")
        UR = pytest.importorskip("Undo_Redo")
        xml = tmp_path / "camauto.xml"
        xml.write_text(CAM_AUTO_XML, encoding="utf-8")
        tools.Globals.config_files_xml = str(xml)

        sup = make_support()
        sup.debug_p = False
        sup.UR_reg = UR.Undo_Redo_Registry(False)
        sup.reg_snapshots = {}
        sup.reg_text = {}
        sup.o_camera = FakeVar("OTHER")
        sup.root = SimpleNamespace()   # nur parent-Argument der messagebox
        # dict_cameras / dict_subdirs im PRODUKTIONSFORMAT: get_camera_xml()
        # baut dict_cameras mit Komma-STRINGS ("JPG, JPEG") und dict_subdirs
        # FLACH pro Kamera ({type: subdir}) - nicht die DX-Roh-Dicts mit
        # Listen/ Verschachtelung. get_camera_suffixes (vom Plan benutzt)
        # ruft .split(",") auf diese Werte auf.
        _dx = __import__("dateimeister_config_xml")
        _raw_cameras = _dx.get_cameras_types_suffixes(str(xml))
        sup.dict_cameras = {cam: {t: ", ".join(sufs)
                                  for t, sufs in types.items()}
                            for cam, types in _raw_cameras.items()}
        sup.dict_subdirs = dict(
            _dx.get_subdirs_per_camera(str(xml)).get("OTHER", {}))

        # _reg_refresh faken: er wuerde get_camera_xml + generate() fahren
        refreshes = []
        sup._reg_refresh = lambda camera_key, types_before: refreshes.append(
            (camera_key, tuple(sorted(types_before))))

        # messagebox des MIXIN-Moduls abfangen (nicht DS.messagebox!)
        boxes = []
        rec = lambda title, message, *a, **kw: boxes.append((title, message))
        monkeypatch.setattr(CAMAUTO, "messagebox", SimpleNamespace(
            showinfo=rec, showerror=rec, showwarning=rec))
        return SimpleNamespace(sup=sup, xml=str(xml), boxes=boxes,
                               refreshes=refreshes, camauto=CAMAUTO)

    def test_plan_new_type_and_existing_type(self, camauto):
        """RW2 (process RAW) -> neuer Typ RAW; PNG (process JPEG) ->
        Einsortierung in den existierenden Typ JPEG (subdir vorhanden)."""
        sup = camauto.sup
        plan, skipped = sup.camauto_plan(
            "OTHER", [("RW2", "RAW", "RAW"), ("PNG", "PNG", "JPEG")])
        assert skipped == []
        by_suffix = {p["suffix"]: p for p in plan}
        rw2 = by_suffix["RW2"]
        assert rw2["new_type"] is True
        assert rw2["ctype"] == "RAW"
        assert rw2["set_subdir"] is True
        assert rw2["process"] == "RAW"
        png = by_suffix["PNG"]
        assert png["new_type"] is False
        assert png["ctype"] == "JPEG"
        assert png["set_subdir"] is False

    def test_plan_skips_existing_and_duplicates(self, camauto):
        """JPG existiert bereits; doppeltes Suffix in der Auswahl wird
        nur einmal geplant."""
        sup = camauto.sup
        plan, skipped = sup.camauto_plan(
            "OTHER", [("JPG", "JPEG", "JPEG"), ("RW2", "RAW", "RAW"),
                      ("RW2", "RAW", "RAW")])
        assert skipped == ["JPG"]
        assert [p["suffix"] for p in plan] == ["RW2"]

    # ---------------------------------------------------------- Anlegen
    def test_add_selected_writes_xml(self, camauto):
        """Auswahl {0,1}: RW2 -> neuer Typ RAW (subdir raw), PNG ->
        Typ JPEG. XML enthaelt danach suffix + process_image + subdir."""
        sup = camauto.sup
        sup.lb_messages = FakeListbox(["zeile-0", "zeile-1"])
        sup.lb_messages.selection_set(0)
        sup.lb_messages.selection_set(1)
        sup.lb_messages_suffix = {0: ("RW2", "RAW", "RAW"),
                                  1: ("PNG", "PNG", "JPEG")}
        DX = __import__("dateimeister_config_xml")

        rc = sup.camauto_add_selected()

        assert rc == "break"
        assert camauto.boxes, "Es wurde keine Infobox angezeigt"
        title, msg = camauto.boxes[-1]
        assert title == "Camera entries created"
        assert "new type RAW" in msg

        cams = DX.get_cameras_types_suffixes(camauto.xml)
        assert cams["OTHER"]["RAW"] == ["RW2"]
        assert "PNG" in cams["OTHER"]["JPEG"]
        subdirs = DX.get_subdirs_per_camera(camauto.xml)
        assert subdirs["OTHER"]["RAW"] == "raw"
        proc = DX.get_process_image_per_camera(camauto.xml)
        assert proc["OTHER"]["RAW"]["RW2"] == "RAW"
        assert proc["OTHER"]["JPEG"]["PNG"] == "JPEG"
        # Historie: Snapshot vor (pid 10) + nach (pid 20) der Aenderung
        assert len(sup.reg_snapshots) == 2
        assert camauto.refreshes, "_reg_refresh wurde nicht aufgerufen"

    def test_add_selected_unrecognized_lines(self, camauto):
        """Auswahl ohne zuweisbare Zeilen -> Info, nichts geschrieben."""
        sup = camauto.sup
        sup.lb_messages = FakeListbox(["irgendeine meldung"])
        sup.lb_messages.selection_set(0)
        sup.lb_messages_suffix = {}
        DX = __import__("dateimeister_config_xml")
        before = DX.get_cameras_types_suffixes(camauto.xml)

        rc = sup.camauto_add_selected()

        assert rc == "break"
        assert camauto.boxes[-1][0] == "Add to camera"
        assert DX.get_cameras_types_suffixes(camauto.xml) == before
        assert camauto.refreshes == []

    def test_add_skips_existing_suffix(self, camauto):
        """Zweiter Lauf mit demselben Suffix: 'Nothing to add', XML
        unveraendert, keine neue Historie."""
        sup = camauto.sup
        sup.lb_messages = FakeListbox(["zeile-0"])
        sup.lb_messages.selection_set(0)
        sup.lb_messages_suffix = {0: ("RW2", "RAW", "RAW")}
        DX = __import__("dateimeister_config_xml")

        sup.camauto_add_selected()            # erster Lauf: legt an
        after_first = DX.get_cameras_types_suffixes(camauto.xml)
        n_snapshots = len(sup.reg_snapshots)
        assert n_snapshots == 2

        sup.camauto_add_selected()            # zweiter Lauf: skipped
        assert camauto.boxes[-1][0] == "Add to camera"
        assert "Nothing to add" in camauto.boxes[-1][1]
        assert DX.get_cameras_types_suffixes(camauto.xml) == after_first
        assert len(sup.reg_snapshots) == n_snapshots

    # ------------------------------------------------------ Undo / Redo
    def test_undo_redo_roundtrip(self, camauto):
        """Anlegen -> Undo: XML exakt wie vorher. -> Redo: Eintraege
        wieder da. Geprueft gegen die echte XML, nicht gegen Stubs."""
        sup = camauto.sup
        DX = __import__("dateimeister_config_xml")
        before = open(camauto.xml, "rb").read()

        sup.lb_messages = FakeListbox(["zeile-0"])
        sup.lb_messages.selection_set(0)
        sup.lb_messages_suffix = {0: ("RW2", "RAW", "RAW")}
        sup.camauto_add_selected()
        cams_after = DX.get_cameras_types_suffixes(camauto.xml)
        assert cams_after["OTHER"]["RAW"] == ["RW2"]

        rc = sup.camauto_undo()
        assert rc == "break"
        assert open(camauto.xml, "rb").read() == before
        assert "RAW" not in DX.get_cameras_types_suffixes(camauto.xml)["OTHER"]

        rc = sup.camauto_redo()
        assert rc == "break"
        assert DX.get_cameras_types_suffixes(
            camauto.xml)["OTHER"]["RAW"] == ["RW2"]

    def test_undo_twice_reports_nothing_left(self, camauto):
        """Zweites Undo: Historie leer -> Info, XML bleibt im
        Ausgangszustand."""
        sup = camauto.sup
        DX = __import__("dateimeister_config_xml")
        before = open(camauto.xml, "rb").read()
        sup.lb_messages = FakeListbox(["zeile-0"])
        sup.lb_messages.selection_set(0)
        sup.lb_messages_suffix = {0: ("RW2", "RAW", "RAW")}
        sup.camauto_add_selected()

        assert sup.camauto_undo() == "break"
        assert sup.camauto_undo() == "break"
        assert camauto.boxes[-1][0] == "UNDO"
        assert open(camauto.xml, "rb").read() == before

    def test_snapshot_before_captures_external_change(self, camauto):
        """Zwischen zwei Auto-Creates fuehrt jemand (z. B. Kamera-Dialog)
        ein DX-Direct-Edit durch. _reg_snapshot_before muss den
        GEANDERTEN Zustand historisieren, damit Undo der zweiten Aktion
        den Fremd-Edit erhaelt (dokumentiertes Verhalten)."""
        sup = camauto.sup
        DX = __import__("dateimeister_config_xml")
        sup.lb_messages = FakeListbox(["zeile-0", "zeile-1"])
        sup.lb_messages_suffix = {0: ("RW2", "RAW", "RAW"),
                                  1: ("RAF", "RAW", "RAW")}

        # 1. Auto-Create: RW2
        sup.lb_messages.selection_set(0)
        sup.camauto_add_selected()
        # 2. Fremd-Edit direkt in der XML (wie Kamera-Dialog)
        ts = "20261208-11:00:00"
        DX.new_camera_type_suffix(camauto.xml, "OTHER", "RAW", "DNG", ts)
        # 3. Auto-Create: RAF
        sup.lb_messages.selection_set(1)
        sup.camauto_add_selected()

        cams = DX.get_cameras_types_suffixes(camauto.xml)
        assert set(cams["OTHER"]["RAW"]) == {"RW2", "DNG", "RAF"}

        # Undo der zweiten Aktion: DNG (Fremd-Edit) muss bleiben
        sup.camauto_undo()
        cams = DX.get_cameras_types_suffixes(camauto.xml)
        assert set(cams["OTHER"]["RAW"]) == {"RW2", "DNG"}

        # Undo der ersten Aktion: zurueck zum Ausgangszustand
        sup.camauto_undo()
        cams = DX.get_cameras_types_suffixes(camauto.xml)
        assert "RAW" not in cams["OTHER"]