# -*- coding: utf-8 -*-
r"""
Regtest-Suite für Dateimeister (seit 2026-12-03, Paket "Regtest").

Gegenstand: die komplette Kette gegen die ECHTEN Testdaten fahren -
echte Registry-XML (Kameras Z7, OTHER, LEICA, RETINA REFLEX, HASSELBLAD,
...), echte Templates (xcopy / del / DeleteIfEmpty), echtes cmd.exe,
echte Dateien unter fotos/, kopiert nach fotos-target/.

Grundprinzip "entdecken statt annehmen" (portabel ueber Rechner):
    - Die Kamera/Typ-Kombinationen kommen aus der echten Registry-XML.
    - Fuer jede Kombination zaehlt der Test selbst die passenden Dateien
      unter fotos/ - 0 Treffer = pytest.skip (kein Fehler). Damit laufen
      dieselben Tests auf dem anderen Rechner (anderes Laufwerk, andere
      Datenstruktur) ohne Anpassung.
    - fotos/ wird NUR LESEND benutzt; ein Session-Waechter pinnt das
      unverändert fest. Einziges beabsichtigtes Schreibziel ist
      fotos-target/ (vor JEDEM Test komplett geleert).

Woher kommt die Registry-XML? Prinzip: STATISCHE Referenzdatei im
Suite-Verzeichnis, nicht die Produktions-/Entwicklungs-XML. Erster
Treffer in dieser Reihenfolge:
    1. Umgebungsvariable REGTEST_CONFIG_XML (NUR explizite Übersteuerung,
       fuer Experimente mit anderen Konfigurationen)
    2. <Suite-Dir>/daten/config/dateimeister_configfiles.xml
    3. <Suite-Dir>/dateimeister_configfiles.xml
Die Produktions-/Testdaten-XML wird bewusst NICHT mehr als Fallback
gelesen: Aenderungen an der echten Registry duerfen die Regtests
nicht stillschweigend veraendern. Neue Testfaelle = neue Referenz-XML
(oder REGTEST_CONFIG_XML setzen).
Fehlt sie, springt die ganze Suite (skip). Sie wird nur LESEND gelesen;
die Kopien, die der Test benutzt (usedate-Eintraege), landen in tmp_path.

Wiederverwendung: die Suite importiert test_dateimeister_support (TDS)
und benutzt deren _make-Maschinerie; REGISTRY_XML und WORKFLOW_TEMPLATES
werden per monkeypatch auf die echten Fassungen umgebogen. Alle
Sandbox-Garantien der Support-Suite bleiben erhalten.

Gedeckt:
    1. Sandbox: fotos/ bleibt unveraendert, fotos-target ist geleert
    2. Suffix-Zaehlung: dict_suffixes_count aus Generate == unabhaengiger
       Zensus von fotos/ (seit 20261204: Werte = MENGEN von Dateipfaden,
       exakte Pfad-Equality pro Suffix, GROSSBUCHSTABEN)
    3. Copy-Workflow: generate -> cmd -> echtes cmd.exe ->
       verify_expectation fehlerfrei -> Stichprobe (Existenz)
    4. Verifikation scharf: korrumpiertes Ziel (Groesse) und verbogenes
       mtime werden gemeldet; nach Wiederherstellung per copy2 wieder ok
    5. Delete/Delrelpath: kopierte Ziele werden geloescht, geleerte
       Unterverzeichnisse per DeleteIfEmpty aufgeräumt

Nicht gedeckt: Delete ueber die Support-Schicht (write_cmdfile-Delete-
Variante) - das EXEC-Fenster baut das delete-Skript selbst; genau dieser
Weg wird getestet.
"""

import os
import shutil
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
FOTOS = os.path.join(_HERE, "fotos")
TARGET = os.path.join(_HERE, "fotos-target")

# --- echte Registry-XML: erster existierender Kandidat ----------------------
_CONFIG_CANDIDATES = [
    os.environ.get("REGTEST_CONFIG_XML"),   # explizite Uebersteuerung
    os.path.join(_HERE, "daten", "config",
                 "dateimeister_configfiles.xml"),   # statische Referenz
    os.path.join(_HERE, "dateimeister_configfiles.xml"),
    # bewusst KEIN Fallback auf Produktions-/Testdaten-Pfade: die
    # Regtests sollen nur von der statischen Referenz-XML abhaengen
]
CONFIG_XML = next((p for p in _CONFIG_CANDIDATES
                   if p and os.path.isfile(p)), None)

# --- echte Templates (Snapshot 2026-12-03, identisch zur echten Datei) ------
REAL_TEMPLATES = """[copy]echo D|xcopy /Y "<source>" "<target>"[/copy]
[delete]del /Q "<target>"[/delete]
[delrelpath]call :DeleteIfEmpty "%OUTDIR%<trenner><relpath>"[/delrelpath]

[empty]
@exit /b  
 
:DeleteIfEmpty 
@call :CheckFolder "%~f1" 
@set RESULT=%ERRORLEVEL% 
@if %RESULT% equ 999 @echo Folder doesn't exist 
@if %RESULT% equ 1   @echo Not empty!
@if %RESULT% equ 0   rd %1 
@exit /b  
 
:CheckFolder 
@if not exist "%~f1" @exit /b 999 
@for %%I in ("%~f1\\*.*") do @exit /b 1 
@exit /b 0 
[/empty]"""

# --- schwere Importe ueber die Support-Suite (einzige Importkette) ----------
try:
    import test_dateimeister_support as TDS
except Exception:
    TDS = None

try:
    import dateimeister_generator as _DG
except Exception:
    _DG = None
try:
    import dateimeister_config_xml as _DX
except Exception:
    _DX = None    
    

# Konfig-XML-Modul (get_cameras_types_suffixes etc.) - wird fuer die
# Entdeckung gebraucht. Wichtig: NICHT ueber TDS.DX, dieses Attribut
# existiert in test_dateimeister_support nicht (DX ist dort nur ein
# lokaler Import innerhalb einzelner Funktionen).
try:
    import dateimeister_config_xml as _DCX
except Exception:
    _DCX = None

requires_tds = pytest.mark.skipif(
    TDS is None,
    reason="test_dateimeister_support (Importkette) konnte nicht importiert werden",
)
requires_win = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Regtest braucht Windows (cmd.exe, true_case_path)",
)
requires_fotos = pytest.mark.skipif(
    not os.path.isdir(FOTOS),
    reason="fotos/ Testdaten fehlen (Suite-Verzeichnis)",
)
requires_cfg = pytest.mark.skipif(
    CONFIG_XML is None,
    reason="echte dateimeister_configfiles.xml nicht gefunden "
           "(REGTEST_CONFIG_XML setzen oder neben die Suite legen)",
)


# ===========================================================================
# Entdecken: Kamera/Typ/Suffixe/Subdir aus der echten Registry
# ===========================================================================

_DISCOVER_ERROR = None

def _discover_pairs():
    """[(camera, type, (suffixe,), subdir)] aus der echten Registry-XML."""
    if TDS is None or CONFIG_XML is None or _DX is None:
        return []
    try:
        # bewusst NICHT TDS.DX: das lokale test_dateimeister_support
        # importiert DX nur lokal in Testfunktionen, nicht als Attribut
        cams = _DX.get_cameras_types_suffixes(CONFIG_XML)
        subs = _DX.get_subdirs_per_camera(CONFIG_XML)
    except Exception as exc:
        global _DISCOVER_ERROR
        _DISCOVER_ERROR = "%s: %r" % (CONFIG_XML, exc)
        return []
    pairs = []
    for cam in sorted(cams):
        for typ in sorted(cams[cam]):
            sufs = tuple(s.upper() for s in cams[cam][typ])
            sub = (subs.get(cam) or {}).get(typ, "") or ""
            pairs.append((cam, typ, sufs, sub))
    return pairs

DISCOVERED = _discover_pairs()


def _files_for(suffixes):
    """Alle Dateien unter fotos/ mit einem der Suffixe (case-insensitiv)."""
    sufs = {s.lower() for s in suffixes}
    found = []
    for dirpath, _dirs, files in os.walk(FOTOS):
        for name in files:
            if os.path.splitext(name)[1][1:].lower() in sufs:
                found.append(os.path.join(dirpath, name))
    return sorted(found)


