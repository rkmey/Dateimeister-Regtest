# -*- coding: utf-8 -*-
"""
Ablauftest 5: Config round-trip on the main window.

While test_ablauf_1..4 cover generate, duplicates, copy/delete and the
undo/redo history, this test covers the config functions that had no
journey coverage at all:

    1. Generate -> exclude a source -> save config (write_config +
       update_config_xml) -> change controls/states -> generate from
       config restores the complete environment and the include/exclude
       states
    2. apply_config restores include/exclude on the current display
       without touching the controls
    3. Error paths: apply_config without file/display, old config format,
       preflight failure (unknown camera)

Prerequisites:
    * Windows (same journey convention as test_ablauf_3/4)
    * regtest-images/ is only read; journey_dirs builds a deterministic
      duplicate-bearing indir in the sandbox
    * journey_app / journey_dirs from conftest.py point ini, outdir and
      datadir into the sandbox
    * messagebox.askokcancel is NOT stubbed by the autouse mock in
      conftest.py - the tests patch it explicitly because
      generate_from_config asks before discarding a display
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


def _button_state(widget):
    """Comparable button state ('normal' / 'disabled')."""
    return str(widget.cget("state"))


def _thumb_state(imagetype, src):
    """Current thumbnail state of one source file."""
    return tools.Globals.dict_thumbnails[imagetype][src].getState()


def _norm_path(path):
    """Comparable form of a path (case-insensitive, slash-insensitive)."""
    return os.path.normcase(os.path.normpath(path))


def _cfg_path(journey_dirs, name):
    """Sandbox path for a config xml file (directory is created)."""
    path = os.path.join(journey_dirs["datadir"], "daten", "config", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def _cfg_states(cfg_path):
    """Map image path -> saved state int from a config xml."""
    root = ET.parse(cfg_path).getroot()
    result = {}
    for th in root.findall("thumbnail"):
        img = th.find("image")
        st = th.find("state")
        if img is not None and img.text and st is not None:
            result[img.text] = int(st.text)
    return result


def _new_calls(calls, marker):
    """Messagebox calls recorded after marker."""
    return calls[marker:]


def _kinds(calls):
    """Kinds of recorded messagebox calls."""
    return [kind for kind, _args, _kwargs in calls]


def _patch_dialogs(monkeypatch, open_path=None):
    """Patch filedialog.askopenfilename (app's fd module) and the
    askokcancel confirmation (not stubbed by conftest's autouse mock)."""
    import tkinter.messagebox as mb
    import Dateimeister_support as DS

    monkeypatch.setattr(mb, "askokcancel", lambda *a, **k: True)
    if open_path is not None:
        monkeypatch.setattr(DS.fd, "askopenfilename",
                            lambda *a, **k: open_path)


def test_journey_save_config_then_generate_from_config_restores_environment(
        journey_app, journey_dirs, journey_setup, monkeypatch,
        silence_messageboxes):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Eine Quelle ausschliessen, 'num' einschalten, Config speichern.
    3. Zustaende und Controls aendern (include all, andere Sortierung,
       addrelpath an).
    4. 'Generate from config': Kamera, Typen, Controls und die
       Include/Exclude-Zustaende sind wieder wie in der Config, ohne
       Warnung.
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
    assert len(thumbs) >= 1, "Generate produced no thumbnails"

    sources = [t.getFile() for t in thumbs]
    excluded_src = sources[0]
    other_src = sources[1] if len(sources) > 1 else None

    try:
        # --- 1. Exclude one source, set a distinctive control, save -----
        app.selection_apply({excluded_src}, excluded_src, None)
        app.exclude_selected()
        assert _thumb_state(imagetype, excluded_src) == tools.EXCLUDE

        app.cb_num_var.set(1)

        cfg_path = _cfg_path(journey_dirs, "test_ablauf_5_cfg.xml")
        app.config_file = cfg_path
        app.save_config()

        assert os.path.isfile(cfg_path), "Config file was not written: %s" % (
            cfg_path,
        )
        saved_states = _cfg_states(cfg_path)
        assert saved_states.get(excluded_src) == tools.EXCLUDE, (
            "Excluded source not saved as EXCLUDE: %r" % (saved_states,)
        )
        if other_src is not None:
            assert saved_states.get(other_src) == tools.INCLUDE, (
                "Included source not saved as INCLUDE: %r" % (saved_states,)
            )

        # --- 2. Change live state and controls ---------------------------
        app.button_include_all()
        assert all(t.getState() == tools.INCLUDE for t in thumbs), (
            "include all did not reset the display states"
        )
        app.cb_num_var.set(0)
        app.cb_addrelpath_var.set(1)
        app.rbvalue.set("2")
        app.state_gen_required()

        # --- 3. Generate from config -------------------------------------
        _patch_dialogs(monkeypatch, open_path=cfg_path)
        calls_before = len(silence_messageboxes)
        app.generate_from_config()
        new_calls = _new_calls(silence_messageboxes, calls_before)

        assert not any(k in ("warning", "error") for k in _kinds(new_calls)), (
            "generate_from_config reported a problem: %r" % (new_calls,)
        )
        assert tools.Globals.generated, (
            "generate_from_config did not generate a display"
        )
        assert tools.Globals.imagetype == "JPEG", (
            "Restored imagetype wrong: %r" % (tools.Globals.imagetype,)
        )

        # Controls restored from the saved config
        assert app.o_camera.get() == "OTHER", (
            "Camera not restored: %r" % (app.o_camera.get(),)
        )
        assert list(tools.Globals.imagetypes_selected) == ["JPEG"], (
            "Types not restored: %r" % (tools.Globals.imagetypes_selected,)
        )
        assert app.cb_num_var.get() == 1, (
            "cb_num not restored: %r" % (app.cb_num_var.get(),)
        )
        assert app.cb_addrelpath_var.get() == 0, (
            "cb_addrelpath not restored: %r" % (app.cb_addrelpath_var.get(),)
        )
        assert app.rbvalue.get() == "1", (
            "Sort radio not restored: %r" % (app.rbvalue.get(),)
        )
        # The app writes the labels with forward slashes (true_case_path),
        # so compare normalized paths.
        assert _norm_path(app.label_indir.cget("text")) == \
            _norm_path(journey_dirs["indir"]), (
                "indir label not restored: %r"
                % (app.label_indir.cget("text"),)
            )
        assert _norm_path(app.label_outdir.cget("text")) == \
            _norm_path(journey_dirs["outdir"]), (
                "outdir label not restored: %r"
                % (app.label_outdir.cget("text"),)
            )

        # Include/exclude states restored from the saved config
        assert _thumb_state(imagetype, excluded_src) == tools.EXCLUDE, (
            "Excluded source state not restored"
        )
        if other_src is not None:
            assert _thumb_state(imagetype, other_src) == tools.INCLUDE, (
                "Included source state not restored"
            )
        assert app.config_file == cfg_path, (
            "config_file not restored: %r" % (app.config_file,)
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass


def test_journey_apply_config_restores_states_on_current_display(
        journey_app, journey_dirs, journey_setup, monkeypatch,
        silence_messageboxes):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Eine Quelle ausschliessen und die Config speichern.
    3. Anzeige auf 'include all' aendern.
    4. 'Apply config': nur die Include/Exclude-Zustaende werden
       wiederhergestellt, die Controls bleiben unveraendert.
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
    assert len(thumbs) >= 1, "Generate produced no thumbnails"

    sources = [t.getFile() for t in thumbs]
    excluded_src = sources[0]
    other_src = sources[1] if len(sources) > 1 else None

    try:
        # --- 1. Exclude one source and save the config -------------------
        app.selection_apply({excluded_src}, excluded_src, None)
        app.exclude_selected()
        assert _thumb_state(imagetype, excluded_src) == tools.EXCLUDE

        cfg_path = _cfg_path(journey_dirs, "test_ablauf_5_apply_cfg.xml")
        app.config_file = cfg_path
        app.save_config()
        assert os.path.isfile(cfg_path), "Config file was not written: %s" % (
            cfg_path,
        )

        # --- 2. Change only the display state ---------------------------
        controls_before = {
            "camera": app.o_camera.get(),
            "cb_num": app.cb_num_var.get(),
            "cb_addrelpath": app.cb_addrelpath_var.get(),
            "rbg": app.rbg.get(),
            "rbvalue": app.rbvalue.get(),
        }
        app.button_include_all()
        assert all(t.getState() == tools.INCLUDE for t in thumbs), (
            "include all did not reset the display states"
        )

        # --- 3. Apply config --------------------------------------------
        calls_before = len(silence_messageboxes)
        app.apply_config()
        new_calls = _new_calls(silence_messageboxes, calls_before)

        assert not any(k in ("warning", "error") for k in _kinds(new_calls)), (
            "apply_config reported a problem: %r" % (new_calls,)
        )
        assert _thumb_state(imagetype, excluded_src) == tools.EXCLUDE, (
            "apply_config did not restore the excluded source"
        )
        if other_src is not None:
            assert _thumb_state(imagetype, other_src) == tools.INCLUDE, (
                "apply_config did not restore the included source"
            )

        # Controls must be untouched by apply_config
        assert app.o_camera.get() == controls_before["camera"], (
            "apply_config changed the camera"
        )
        assert app.cb_num_var.get() == controls_before["cb_num"], (
            "apply_config changed cb_num"
        )
        assert app.cb_addrelpath_var.get() == controls_before["cb_addrelpath"], (
            "apply_config changed cb_addrelpath"
        )
        assert app.rbg.get() == controls_before["rbg"], (
            "apply_config changed the sort group radio"
        )
        assert app.rbvalue.get() == controls_before["rbvalue"], (
            "apply_config changed the sort radio"
        )

        # apply_config historizes the applied state
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled after apply_config historized"
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass


def _old_format_cfg(path):
    """Write a config xml in the old format (no settings attributes)."""
    with open(path, "w", encoding="iso-8859-1") as f:
        f.write('<?xml version="1.0" encoding="iso-8859-1"?>\n')
        f.write('<thumbnails time="20260101-00:00:00" indir="C:/nonexistent">\n')
        f.write("</thumbnails>\n")


def _broken_camera_cfg(src_path, dst_path):
    """Copy a valid config xml and replace its camera by an unknown one."""
    tree = ET.parse(src_path)
    root = tree.getroot()
    root.set("camera", "NOSUCHCAMERA")
    tree.write(dst_path, encoding="iso-8859-1", xml_declaration=True)


def test_journey_config_error_paths(
        journey_app, journey_dirs, journey_setup, monkeypatch,
        silence_messageboxes):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate, Config speichern.
    2. apply_config mit fehlender Datei -> Fehlermeldung.
    3. apply_config ohne Anzeige (nach state_gen_required) -> Fehlermeldung.
    4. generate_from_config mit alter Config (ohne Settings) -> Fehlermeldung.
    5. generate_from_config mit unbekannter Kamera (Preflight) ->
       Fehlermeldung, Controls unveraendert.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype == "JPEG", (
        "Unexpected imagetype after generate: %r" % (imagetype,)
    )
    assert tools.Globals.thumbnails[imagetype], "Generate produced no thumbnails"

    try:
        # Valid reference config for the error paths
        valid_cfg = _cfg_path(journey_dirs, "test_ablauf_5_valid_cfg.xml")
        app.config_file = valid_cfg
        app.save_config()
        assert os.path.isfile(valid_cfg), (
            "Config file was not written: %s" % (valid_cfg,)
        )

        # --- 1. apply_config with a missing config file ------------------
        app.config_file = _cfg_path(journey_dirs, "does_not_exist.xml")
        marker = len(silence_messageboxes)
        app.apply_config()
        new_calls = _new_calls(silence_messageboxes, marker)
        assert any(k == "error" for k in _kinds(new_calls)), (
            "Missing config file should report an error: %r" % (new_calls,)
        )

        # --- 2. apply_config without a display ---------------------------
        app.config_file = valid_cfg
        app.state_gen_required()   # clears display, Globals.generated = False
        marker = len(silence_messageboxes)
        app.apply_config()
        new_calls = _new_calls(silence_messageboxes, marker)
        assert any(k == "error" for k in _kinds(new_calls)), (
            "apply_config without display should report an error: %r"
            % (new_calls,)
        )

        # --- 3. generate_from_config with an old-format config -----------
        old_cfg = _cfg_path(journey_dirs, "test_ablauf_5_old_cfg.xml")
        _old_format_cfg(old_cfg)
        _patch_dialogs(monkeypatch, open_path=old_cfg)
        marker = len(silence_messageboxes)
        app.generate_from_config()
        new_calls = _new_calls(silence_messageboxes, marker)
        assert any(k == "error" for k in _kinds(new_calls)), (
            "Old-format config should report an error: %r" % (new_calls,)
        )

        # --- 4. generate_from_config with unknown camera (preflight) -----
        broken_cfg = _cfg_path(journey_dirs, "test_ablauf_5_broken_cfg.xml")
        _broken_camera_cfg(valid_cfg, broken_cfg)
        _patch_dialogs(monkeypatch, open_path=broken_cfg)
        camera_before = app.o_camera.get()
        cb_num_before = app.cb_num_var.get()
        marker = len(silence_messageboxes)
        app.generate_from_config()
        new_calls = _new_calls(silence_messageboxes, marker)
        assert any(k == "error" for k in _kinds(new_calls)), (
            "Unknown camera should report a preflight error: %r"
            % (new_calls,)
        )
        assert app.o_camera.get() == camera_before, (
            "Preflight failure must not change the camera"
        )
        assert app.cb_num_var.get() == cb_num_before, (
            "Preflight failure must not change the controls"
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass
