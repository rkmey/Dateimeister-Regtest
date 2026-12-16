# -*- coding: utf-8 -*-
"""
Ablauftest 3: Generate -> Exec copy -> Exec delete -> effect on disk,
plus the delete variant with the delrelpath checkbox after addrelpath.

While test_ablauf_2.py runs the copy leg through the real cmd.exe and
compares the outdir against the app's own expectation dicts, and
test_exec_effects.py only runs synthetic scripts with empty expectation
dicts, this test continues the real chain for the delete leg:

    1. Generate with camera OTHER (type JPEG)
    2. Exec copy (real cmd.exe) -> outdir holds the expected targets
    3. Exec delete (real cmd.exe) -> outdir is empty again
    4. Variant: addrelpath on, copy, delete with the delrelpath checkbox
       -> emptied relative subfolders are removed as well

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


def test_journey_generate_copy_then_delete(journey_app, journey_dirs,
                                           journey_setup):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG.
    2. Generate.
    3. Exec copy: outdir entspricht dem Soll-Zustand der App.
    4. Exec delete: outdir ist wieder leer.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype, "After generate an imagetype must be set"
    outdir = journey_dirs["outdir"]
    assert os.path.isdir(outdir), "Sandbox outdir missing: %s" % outdir

    try:
        # --- 1. Exec window with the generated scripts ----------------
        app.button_exec_pressed()
        win_exec = app.win_exec
        assert win_exec is not None, "button_exec_pressed built no window"

        expected = _expected_targets(win_exec, imagetype)
        assert expected, "No copy targets expected for %r" % (imagetype,)

        # --- 2. Copy leg ----------------------------------------------
        _run_script(win_exec, "copy")
        actual_after_copy = _outdir_files(outdir)
        assert actual_after_copy == expected, (
            "outdir after copy differs from the app expectation.\n"
            "unexpected: %r\nmissing:    %r"
            % (sorted(actual_after_copy - expected),
               sorted(expected - actual_after_copy))
        )

        # The app must now consider exactly these files deletable.
        expected_deletions = {
            _norm_path(t) for t in win_exec.count_expected_deletions(imagetype)
        }
        assert expected_deletions == expected, (
            "count_expected_deletions %r does not match copied targets %r"
            % (sorted(expected_deletions), sorted(expected))
        )

        # --- 3. Delete leg --------------------------------------------
        _run_script(win_exec, "delete")
        actual_after_delete = _outdir_files(outdir)
        assert actual_after_delete == set(), (
            "outdir still contains files after delete: %r"
            % (sorted(actual_after_delete),)
        )
        assert win_exec.count_expected_deletions(imagetype) == [], (
            "count_expected_deletions still reports deleted targets: %r"
            % (win_exec.count_expected_deletions(imagetype),)
        )
    finally:
        # Open Toplevel windows would make the teardown hook warn.
        try:
            app.close_child_windows()
        except Exception:
            pass


def test_journey_addrelpath_copy_then_delete_with_delrelpath(
        journey_app, journey_dirs, journey_setup):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, 'add relative path' an.
    2. Generate: Ziele landen in relativen Unterordnern.
    3. Exec copy: die relativen Unterordner existieren im outdir.
    4. Exec delete mit 'delrelpath'-Haken: Dateien und die geleerten
       relativen Unterordner sind weg.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.cb_addrelpath_var.set(1)
    app.state_gen_required()

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype, "After generate an imagetype must be set"
    outdir = journey_dirs["outdir"]
    assert os.path.isdir(outdir), "Sandbox outdir missing: %s" % outdir

    try:
        app.button_exec_pressed()
        win_exec = app.win_exec
        assert win_exec is not None, "button_exec_pressed built no window"

        expected = _expected_targets(win_exec, imagetype)
        assert expected, "No copy targets expected for %r" % (imagetype,)

        # --- copy leg -------------------------------------------------
        _run_script(win_exec, "copy")
        actual_after_copy = _outdir_files(outdir)
        assert actual_after_copy == expected, (
            "outdir after copy differs from the app expectation.\n"
            "unexpected: %r\nmissing:    %r"
            % (sorted(actual_after_copy - expected),
               sorted(expected - actual_after_copy))
        )

        # The relative subfolders the delrelpath script will address must
        # exist after the copy, otherwise the delete run proves nothing.
        type_outdir = app.dict_outdirs_by_type[imagetype]
        relpath_dirs = [
            os.path.join(type_outdir, *rp.split("/"))
            for rp in app.dict_relpath_by_type.get(imagetype, {})
            if rp
        ]
        assert relpath_dirs, "addrelpath produced no relative paths"
        for d in relpath_dirs:
            assert os.path.isdir(d), (
                "expected relative subfolder missing after copy: %s" % d
            )

        # --- delete leg with delrelpath checkbox ----------------------
        win_exec.cb_delrelpath_var.set(1)
        _run_script(win_exec, "delete")

        actual_after_delete = _outdir_files(outdir)
        assert actual_after_delete == set(), (
            "outdir still contains files after delete: %r"
            % (sorted(actual_after_delete),)
        )
        for d in relpath_dirs:
            assert not os.path.isdir(d), (
                "relative subfolder still exists after delete with "
                "delrelpath: %s" % d
            )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass
