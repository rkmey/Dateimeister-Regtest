# -*- coding: utf-8 -*-
"""
Ablauftest 4: Generate -> Include/Exclude -> Undo -> Redo -> Exec copy,
plus the exclude-all / include-all undo/redo chain with button states.

While test_ablauf_1.py only checks the app state after generate/addrelpath,
test_ablauf_2.py resolves a duplicate in the real duplicates window and runs
the copy leg, and test_ablauf_3.py runs copy/delete/delrelpath, this test
covers the undo/redo history of the main window:

    1. Generate with camera OTHER (type JPEG)
    2. Exclude a whole duplicate target via selection + exclude_selected
       (one history entry for the selection)
    3. Undo restores INCLUDE, redo restores EXCLUDE (button states included)
    4. Exec copy: the excluded target is commented in the copy script and
       absent on disk, outdir matches the app expectation
    5. Undo again -> rebuilt exec window uncomments the sources again
    6. Variant: exclude all / include all -> undo/redo chain, plus the
       "nothing left to undo" messagebox

Undo/redo here is the thumbnail-state history (Undo_Redo_Dateimeister,
dict_status_image per process id), not a history of ini/settings changes.

Prerequisites:
    * Windows (exec_handler runs .cmd scripts via cmd.exe)
    * regtest-images/ is only read; journey_dirs builds a deterministic
      duplicate-bearing indir in the sandbox
    * journey_app / journey_dirs from conftest.py point ini, outdir and
      datadir into the sandbox
"""

import os
import sys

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


def _duplicate_targets(imagetype):
    """Duplicate targets where more than one source file exists."""
    dupl_dict = tools.Globals.dict_duplicates.get(imagetype, {})
    return {
        target: sources
        for target, sources in dupl_dict.items()
        if len(sources) > 1
    }


def _button_state(widget):
    """Comparable button state ('normal' / 'disabled')."""
    return str(widget.cget("state"))


def _states(imagetype, sources):
    """Current thumbnail states for the given sources."""
    thumbs = tools.Globals.dict_thumbnails[imagetype]
    return [thumbs[src].getState() for src in sources]


def _script_lines(cmd_file):
    """Lines of a generated cmd script."""
    with open(cmd_file, encoding=tools.CMD_FILE_ENCODING,
              errors="replace") as f:
        return f.readlines()


def _is_commented(line):
    """True if the generated cmd line is commented out by the app."""
    return line.lstrip().startswith(tools.Globals.uncomment)