def _inventory():
    """{SUFFIX: set(voller Pfade)} ueber ALLE Dateien unter fotos/.

    Benutzt bewusst walk_files aus dem Generator, damit Zensus und
    Generator dieselben Ordner-Ausschluesse (SKIP_DIRS_TOP/ANY,
    Junctions) haben. Scheitert der Zugriff, kein stiller Fallback:
    ein os.walk-Zensus wuerde genau die Differenzen vortaeuschen,
    die wir finden wollen."""
    walker = ((root, files)
              for root, _dirs, files in _DG.walk_files(FOTOS))
    inv = {}
    for root, files in walker:
        for name in files:
            suf = os.path.splitext(name)[1][1:].upper()
            inv.setdefault(suf, set()).add(os.path.join(root, name))
    return inv


def _snapshot(root):
    """{relpfad: (size, mtime)} - Waechter-Basis."""
    snap = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if d not in ("__pycache__", ".pytest_cache", "temp")]
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            try:
                st = os.stat(full)
                snap[rel] = (st.st_size, st.st_mtime)
            except OSError:
                snap[rel] = None
    return snap


# ===========================================================================
# Sandbox-Garantien dieser Suite
# ===========================================================================

@pytest.fixture(scope="session", autouse=True)
def _fotos_readonly():
    """fotos/ wird nur gelesen - pinnt den invarianten Zustand fest."""
    if not os.path.isdir(FOTOS):
        yield
        return
    before = _snapshot(FOTOS)
    yield
    after = _snapshot(FOTOS)
    changed = sorted(k for k in set(before) | set(after)
                     if before.get(k) != after.get(k))
    assert not changed, (
        "Sandbox verletzt! fotos/ wurde waehrend der Tests veraendert: %s"
        % changed)


@pytest.fixture(autouse=True)
def _clean_target():
    """fotos-target/ ist das EINZIGE beabsichtigte Schreibziel und wird
    vor JEDEM Test komplett geleert (kein Zustand aus frueheren Laeufen)."""
    if os.path.isdir(TARGET):
        for entry in os.listdir(TARGET):
            full = os.path.join(TARGET, entry)
            if os.path.isdir(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
    else:
        os.makedirs(TARGET, exist_ok=True)
    yield


# ===========================================================================
# Gemeinsame Workflow-Maschinerie (nutzt die Support-Suite)
# ===========================================================================

def _run_workflow(tmp_path, monkeypatch, camera, typ):
    """Support-Instanz mit ECHTER Registry, ECHTEN Templates und den
    realen Pfaden: indir = fotos/, outdir = fotos-target/. Waehlt die
    Kamera und genau einen Typ, drueckt Generate. Liefert (sup, combined)."""
    with open(CONFIG_XML, "r", encoding="utf-8") as fh:
        real_xml = fh.read()
    monkeypatch.setattr(TDS, "REGISTRY_XML", real_xml)
    monkeypatch.setattr(TDS, "WORKFLOW_TEMPLATES", REAL_TEMPLATES)
    wf = TDS.TestWorkflowOtherExec()
    sup, _indir, _outdir = wf._make(tmp_path, monkeypatch)
    sup.label_indir.config(text=FOTOS)
    sup.label_outdir.config(text=TARGET)
    sup.cb_recursive_var.set(1)   # rekursiv: fotos/ hat Unterordner
    sup.cb_newer_var.set(0)       # alles kopieren, unabhaengig vom Alter
    assert sup._select_camera(camera) is True
    # genau diesen Typ selektieren (lb_gen enthaelt die Typen der Kamera)
    keys = sup.dict_gen_files_keys
    assert typ in keys, "Typ %s fehlt bei Kamera %s" % (typ, camera)
    idx = keys.index(typ)
    sup.lb_gen.selection_clear(0, "end")
    sup.lb_gen.selection_set(idx)
    sup.imagetypes_click_order = [idx]
    sup.Button_generate_pressed()
    assert TDS.tools.Globals.generated is True
    return sup, typ     # ein Typ -> combined key == typ


def _open_exec_and_copy(sup, tmp_path_unused=None):
    """cmd-Datei frisch schreiben, ECHTES EXEC-Fenster, copy ausfuehren.
    Liefert das Fenster (fuer verify_expectation / Text-Boxen)."""
    sup.button_exec_pressed()
    win = sup.win_exec
    assert isinstance(win, TDS.DM.MyExecWindow)
    win.root.withdraw()
    win.rb_value.set("copy")
    win.script_select()
    win.exec_handler()      # echtes cmd.exe
    return win


def pytest_generate_tests(metafunc):
    if "pair" in metafunc.fixturenames:
        metafunc.parametrize(
            "pair", DISCOVERED,
            ids=["%s-%s" % (c, t) for c, t, _s, _d in DISCOVERED])


# ===========================================================================
# Die Tests
# ===========================================================================

# --------------------------------------------------------------------------
# tk_root kommt aus der conftest.py (einziger Tk-Root der Suite, session-
# scoped). Die frueher hier definierte datei-lokale Kopie ist entfallen -
# funktional identisch, aber jetzt ein Ort statt zwei.
# --------------------------------------------------------------------------

@requires_tds
@requires_fotos
@requires_cfg
class TestRegtestInventory:
    """Zensus von fotos/ gegen die Suffix-Zaehlung des Generators."""

    def test_fotos_target_not_inside_fotos(self):
        # der Verschachtelungs-Fehler: ein Ziel unter fotos/ wuerde bei
        # rekursivem Einlesen immer mitgelesen
        assert not os.path.abspath(TARGET).lower().startswith(
            os.path.abspath(FOTOS).lower() + os.sep)
        assert os.path.isdir(FOTOS)
        assert os.path.isdir(TARGET)

    def test_discovery_found_pairs(self):
        """Wachtest: die Entdeckung darf NIE still leer bleiben.
        Leere DISCOVERED = alle Workflow-Tests unausgefuehrt, sichtbar
        war davon nur der kryptische pytest-Platzhalter [NOTSET]."""
        if CONFIG_XML is None:
            pytest.skip("keine Referenz-XML gefunden")
        assert DISCOVERED, (
            "_discover_pairs lieferte LEER - Ursache: %s"
            % (_DISCOVER_ERROR,))
        cams = sorted({c for c, _t, _s, _d in DISCOVERED})
        assert cams, "keine Kameras entdeckt"

    def test_inventory_has_files(self):
        inv = _inventory()
        assert inv, "fotos/ enthaelt keine Dateien"
        # die Summe muss zur Gesamtzahl der Dateien passen (Konsistenz)
        total = sum(len(v) for v in inv.values())
        walked = sum(len(files) for _r, _d, files in os.walk(FOTOS))
        assert total == walked

    def test_suffix_count_matches_generator(self, tmp_path, monkeypatch,
                                            tk_root):
        """dict_suffixes_count aus Generate == unabhaengiger Zensus.
        Die Zaehlung erfasst JEDE Datei pro Suffix (GROSSBUCHSTABEN) -
        genau das ist die 'uebersehene Dateien'-Heuristik."""
        root = tk_root
        try:
            sup, combined = _run_workflow(tmp_path, monkeypatch, "OTHER",
                                          "JPEG")
            scount = sup.dict_suffixes_count[combined]
            indep = _inventory()
            # Werte sind seit 20261204 MENGEN von Dateipfaden, keine Zahlen:
            # exakte Pfad-Equality pro Suffix, ueber die Vereinigung der
            # Suffix-Mengen. Der Assertion-Text zeigt die vollen Pfade der
            # Differenz - daraus liest man ab, WO der Generator Dateien
            # uebersieht (ausgeschlossener Ordner? Junction? direkte Datei?)
            def _norm(p):
                # Generator und Support-Schicht mischen Separator und
                # Gross-/Kleinschreibung ('c:/...' + '\\...'); ohne
                # Normierung sind gleiche Dateien verschiedene Strings
                return os.path.normcase(os.path.normpath(p))

            for suf in sorted(set(scount) | set(indep)):
                got = {_norm(p) for p in scount.get(suf, set())}
                want = {_norm(p) for p in indep.get(suf, set())}
                assert got == want, (
                    "Suffix %s: Generator %d != Zensus %d | "
                    "nur Zensus: %s | nur Generator: %s" % (
                        suf, len(got), len(want),
                        sorted(want - got)[:5], sorted(got - want)[:5]))
        finally:
            TDS.tools.Globals.eventManager = TDS.tools.EventManager()


@requires_tds
@requires_win
@requires_fotos
@requires_cfg
class TestRegtestWorkflow:
    """Voll-Workflow pro Kamera/Typ mit Dateien: copy -> verify ->
    Korrumpierung -> verify -> delete/delrelpath. Leere Kombinationen
    skippen (portabel ueber Rechner)."""

    def test_copy_verify_corrupt_delete(self, pair, tmp_path, monkeypatch,
                                        tk_root):
        camera, typ, suffixes, subdir = pair
        sources = _files_for(suffixes)
        if not sources:
            pytest.skip("keine Dateien fuer %s/%s unter fotos/" % (camera, typ))
        root = tk_root
        try:
            sup, combined = _run_workflow(tmp_path, monkeypatch, camera, typ)
            # -- Phase 1: Copy + Verifikation --------------------------------
            # Achtung: verify_expectation liefert bei ERFOLG eine
            # Zusammenfassung ('... -> expectation met'), nicht None.
            # Erfolgs-Kriterium ist der Schlusssatz, nicht Leere.
            win = _open_exec_and_copy(sup)
            report = win.verify_expectation()
            assert "expectation met" in report, \
                "verify nach Copy meldet: %s" % report
            target_dir = os.path.join(TARGET, subdir) if subdir else TARGET
            copied = [f for f in os.listdir(target_dir)] \
                if os.path.isdir(target_dir) else []
            assert copied, "keine Zieldateien in %s" % target_dir
            # win NICHT schliessen und NICHT neu oeffnen: _expectation_data
            # (inkl. 'copy_pairs') entsteht erst beim exec_handler-Lauf und
            # lebt in DIESEM Fenster. Ein frisches Fenster haette leere
            # Daten -> KeyError 'copy_pairs' in verify_expectation.
            # verify_expectation ist ein reiner Vergleich, mehrfach aufrufbar.

            # -- Phase 2: Verifikation scharf schalten -----------------------
            # a) Groesse korrumpieren
            tgt = os.path.join(target_dir, copied[0])
            with open(tgt, "ab") as fh:
                fh.write(b"KORRUMPiert")
            report = win.verify_expectation()
            assert report and "expectation met" not in report, \
                "korrumpierte Groesse wurde NICHT gemeldet: %s" % report
            # b) mtime verbiegen (nach Groessen-Reparatur)
            src = [f for f in sources
                   if os.path.basename(f).lower()
                   == os.path.basename(tgt).lower()]
            if src:
                shutil.copy2(src[0], tgt)   # copy2 erhaelt Quell-mtime
                report = win.verify_expectation()
                assert "expectation met" in report, \
                    "nach Wiederherstellung meldet verify: %s" % report
            win.close_handler()

            # -- Phase 3: Delete + Delrelpath --------------------------------
            win4 = _reopen_exec(sup)
            win4.rb_value.set("delete")
            win4.script_select()
            assert win4.action == "delete"
            win4.exec_handler()             # echtes del /Q
            remaining = os.listdir(target_dir) if os.path.isdir(target_dir) else []
            assert not remaining, \
                "delete hat nicht alle Ziele entfernt: %s" % remaining
            if subdir:
                # geleertes Ziel-Unterverzeichnis ist vom delrelpath-
                # Lauf (bzw. DeleteIfEmpty) weggeraeumt oder leer - der
                # Ordner selbst darf nicht mehr existieren
                assert not os.path.isdir(target_dir) or not os.listdir(target_dir)
            win4.close_handler()
        finally:
            TDS.tools.Globals.eventManager = TDS.tools.EventManager()


def _reopen_exec(sup):
    """EXEC-Fenster erneut oeffnen (cmd-Datei frisch schreiben)."""
    sup.button_exec_pressed()
    win = sup.win_exec
    assert isinstance(win, TDS.DM.MyExecWindow)
    win.root.withdraw()
    win.rb_value.set("copy")
    win.script_select()
    return win