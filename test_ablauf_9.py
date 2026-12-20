# -*- coding: utf-8 -*-
"""
Ablauftest 9: Diatisch-Ablauf auf dem Hauptfenster.

menu_diatisch() sammelt die nicht ausgeschlossenen JPEG-Thumbnails,
oeffnet das Diatisch-Fenster (DIAT.Diatisch) und meldet per messagebox,
wenn nichts anzeigbar ist. diatisch_callback() uebernimmt danach die
Diatisch-Kamera und generiert neu. write_config()/generate_from_config()
transportieren die Diatisch-Dateiliste als <diatisch_list>.

    1. Generate with camera OTHER (type JPEG)
    2. Exclude all -> menu_diatisch meldet 'no images available'
    3. Include all + Fake-Diatisch: menu_diatisch uebergibt genau die
       INCLUDED JPEG-Quellen; diatisch_callback wechselt auf die
       Diatisch-Kamera und generiert neu
    4. diatisch_list-Roundtrip: Liste speichern -> Config-XML enthaelt
       <diatisch_list>, generate_from_config stellt die Liste wieder her

Prerequisites:
    * Windows (same journey convention as test_ablauf_3..8)
    * regtest-images/ is only read; journey_dirs builds a deterministic
      duplicate-bearing indir in the sandbox
    * journey_app / journey_dirs from conftest.py point ini, outdir and
      datadir into the sandbox
    * messagebox.askokcancel is NOT stubbed by the autouse mock in
      conftest.py - the config roundtrip patches it explicitly
"""

import os
import sys
import xml.etree.ElementTree as ET

import pytest

import tools


# Only the real type selection, no render/forced dialog. JPEG alone keeps
# runtime small and yields duplicates in the sandbox indir.
JOURNEY_TYPES = ("JPEG",)


pytestmark = [
    pytest.mark.skipif(
        sys.platform != "win32",
        reason="journey convention: Dateimeister main window on Windows",
    ),
    # Catch exceptions in after()-callbacks instead of only writing them
    # to stderr - otherwise a broken step stays unnoticed.
    pytest.mark.usefixtures("tk_errors"),
]


def _cfg_path(journey_dirs, name):
    """Sandbox path for a config xml file (directory is created)."""
    path = os.path.join(journey_dirs["datadir"], "daten", "config", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def _kinds(calls):
    """Kinds of recorded messagebox calls."""
    return [kind for kind, _args, _kwargs in calls]


def _mock_dialogs(monkeypatch, open_path=None):
    """Patch askopenfilename (app's fd module) and the askokcancel
    confirmation (not stubbed by conftest's autouse mock)."""
    import tkinter.messagebox as mb
    import Dateimeister_support as DS

    monkeypatch.setattr(mb, "askokcancel", lambda *a, **k: True)
    if open_path is not None:
        monkeypatch.setattr(DS.fd, "askopenfilename",
                            lambda *a, **k: open_path)


class _FakeDiatisch:
    """Minimaler Ersatz fuer DIAT.Diatisch: merkt sich die Aufrufargumente."""

    instances = []

    def __init__(self, debug, parent, list_diatisch, list_result, callback):
        self.debug = debug
        self.parent = parent
        self.list_diatisch = list(list_diatisch)
        self.list_result = list_result
        self.callback = callback
        _FakeDiatisch.instances.append(self)


def test_journey_diatisch_menu_and_callback(
        journey_app, journey_dirs, journey_setup, monkeypatch,
        silence_messageboxes):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Alles ausschliessen -> menu_diatisch meldet per Info, dass keine
       Bilder fuer Diatisch verfuegbar sind; kein Fenster entsteht.
    3. Alles wieder einschliessen, Fake-Diatisch einsetzen:
       menu_diatisch uebergibt alle JPEG-Quellen, setzt
       Globals.list_result_diatisch und oeffnet das (Fake-)Fenster.
    4. diatisch_callback: Kamera wird die Diatisch-Kamera, neuer
       Generate entsteht, win_diatisch ist wieder None.
    """
    import Dateimeister_support as DS

    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype == "JPEG", (
        "Unexpected imagetype after generate: %r" % (imagetype,)
    )
    thumbs = tools.Globals.thumbnails[imagetype]
    assert thumbs, "Generate produced no thumbnails"
    all_sources = {t.getFile() for t in thumbs}

    _FakeDiatisch.instances = []

    try:
        # --- 1. Everything excluded -> info, no window -------------------
        app.button_exclude_all()
        assert all(t.getState() == tools.EXCLUDE for t in thumbs)

        marker = len(silence_messageboxes)
        app.menu_diatisch()
        new_calls = silence_messageboxes[marker:]
        assert any(k == "info" for k in _kinds(new_calls)), (
            "All excluded should report per info messagebox: %r" % (new_calls,)
        )
        assert app.win_diatisch is None, (
            "No Diatisch window should be opened when nothing is included"
        )

        # --- 2. Everything included + fake Diatisch window ---------------
        app.button_include_all()
        assert all(t.getState() == tools.INCLUDE for t in thumbs)

        monkeypatch.setattr(DS.DIAT, "Diatisch", _FakeDiatisch)
        app.menu_diatisch()

        assert len(_FakeDiatisch.instances) == 1, (
            "menu_diatisch should open exactly one Diatisch window"
        )
        fake = _FakeDiatisch.instances[0]
        assert app.win_diatisch is fake, (
            "app.win_diatisch should reference the opened Diatisch window"
        )
        assert set(fake.list_diatisch) == all_sources, (
            "Diatisch should receive exactly the INCLUDE JPEG sources: %r"
            % (sorted(fake.list_diatisch),)
        )
        assert tools.Globals.list_result_diatisch == [], (
            "menu_diatisch should reset Globals.list_result_diatisch"
        )
        assert fake.callback == app.diatisch_callback

        # --- 3. Callback switches to the Diatisch camera -----------------
        tools.Globals.list_result_diatisch = []
        app.diatisch_callback()
        app.root.update_idletasks()

        assert app.o_camera.get().upper() == \
            app.diatisch_camera_name.upper(), (
                "Callback should select the Diatisch camera: %r vs %r"
                % (app.o_camera.get(), app.diatisch_camera_name)
            )
        sel = app.lb_camera.curselection()
        assert sel, "lb_camera should have a selected entry"
        assert app.lb_camera.get(sel[0]).upper() == \
            app.diatisch_camera_name.upper(), (
                "lb_camera selection should be the Diatisch camera"
            )
        assert tools.Globals.generated, (
            "Callback should have regenerated the display"
        )
        assert tools.Globals.imagetype == "JPEG", (
            "Unexpected imagetype after Diatisch generate: %r"
            % (tools.Globals.imagetype,)
        )
        assert tools.Globals.thumbnails.get("JPEG"), (
            "Diatisch callback produced no thumbnails"
        )
        assert app.win_diatisch is None, (
            "Callback should clear win_diatisch"
        )
        assert _kinds(silence_messageboxes)[:0] == []  # no-op, keeps fixture used
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass


def test_journey_diatisch_list_config_roundtrip(
        journey_app, journey_dirs, journey_setup, monkeypatch,
        silence_messageboxes):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Globals.list_result_diatisch mit einer JPEG-Quelle fuellen,
       Config speichern -> Config-XML enthaelt <diatisch_list>.
    3. Liste leeren, generate_from_config mit der Config ->
       Globals.list_result_diatisch ist wieder gesetzt und eine Anzeige
       wurde erzeugt.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype == "JPEG", (
        "Unexpected imagetype after generate: %r" % (imagetype,)
    )
    thumbs = tools.Globals.thumbnails[imagetype]
    assert thumbs, "Generate produced no thumbnails"
    jpeg_src = thumbs[0].getFile()

    try:
        # --- 1. Save config with a non-empty diatisch list ---------------
        tools.Globals.list_result_diatisch = [jpeg_src]
        cfg_path = _cfg_path(journey_dirs, "test_ablauf_9_cfg.xml")
        app.config_file = cfg_path
        app.save_config()
        assert os.path.isfile(cfg_path), "Config file was not written: %s" % (
            cfg_path,
        )

        root = ET.parse(cfg_path).getroot()
        saved_files = [f.text for f in root.findall("diatisch_list/file")
                       if f.text]
        assert saved_files == [jpeg_src], (
            "Config xml should contain the diatisch list: %r"
            % (saved_files,)
        )

        # --- 2. Clear list, restore via generate_from_config -------------
        tools.Globals.list_result_diatisch = []
        _mock_dialogs(monkeypatch, open_path=cfg_path)
        marker = len(silence_messageboxes)
        app.generate_from_config()
        app.root.update_idletasks()
        new_calls = silence_messageboxes[marker:]

        assert not any(k == "error" for k in _kinds(new_calls)), (
            "generate_from_config reported an error: %r" % (new_calls,)
        )
        assert tools.Globals.list_result_diatisch == [jpeg_src], (
            "diatisch list not restored from config: %r"
            % (tools.Globals.list_result_diatisch,)
        )
        assert tools.Globals.generated, (
            "generate_from_config did not generate a display"
        )
        assert tools.Globals.imagetype == "JPEG", (
            "Unexpected imagetype after restore: %r"
            % (tools.Globals.imagetype,)
        )
        assert tools.Globals.thumbnails.get("JPEG"), (
            "generate_from_config produced no thumbnails"
        )
    finally:
        tools.Globals.list_result_diatisch = []
        try:
            app.close_child_windows()
        except Exception:
            pass