def test_journey_exclude_selection_then_undo_redo_and_copy(
        journey_app, journey_dirs, journey_setup):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Ein Duplikat-Ziel komplett auswaehlen und ausschliessen
       (ein Historien-Eintrag fuer die Auswahl).
    3. Undo -> alle Quellen wieder INCLUDE, Button-Zustaende pruefen.
    4. Redo -> alle Quellen wieder EXCLUDE.
    5. Exec copy: Ziel fehlt auf der Platte, Copy-Skript hat die Quellen
       auskommentiert, outdir entspricht der App-Erwartung.
    6. Undo -> neu gebautes Exec-Fenster schreibt die Quellen wieder
       unkommentiert ins Copy-Skript und kopiert das Ziel wieder.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype, "After generate an imagetype must be set"
    outdir = journey_dirs["outdir"]
    assert os.path.isdir(outdir), "Sandbox outdir missing: %s" % outdir

    duplicates = _duplicate_targets(imagetype)
    if not duplicates:
        pytest.skip(
            "Vorrat enthaelt keine Duplikate fuer imagetype=%r; "
            "Ablauf nicht testbar." % (imagetype,)
        )

    # Fresh generate: the display snapshot is the only history entry, so
    # neither undo nor redo can be used yet.
    assert _button_state(app.button_undo) == "disabled", (
        "Undo button should be disabled after a fresh generate"
    )
    assert _button_state(app.button_redo) == "disabled", (
        "Redo button should be disabled after a fresh generate"
    )

    target, sources = sorted(duplicates.items())[0]
    total_sources = len(app.dict_source_target[imagetype])

    # Path of the copy script the app writes for this imagetype.
    copy_script = app.dict_gen_files[imagetype]

    try:
        # --- 1. Exclude the whole target in ONE selection ---------------
        app.selection_apply(set(sources), sources[0], None)
        app.exclude_selected()

        assert _states(imagetype, sources) == \
            [tools.EXCLUDE] * len(sources), (
                "Exclusion did not reach the thumbnails: %r"
                % (_states(imagetype, sources),)
            )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled after one exclusion"
        )
        assert _button_state(app.button_redo) == "disabled", (
            "Redo button should still be disabled after a new action"
        )

        # --- 2. Undo restores INCLUDE -----------------------------------
        app.button_undo_pressed()
        assert _states(imagetype, sources) == \
            [tools.INCLUDE] * len(sources), (
                "Undo did not restore INCLUDE: %r"
                % (_states(imagetype, sources),)
            )
        assert _button_state(app.button_undo) == "disabled", (
            "Undo button should be disabled after undoing the only entry"
        )
        assert _button_state(app.button_redo) == "normal", (
            "Redo button should be enabled after undo"
        )

        # --- 3. Redo applies EXCLUDE again ------------------------------
        app.button_redo_pressed()
        assert _states(imagetype, sources) == \
            [tools.EXCLUDE] * len(sources), (
                "Redo did not restore EXCLUDE: %r"
                % (_states(imagetype, sources),)
            )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled again after redo"
        )
        assert _button_state(app.button_redo) == "disabled", (
            "Redo button should be disabled after redoing everything"
        )

        # --- 4. Exec window with the redone (excluded) state -------------
        app.button_exec_pressed()
        win_exec = app.win_exec
        assert win_exec is not None, "button_exec_pressed built no window"

        after_counts = win_exec.get_copy_targets(imagetype)
        target_key = app._dup_key(target)
        assert after_counts.get(target_key, 0) == 0, (
            "Excluded target %s still has %r source(s)"
            % (target, after_counts.get(target_key))
        )
        assert tools.Globals.files_for_exec == total_sources - len(sources), (
            "Globals.files_for_exec=%r, erwartet %d"
            % (tools.Globals.files_for_exec, total_sources - len(sources))
        )

        # The copy script must have the excluded sources commented out,
        # otherwise cmd.exe would still copy them.
        for src in sources:
            hits = [line for line in _script_lines(copy_script)
                    if src in line]
            assert hits, (
                "Quelle %s kommt im Copy-Skript nicht vor: %s"
                % (src, copy_script)
            )
            # At least the copy instruction line must be commented; keep the
            # check lenient because header lines may also contain the path.
            assert all(_is_commented(line) for line in hits), (
                "Quelle %s ist im Copy-Skript nicht auskommentiert: %r"
                % (src, hits)
            )

        # With the only duplicate target excluded, the app expects nothing
        # to be copied and the copy run must leave outdir empty.
        expected = _expected_targets(win_exec, imagetype)
        assert expected == set(), (
            "Excluded target must not be expected to be copied: %r"
            % (sorted(expected),)
        )

        _run_script(win_exec, "copy")
        actual_after_copy = _outdir_files(outdir)
        assert actual_after_copy == set(), (
            "outdir must stay empty after copy with everything excluded: %r"
            % (sorted(actual_after_copy),)
        )

        # --- 5. Undo again: rebuilt exec window uncomments the sources --
        app.button_undo_pressed()
        assert _states(imagetype, sources) == \
            [tools.INCLUDE] * len(sources), (
                "Second undo did not restore INCLUDE: %r"
                % (_states(imagetype, sources),)
            )

        app.button_exec_pressed()
        win_exec = app.win_exec
        assert win_exec is not None, "button_exec_pressed built no window"

        for src in sources:
            hits = [line for line in _script_lines(copy_script)
                    if src in line]
            assert hits, (
                "Quelle %s kommt im Copy-Skript nicht vor: %s"
                % (src, copy_script)
            )
            assert not any(_is_commented(line) for line in hits), (
                "Quelle %s ist nach Undo noch auskommentiert: %r"
                % (src, hits)
            )

        # The copy leg after undo must now copy the target again.
        expected_after_undo = _expected_targets(win_exec, imagetype)
        assert expected_after_undo, (
            "After undo the app must expect copy targets again"
        )
        _run_script(win_exec, "copy")
        actual_after_undo = _outdir_files(outdir)
        assert actual_after_undo == expected_after_undo, (
            "outdir after undo+copy differs from the app expectation.\n"
            "unexpected: %r\nmissing:    %r"
            % (sorted(actual_after_undo - expected_after_undo),
               sorted(expected_after_undo - actual_after_undo))
        )
    finally:
        # Open Toplevel windows would make the teardown hook warn.
        try:
            app.close_child_windows()
        except Exception:
            pass


def test_journey_exclude_all_include_all_undo_redo(
        journey_app, journey_dirs, journey_setup, silence_messageboxes):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. 'Exclude all' -> alle Thumbnails EXCLUDE.
    3. 'Include all' -> alle Thumbnails INCLUDE.
    4. Undo -> wieder EXCLUDE, Redo -> wieder INCLUDE.
    5. Zweimal Undo -> EXCLUDE; ein weiteres Undo meldet "nichts mehr
       rueckgaengig zu machen" und laesst die Zustaende unveraendert.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype, "After generate an imagetype must be set"
    thumbs = tools.Globals.thumbnails[imagetype]
    assert thumbs, "Generate produced no thumbnails"

    all_files = [t.getFile() for t in thumbs]

    try:
        # --- 1. Exclude all --------------------------------------------
        app.button_exclude_all()
        assert all(t.getState() == tools.EXCLUDE for t in thumbs), (
            "exclude all did not exclude every thumbnail"
        )
        assert _button_state(app.button_include) == "normal", (
            "Include button should be enabled when everything is excluded"
        )
        assert _button_state(app.button_exclude) == "disabled", (
            "Exclude button should be disabled when everything is excluded"
        )

        # --- 2. Include all --------------------------------------------
        app.button_include_all()
        assert all(t.getState() == tools.INCLUDE for t in thumbs), (
            "include all did not include every thumbnail"
        )
        assert _button_state(app.button_exclude) == "normal", (
            "Exclude button should be enabled when everything is included"
        )
        assert _button_state(app.button_include) == "disabled", (
            "Include button should be disabled when everything is included"
        )

        # --- 3. Undo -> previous snapshot (all excluded) ----------------
        app.button_undo_pressed()
        assert all(t.getState() == tools.EXCLUDE for t in thumbs), (
            "Undo after include all should restore all-excluded: %r"
            % (_states(imagetype, all_files),)
        )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled (initial snapshot + exclude all)"
        )
        assert _button_state(app.button_redo) == "normal", (
            "Redo button should be enabled after undo"
        )

        # --- 4. Redo -> all included again ------------------------------
        app.button_redo_pressed()
        assert all(t.getState() == tools.INCLUDE for t in thumbs), (
            "Redo after undo should restore all-included: %r"
            % (_states(imagetype, all_files),)
        )
        assert _button_state(app.button_redo) == "disabled", (
            "Redo button should be disabled after redoing everything"
        )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should stay enabled after redo"
        )

        # --- 5. Two undos, then one undo too many -----------------------
        app.button_undo_pressed()
        assert all(t.getState() == tools.EXCLUDE for t in thumbs), (
            "First of two undos should restore all-excluded"
        )
        app.button_undo_pressed()
        assert all(t.getState() == tools.INCLUDE for t in thumbs), (
            "Second undo should restore the initial all-included snapshot"
        )
        assert _button_state(app.button_undo) == "disabled", (
            "Undo button should be disabled on the initial snapshot"
        )

        calls_before = len(silence_messageboxes)
        app.button_undo_pressed()
        assert all(t.getState() == tools.INCLUDE for t in thumbs), (
            "Undo without history must not change thumbnail states"
        )
        new_calls = silence_messageboxes[calls_before:]
        assert any(kind == "info" for kind, _args, _kwargs in new_calls), (
            "Undo without history should report via messagebox.showinfo: %r"
            % (new_calls,)
        )
    finally:
        # Open Toplevel windows would make the teardown hook warn.
        try:
            app.close_child_windows()
        except Exception:
            pass
