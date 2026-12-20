# -*- coding: utf-8 -*-
"""
Ablauftest 10: Namenskollision mit unterschiedlichem Inhalt.

Die Sandbox-indir enthaelt zwei inhaltsgleiche JPEG-Kopien mit gleichem
Basename (jpeg/IMG_2271.JPG und jpeg/aa/IMG_2271.JPG), die auf denselben
Zielnamen zeigen. Wird eine der beiden vor dem Generate inhaltlich
veraendert, vergleicht _finalize_duplicates die Hashes und benennt das
Ziel in ..._001/<ext> und ..._002/<ext> um:

    1. Generate with camera OTHER (type JPEG) after changing one copy
    2. Globals.dict_duplicates contains no group for the original target
    3. dict_source_target maps the two sources to _001 and _002
    4. dict_duplicates_sourcefiles marks both sources (badge 'DUP RENAME'),
       dict_target_count is 1 for each new target
    5. Exec copy writes both renamed targets into the sandbox outdir

Prerequisites:
    * Windows (exec_handler runs .cmd scripts via cmd.exe)
    * regtest-images/ is only read; journey_dirs builds a deterministic
      duplicate-bearing indir in the sandbox
    * journey_app / journey_dirs from conftest.py point ini, outdir and
      datadir into the sandbox
"""

import os
import re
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


def _make_content_different(path):
    """Overwrite one JPEG copy with different pixel content (same basename
    and still a loadable JPEG, only the hash differs)."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.putpixel((0, 0), (255, 0, 0))
    im.save(path, "JPEG", quality=90)


def test_journey_name_collision_different_content_rename(
        journey_app, journey_dirs, journey_setup):
    """Ablauf wie vom User:

    1. Vor dem Generate eine der beiden inhaltsgleichen JPEG-Kopien in
       der Sandbox inhaltlich aendern (gleicher Basename, anderer Hash).
    2. Generate: die Zielnamen-Kollision wird erkannt, das Ziel heisst
       ..._001.JPG und ..._002.JPG, Globals.dict_duplicates ist fuer das
       alte Ziel leer.
    3. Beide Quellen stehen in dict_duplicates_sourcefiles (Badge
       DUP RENAME), dict_target_count ist je neuem Ziel 1.
    4. Exec copy: beide umbenannten Ziele liegen im Sandbox-outdir.
    """
    indir = journey_dirs["indir"]
    outdir = journey_dirs["outdir"]
    copy_a = os.path.join(indir, "jpeg", "IMG_2271.JPG")
    copy_b = os.path.join(indir, "jpeg", "aa", "IMG_2271.JPG")
    assert os.path.isfile(copy_a), "Sandbox copy missing: %s" % copy_a
    assert os.path.isfile(copy_b), "Sandbox copy missing: %s" % copy_b

    # Make the two copies differ in content before the scan
    _make_content_different(copy_b)

    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype == "JPEG", (
        "Unexpected imagetype after generate: %r" % (imagetype,)
    )

    try:
        sources = list(app.dict_source_target[imagetype].keys())
        assert len(sources) == 2, (
            "Sandbox JPEG indir should yield exactly 2 sources: %r"
            % (sources,)
        )

        # --- 1. No true duplicate group left for the collision -----------
        assert not tools.Globals.dict_duplicates.get(imagetype), (
            "Different content must not be reported as duplicate group: %r"
            % (tools.Globals.dict_duplicates.get(imagetype),)
        )

        # --- 2. Targets renamed to _001 / _002 ---------------------------
        targets = [app.dict_source_target[imagetype][s] for s in sources]
        assert len({_norm_path(t) for t in targets}) == 2, (
            "Both sources should map to two distinct targets: %r" % (targets,)
        )

        roots, exts, numbers = set(), set(), set()
        for target in targets:
            base = os.path.basename(target)
            m = re.match(r"^(.*)_(\d{3})(\.[^.]+)$", base)
            assert m, (
                "Renamed target should end with _NNN.ext: %r" % (base,)
            )
            roots.add(m.group(1))
            numbers.add(m.group(2))
            exts.add(m.group(3))
        assert len(roots) == 1 and len(exts) == 1, (
            "Renamed targets must share root and extension: %r" % (targets,)
        )
        assert numbers == {"001", "002"}, (
            "Expected suffixes _001 and _002, got: %r" % (sorted(numbers),)
        )

        # --- 3. Badge map and target counts ------------------------------
        sourcefiles = app.dict_duplicates_sourcefiles[imagetype]
        for src in sources:
            assert src in sourcefiles, (
                "Renamed source missing in dict_duplicates_sourcefiles: %s"
                % src
            )
        for target in targets:
            key = app._dup_key(target)
            assert app.dict_target_count[imagetype].get(key) == 1, (
                "dict_target_count[%r] should be 1, has %r"
                % (key, app.dict_target_count[imagetype].get(key))
            )

        thumbs = tools.Globals.dict_thumbnails[imagetype]
        for src in sources:
            assert thumbs[src].getDuplicate() == "j", (
                "Source %s should carry the DUP badge (j)" % src
            )

        # --- 4. Exec copy writes both renamed targets --------------------
        app.button_exec_pressed()
        win_exec = app.win_exec
        assert win_exec is not None, "button_exec_pressed built no window"

        expected = _expected_targets(win_exec, imagetype)
        assert len(expected) == 2, (
            "Expected 2 copy targets, got: %r" % (sorted(expected),)
        )

        _run_script(win_exec, "copy")
        actual = _outdir_files(outdir)
        assert actual == expected, (
            "outdir after copy differs from the app expectation.\n"
            "unexpected: %r\nmissing:    %r"
            % (sorted(actual - expected), sorted(expected - actual))
        )
        basenames = sorted(os.path.basename(p) for p in actual)
        assert any("_001." in b for b in basenames), (
            "Copied _001 target missing: %r" % (basenames,)
        )
        assert any("_002." in b for b in basenames), (
            "Copied _002 target missing: %r" % (basenames,)
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass
