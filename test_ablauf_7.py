# -*- coding: utf-8 -*-
"""
Ablauftest 7: Einzelbild-Toggle ueber Canvas-Event und Kontextmenue auf
dem Hauptfenster.

Waehrend test_ablauf_4.py den Ausschluss ueber die Auswahl-Buttons
(selection_apply + exclude_selected) faehrt, prueft dieser Ablauf die
Einzelbild-Pfade, die der User mit einem Klick auf ein Bild oder ueber
das Kontextmenue ausloest:

    1. Generate with camera OTHER (type JPEG)
    2. canvas_gallery_exclude(event) toggelt genau ein Thumbnail
       (FileStateChanged -> on_file_state_changed -> historize_process)
    3. Undo/Redo stellen den Zustand wieder her
    4. Exec copy: Copy-Skript kommentiert nur die ausgeschlossene Quelle
       aus, outdir entspricht der App-Erwartung
    5. show_context_menu(event): Label wechselt zwischen Exclude/Include,
       canvas_image_exclude() toggelt ueber self.event

Prerequisites:
    * Windows (exec_handler runs .cmd scripts via cmd.exe)
    * regtest-images/ is only read; journey_dirs builds a deterministic
      duplicate-bearing indir in the sandbox
    * journey_app / journey_dirs from conftest.py point ini, outdir and
      datadir into the sandbox
"""

import os
import sys
import types

import pytest

import tools


# Only the real type selection, no render/forced dialog. JPEG alone keeps
# runtime small and yields duplicates in the sandbox indir.
JOURNEY_TYPES = ("JPEG",)


pytestmark = [
    pytest.mark.skipif(
        sys.platform != "win32",
        reason="exec_handler runs .cmd scripts via cmd.exe",
    ),
    # Catch exceptions in after()-callbacks instead of only writing them
    # to stderr - otherwise a broken step stays unnoticed.
    pytest.mark.usefixtures("tk_errors"),
]


def _outdir_files(outdir):
    """All files under outdir, recursive, comparable case-insensitively
    (Windows filesystems are)."""
    result = set()
    for dirpath, _dirnames, filenames in os.walk(outdir):
        for name in filenames:
            full = os.path.normpath(os.path.join(dirpath, name))
            result.add(os.path.normcase(full))
    return result


def _norm_path(path):
    """Comparable form of a path (case-insensitive, normalized)."""
    return os.path.normcase(os.path.normpath(path))


def _expected_targets(win_exec, imagetype):
    """Target paths the app itself expects to be copied
    (non-excluded targets with count > 0)."""
    counts = win_exec.get_copy_targets(imagetype)
    return {_norm_path(t) for t, n in counts.items() if n > 0}


def _run_script(win_exec, kind):
    """Select a script radio button like the user and run exec_handler."""
    win_exec.rb_value.set(kind)
    win_exec.script_select()
    win_exec.exec_handler()


def _button_state(widget):
    """Comparable button state ('normal' / 'disabled')."""
    return str(widget.cget("state"))


def _script_lines(cmd_file):
    """Lines of a generated cmd script."""
    with open(cmd_file, encoding=tools.CMD_FILE_ENCODING,
              errors="replace") as f:
        return f.readlines()


def _is_commented(line):
    """True if the generated cmd line is commented out by the app."""
    return line.lstrip().startswith(tools.Globals.uncomment)


def _event_for_thumbnail(app, thumb, y=10, x_root=0, y_root=0):
    """Synthetic event whose canvas coords hit the middle of thumb."""
    canvas_mid = thumb.getStart() + (thumb.getEnd() - thumb.getStart()) // 2
    x = int(canvas_mid - int(app.canvas_gallery.canvasx(0)))
    event = types.SimpleNamespace(x=x, y=y, x_root=x_root, y_root=y_root)
    # Sanity check: the same lookup the app does must find this thumbnail
    hit, _index = app.get_thumbnail_by_position(
        app.canvas_gallery.canvasx(event.x),
        app.canvas_gallery.canvasy(event.y),
    )
    assert hit is thumb, (
        "Synthetic event does not hit the thumbnail (x=%d, canvas_mid=%d)"
        % (x, canvas_mid)
    )
    return event


def test_journey_canvas_toggle_then_undo_redo_and_copy(
        journey_app, journey_dirs, journey_setup):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Ein Duplikat-Ziel waehlen; genau eine Quelle per Canvas-Event
       ausschliessen (canvas_gallery_exclude).
    3. Nur diese Quelle ist EXCLUDE, die andere bleibt INCLUDE;
       Undo-Button wird aktiv, Redo bleibt aus.
    4. Undo -> wieder INCLUDE, Redo -> wieder EXCLUDE.
    5. Exec copy: Ziel hat noch len(sources)-1 Quellen, Copy-Skript
       kommentiert nur die ausgeschlossene Quelle aus, outdir entspricht
       der App-Erwartung.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype == "JPEG", (
        "Unexpected imagetype after generate: %r" % (imagetype,)
    )
    outdir = journey_dirs["outdir"]
    assert os.path.isdir(outdir), "Sandbox outdir missing: %s" % outdir

    duplicates = {
        target: sources
        for target, sources in tools.Globals.dict_duplicates.get(
            imagetype, {}).items()
        if len(sources) > 1
    }
    if not duplicates:
        pytest.skip(
            "Vorrat enthaelt keine Duplikate fuer imagetype=%r; "
            "Ablauf nicht testbar." % (imagetype,)
        )

    thumbs = tools.Globals.dict_thumbnails[imagetype]
    target, sources = sorted(duplicates.items())[0]
    src_excluded = sorted(sources)[0]
    src_other = sorted(sources)[1]
    thumb = thumbs[src_excluded]
    total_sources = len(app.dict_source_target[imagetype])
    copy_script = app.dict_gen_files[imagetype]

    # Fresh generate: no history entry can be undone yet
    assert _button_state(app.button_undo) == "disabled"
    assert _button_state(app.button_redo) == "disabled"

    try:
        # --- 1. Toggle one source via canvas event -----------------------
        event = _event_for_thumbnail(app, thumb)
        app.canvas_gallery_exclude(event)

        assert thumbs[src_excluded].getState() == tools.EXCLUDE, (
            "Canvas toggle did not exclude the hit source"
        )
        assert thumbs[src_other].getState() == tools.INCLUDE, (
            "Canvas toggle must only change the hit source"
        )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled after the toggle"
        )
        assert _button_state(app.button_redo) == "disabled", (
            "Redo button should still be disabled after a new action"
        )

        # --- 2. Undo / Redo ----------------------------------------------
        app.button_undo_pressed()
        assert thumbs[src_excluded].getState() == tools.INCLUDE, (
            "Undo did not restore INCLUDE"
        )
        assert _button_state(app.button_undo) == "disabled", (
            "Undo button should be disabled after undoing the only entry"
        )
        assert _button_state(app.button_redo) == "normal", (
            "Redo button should be enabled after undo"
        )

        app.button_redo_pressed()
        assert thumbs[src_excluded].getState() == tools.EXCLUDE, (
            "Redo did not restore EXCLUDE"
        )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled again after redo"
        )
        assert _button_state(app.button_redo) == "disabled", (
            "Redo button should be disabled after redoing everything"
        )

        # --- 3. Exec copy with the redone (excluded) state ---------------
        app.button_exec_pressed()
        win_exec = app.win_exec
        assert win_exec is not None, "button_exec_pressed built no window"

        counts = win_exec.get_copy_targets(imagetype)
        target_key = app._dup_key(target)
        assert counts.get(target_key) == len(sources) - 1, (
            "Target %s should keep %d source(s), has %r"
            % (target, len(sources) - 1, counts.get(target_key))
        )
        assert tools.Globals.files_for_exec == total_sources - 1, (
            "Globals.files_for_exec=%r, erwartet %d"
            % (tools.Globals.files_for_exec, total_sources - 1)
        )

        lines_excluded = [line for line in _script_lines(copy_script)
                          if src_excluded in line]
        assert lines_excluded, (
            "Excluded source missing in copy script: %s" % copy_script
        )
        assert all(_is_commented(line) for line in lines_excluded), (
            "Excluded source not commented in copy script: %r"
            % (lines_excluded,)
        )
        lines_other = [line for line in _script_lines(copy_script)
                       if src_other in line]
        assert lines_other, (
            "Included source missing in copy script: %s" % copy_script
        )
        assert not any(_is_commented(line) for line in lines_other), (
            "Included source wrongly commented in copy script: %r"
            % (lines_other,)
        )

        _run_script(win_exec, "copy")
        actual = _outdir_files(outdir)
        expected = _expected_targets(win_exec, imagetype)
        assert actual == expected, (
            "outdir after copy differs from the app expectation.\n"
            "unexpected: %r\nmissing:    %r"
            % (sorted(actual - expected), sorted(expected - actual))
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass


def test_journey_context_menu_labels_and_states(
        journey_app, journey_dirs, journey_setup, monkeypatch):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Kontextmenue ueber einem INCLUDE-Bild: Eintrag 0 lautet
       'Exclude {file}', Show/Print sind normal.
    3. canvas_image_exclude() (nutzt self.event aus dem Kontextmenue)
       schliesst das Bild aus, Undo wird aktiv.
    4. Kontextmenue erneut: Eintrag 0 lautet 'Include {file}'.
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
    thumb = thumbs[0]
    src = thumb.getFile()

    # The real popup would stay open; only the menu contents are tested.
    monkeypatch.setattr(app.context_menu, "post", lambda *a, **k: None)

    try:
        event = _event_for_thumbnail(app, thumb)
        app.show_context_menu(event)

        label_exclude = app.context_menu.entrycget(0, "label")
        assert label_exclude == DS._("Exclude {file}").format(file=src), (
            "Entry 0 should offer Exclude for an included image: %r"
            % (label_exclude,)
        )
        assert app.context_menu.entrycget(1, "state") == "normal", (
            "Show entry should be normal for a valid image"
        )
        assert app.context_menu.entrycget(2, "state") == "normal", (
            "Entry 2 (exclude/include) should be normal"
        )
        assert app.context_menu.entrycget(3, "state") == "normal", (
            "Print entry should be normal for a valid still image"
        )

        # canvas_image_exclude uses the event stored by show_context_menu
        app.canvas_image_exclude()
        assert thumb.getState() == tools.EXCLUDE, (
            "Context menu toggle did not exclude the thumbnail"
        )
        assert _button_state(app.button_undo) == "normal", (
            "Context menu toggle should create an undo entry"
        )

        app.show_context_menu(event)
        label_include = app.context_menu.entrycget(0, "label")
        assert label_include == DS._("Include {file}").format(file=src), (
            "Entry 0 should offer Include for an excluded image: %r"
            % (label_include,)
        )
        assert label_include != label_exclude, (
            "Context menu label should change with the state"
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass
