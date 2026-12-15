# -*- coding: utf-8 -*-
"""
Ablauftest 2: Generate -> Duplikate im echten Duplicates-Fenster aufloesen
-> Exec -> Wirkung auf der Platte.

Waehrend test_ablauf_1.py nur den Zustand in der App prueft (dict_duplicates,
Button-Zustaende) und test_exec_effects.py nur die cmd-Skripte isoliert,
faehrt dieser Test die ganze Kette, die der User tatsaechlich durchlaeuft:

    1. Generate mit Kamera OTHER (Typ JPEG)
    2. Duplikate vorhanden -> echtes MyDuplicates-Fenster ueber die App
    3. Einen Duplikat-Kandidaten ausschliessen (App-Pfad, nicht Globals)
    4. Exec: write_cmdfile + MyExecWindow.exec_handler (echtes cmd.exe)
    5. Wirkung im Sandbox-outdir gegen die App-Dicts pruefen

Voraussetzungen:
    * Windows (exec_handler fuehrt .cmd-Skripte ueber cmd.exe aus)
    * regtest-images/ ist der Vorrat (indir) und wird nur gelesen
    * journey_app / journey_dirs aus conftest.py biegen ini, outdir und
      datadir in die Sandbox um

Struktur des Vorrats:
    regtest-images/jpeg/ enthaelt ueber die verschachtelten Ordner
    aa/bb/cc/dd mehrere Dateien mit gleichem Namen - genau daraus entstehen
    die Duplikate, die dieser Test aufloest.
"""

import os
import sys

import pytest

import tools

# Nur echte Typ-Auswahl, kein Render-/Forced-Dialog. JPEG allein reicht, um
# Duplikate zu erzeugen und die Laufzeit klein zu halten (Timeout: 60 s).
JOURNEY_TYPES = ("JPEG",)


pytestmark = [
    pytest.mark.skipif(
        sys.platform != "win32",
        reason="exec_handler runs .cmd scripts via cmd.exe",
    ),
    # Faengt Exceptions in after()-Callbacks ab, statt sie nur nach stderr
    # zu schreiben - sonst bleibt ein kaputter Schritt unbemerkt.
    pytest.mark.usefixtures("tk_errors"),
]


def _duplicate_targets(imagetype):
    """Duplikat-Ziele, bei denen mehr als eine Quelldatei existiert."""
    dupl_dict = tools.Globals.dict_duplicates.get(imagetype, {})
    return {
        target: sources
        for target, sources in dupl_dict.items()
        if len(sources) > 1
    }


def _outdir_files(outdir):
    """Alle Dateien unter outdir, rekursiv, case-insensitiv vergleichbar
    (Windows-Dateisysteme sind es auch)."""
    result = set()
    for dirpath, _dirnames, filenames in os.walk(outdir):
        for name in filenames:
            full = os.path.normpath(os.path.join(dirpath, name))
            result.add(os.path.normcase(full))
    return result


def _setup_camera_and_types(app, camera, types):
    """Setzt Kamera und Typ-Auswahl im Main Window, wie es der User
    ueber den Kamera-Dialog tun wuerde.

    Bewusst hier dupliziert statt aus test_ablauf_1 importiert: regtest ist
    ein Paket, pytest importiert die Module also als regtest.test_ablauf_N.
    Ein Top-Level-Import wuerde je nach Aufrufort fehlschlagen oder das
    Modul ein zweites Mal laden.
    """
    app.o_camera.delete(0, "end")
    app.o_camera.insert(0, camera)

    app.dict_cameras, app.dict_subdirs, app.dict_process_image = \
        app.get_camera_xml(camera=camera)

    app.lb_gen.delete(0, "end")
    for t in app.dict_cameras.get(camera, {}):
        app.lb_gen.insert("end", t)
    app.dict_gen_files_keys = list(app.dict_cameras.get(camera, {}))
    for i, t in enumerate(app.dict_gen_files_keys):
        if t in types:
            app.lb_gen.selection_set(i)
    app.imagetypes_click_order = [
        i for i, t in enumerate(app.dict_gen_files_keys) if t in types]


def _setup_camera_and_types_jpeg(app):
    """Setzt Kamera/Typen wie der User ueber den Kamera-Dialog."""
    _setup_camera_and_types(app, camera="OTHER", types=JOURNEY_TYPES)


# ======================================================================
# Der Ablauftest
# ======================================================================

def test_journey_generate_resolve_duplicate_then_exec(journey_app, journey_dirs):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG.
    2. Generate (Dateien aus dem Vorrat regtest-images/).
    3. Duplikate vorhanden -> echtes MyDuplicates-Fenster oeffnen.
    4. Einen Duplikat-Kandidaten ausschliessen.
    5. Exec ausfuehren.
    6. Im Sandbox-outdir muss genau das Ergebnis liegen, das die App selbst
       als Soll-Zustand fuehrt.
    """
    app = journey_app

    # Typ-Auswahl setzen; Globals.imagetype entsteht erst im Generate.
    _setup_camera_and_types_jpeg(app)

    # --- 1. Generate ------------------------------------------------
    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype, "Nach Generate muss eine imagetype gesetzt sein"

    duplicates = _duplicate_targets(imagetype)
    if not duplicates:
        # Der Vorrat ist rechnerabhaengig; ohne Duplikate ist dieser Ablauf
        # nicht pruefbar, aber auch kein Fehler.
        pytest.skip(
            "Vorrat enthaelt keine Duplikate fuer imagetype=%r; "
            "Ablauf nicht testbar." % (imagetype,)
        )

    outdir = journey_dirs["outdir"]
    assert os.path.isdir(outdir), "Sandbox-outdir fehlt: %s" % outdir

    # Ein Duplikat-Ziel, das komplett verworfen wird (alle Quellen raus):
    # nur so ist am Ende auf der Platte eindeutig zu sehen, dass die
    # Entscheidung wirklich angekommen ist.
    target, sources = sorted(duplicates.items())[0]
    before_counts = dict(app.dict_target_count.get(imagetype, {}))
    target_key = app._dup_key(target)
    if target_key not in before_counts:
        # _dup_key ist die Konventions-Stelle; falls der Schluessel anders
        # geschrieben ist, lieber suchen als raten.
        candidates = [
            k for k in before_counts
            if os.path.normcase(k) == os.path.normcase(target)
        ]
        assert len(candidates) == 1, (
            "Kein eindeutiger Schluessel fuer %r in dict_target_count: %r"
            % (target, sorted(before_counts))
        )
        target_key = candidates[0]
    assert before_counts.get(target_key) == len(sources), (
        "dict_target_count[%r]=%r passt nicht zu %d Quelle(n) in "
        "dict_duplicates" % (target_key, before_counts.get(target_key),
                             len(sources))
    )

    try:
        # --- 2. Echtes Duplicates-Fenster der App -------------------
        # Der Handler haengt als command am Button-Widget (gleichnamige
        # Instanzvariable verdeckt die Methode) - invoke() ist der Klick.
        app.button_duplicates.invoke()
        win_dupl = app.win_duplicates
        assert win_dupl is not None, "button_duplicates hat kein Fenster gebaut"
        assert win_dupl.lb_duplicates.size() >= 1, (
            "Duplicates-Fenster zeigt keine Duplikat-Ziele an"
        )

        # --- 3. Duplikat ueber den App-Pfad aufloesen ---------------
        thumbs = tools.Globals.dict_thumbnails[imagetype]
        total_sources = len(app.dict_source_target[imagetype])
        for src in sources:
            thumb = thumbs[src]
            assert thumb.getState() == tools.INCLUDE, (
                "Quelle %s sollte vor dem Ausschluss INCLUDE sein" % src
            )
            # Auswahl setzen wie ein Klick im Galerie-Canvas, dann den
            # echten Button-Handler rufen - nicht Globals direkt verbiegen.
            app.selection_apply({src}, src, None)
            app.exclude_selected()

        states = [thumbs[src].getState() for src in sources]
        assert states == [tools.EXCLUDE] * len(sources), (
            "Ausschluss kam nicht an: %r" % (states,)
        )

        # --- 4. Exec ------------------------------------------------
        app.button_exec_pressed()
        win_exec = app.win_exec
        assert win_exec is not None, "button_exec_pressed hat kein Fenster gebaut"

        after_counts = win_exec.get_copy_targets(imagetype)
        assert after_counts.get(target_key, 0) == 0, (
            "Ausgeschlossenes Ziel %s hat noch %r Quelle(n)"
            % (target, after_counts.get(target_key))
        )
        # Alle anderen Ziele muessen unberuehrt bleiben
        for key, n in before_counts.items():
            if key == target_key:
                continue
            assert after_counts.get(key) == n, (
                "Ziel %s hat sich durch den Ausschluss geaendert: %r -> %r"
                % (key, n, after_counts.get(key))
            )

        # write_cmdfile zaehlt die nicht ausgeschlossenen Quellen mit
        assert tools.Globals.files_for_exec == total_sources - len(sources), (
            "Globals.files_for_exec=%r, erwartet %d"
            % (tools.Globals.files_for_exec, total_sources - len(sources))
        )

        # Das Copy-Skript muss die verworfenen Quellen auskommentiert haben,
        # sonst wuerde cmd.exe sie trotzdem kopieren.
        copy_cmd = app.dict_gen_files[imagetype]
        uncomment = tools.Globals.uncomment
        with open(copy_cmd, encoding=tools.CMD_FILE_ENCODING,
                  errors="replace") as f:
            cmd_lines = f.readlines()
        for src in sources:
            hits = [line for line in cmd_lines if src in line]
            assert hits, (
                "Quelle %s kommt im Copy-Skript nicht vor: %s" % (src, copy_cmd)
            )
            assert all(line.strip().startswith(uncomment) for line in hits), (
                "Ausgeschlossene Quelle %s ist nicht auskommentiert: %r"
                % (src, hits[0].strip())
            )

        # --- 5. Wirkung auf der Platte -------------------------------
        win_exec.exec_handler()

        expected = {
            os.path.normcase(os.path.normpath(t))
            for t, n in after_counts.items()
            if n > 0
        }
        actual = _outdir_files(outdir)

        assert os.path.normcase(os.path.normpath(target)) not in actual, (
            "Ausgeschlossenes Ziel liegt trotzdem im outdir: %s" % target
        )
        assert actual == expected, (
            "outdir weicht vom Soll-Zustand der App ab.\n"
            "unerwartet: %r\nfehlend:    %r"
            % (sorted(actual - expected), sorted(expected - actual))
        )
    finally:
        # Offene Toplevel-Fenster wuerden den Teardown-Hook warnen lassen.
        try:
            app.close_child_windows()
        except Exception:
            pass
