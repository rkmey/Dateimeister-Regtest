# -*- coding: utf-8 -*-
"""
Ablauftest 8: View-Rebuild-Vertrag (Sortieren erhaelt Auswahl und
Undo/Redo-Historie).

display_images_prepare() setzt die Bearbeitung zurueck (UR.reset,
Buttons aus), waehrend display_images() selbst keinen Zustand verwirft.
Die Sortier-Radios rb_g / rb_sort rufen display_images(..., close_childs
= False) direkt auf, damit Sortieren die Undo/Redo-Historie, die
Thumbnail-Zustaende und die Auswahl erhaelt (siehe Docstring
display_images und _selection_sync). Dieser Ablauf prueft genau diesen
Vertrag end-to-end:

    1. Generate with camera OTHER (type JPEG)
    2. Exclude one source -> one undo history entry exists
    3. Select the other source (selection survives the rebuild)
    4. Change the sort radio to 'sort name desc' (rb_sort)
       -> dict_source_target order is reversed, view is rebuilt
    5. Undo/Redo history prefix is preserved, undo still works,
       selection and include/exclude states are unchanged

Prerequisites:
    * Windows (same journey convention as test_ablauf_3..7)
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
        reason="journey convention: Dateimeister main window on Windows",
    ),
    # Catch exceptions in after()-callbacks instead of only writing them
    # to stderr - otherwise a broken step stays unnoticed.
    pytest.mark.usefixtures("tk_errors"),
]


def _button_state(widget):
    """Comparable button state ('normal' / 'disabled')."""
    return str(widget.cget("state"))


def _pick_two_sources(imagetype):
    """Two sources of the first duplicate target, or None."""
    dupl_dict = tools.Globals.dict_duplicates.get(imagetype, {})
    for _target, sources in sorted(dupl_dict.items()):
        if len(sources) > 1:
            return sorted(sources)[:2]
    return None


def test_journey_view_rebuild_keeps_selection_and_history(
        journey_app, journey_dirs, journey_setup):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Quelle src_excl ausschliessen -> Zustand EXCLUDE, Undo aktiv.
    3. Quelle src_sel auswaehlen.
    4. Sortierung auf 'sort name desc' umstellen (rb_sort) -> die
       Anzeige wird neu gebaut, die Reihenfolge in dict_source_target
       dreht sich um.
    5. Nach dem Rebuild: Thumbnail-Anzahl und Zustaende unveraendert,
       Auswahl (src_sel) erhalten, die bisherigen Prozess-IDs stehen
       weiter vorne in der Undo-Liste, Undo/Redo funktionieren noch.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype == "JPEG", (
        "Unexpected imagetype after generate: %r" % (imagetype,)
    )
    picked = _pick_two_sources(imagetype)
    if picked is None:
        pytest.skip(
            "Vorrat enthaelt keine Duplikate fuer imagetype=%r; "
            "Ablauf nicht testbar." % (imagetype,)
        )
    src_excl, src_sel = picked
    thumbs = tools.Globals.dict_thumbnails[imagetype]

    try:
        # --- 1. Exclude src_excl: history has the initial snapshot + this --
        app.selection_apply({src_excl}, src_excl, None)
        app.exclude_selected()
        assert thumbs[src_excl].getState() == tools.EXCLUDE
        assert thumbs[src_sel].getState() == tools.INCLUDE
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled after the exclusion"
        )
        assert _button_state(app.button_redo) == "disabled", (
            "Redo button should be disabled after a new action"
        )

        ids_before = list(app.UR.list_processids)
        assert len(ids_before) >= 2, (
            "Expected initial snapshot + exclusion in the undo list: %r"
            % (ids_before,)
        )

        # --- 2. Select src_sel; the rebuild must keep this selection -----
        app.selection_apply({src_sel}, src_sel, None)
        assert app.selection == {src_sel}
        assert thumbs[src_sel].frame_selected is True

        order_before = list(app.dict_source_target[imagetype].keys())
        thumbs_before = len(tools.Globals.thumbnails[imagetype])
        assert thumbs_before == len(order_before)

        # --- 3. Sort radio 'sort name desc' -> display_images rebuild ----
        # rbg stays '1' (sort within type), rbvalue changes 1 -> 2, so
        # rb_sort really re-sorts and calls display_images(close_childs=False)
        app.rbvalue.set("2")
        app.rb_sort()
        app.root.update_idletasks()

        order_after = list(app.dict_source_target[imagetype].keys())
        assert set(order_after) == set(order_before), (
            "Sort must only reorder, not add/remove sources"
        )
        assert order_after == list(reversed(order_before)), (
            "Sort name desc should reverse the source order: %r -> %r"
            % (order_before, order_after)
        )

        # --- 4. Rebuild must not reset editing state ---------------------
        assert len(tools.Globals.thumbnails[imagetype]) == thumbs_before, (
            "View rebuild changed the thumbnail count"
        )
        assert thumbs[src_excl].getState() == tools.EXCLUDE, (
            "View rebuild lost the excluded state of src_excl"
        )
        assert thumbs[src_sel].getState() == tools.INCLUDE, (
            "View rebuild lost the included state of src_sel"
        )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should stay enabled after a view rebuild"
        )
        assert app.selection == {src_sel}, (
            "View rebuild lost the selection: %r" % (app.selection,)
        )
        assert thumbs[src_sel].frame_selected is True, (
            "View rebuild did not redraw the selection frame"
        )
        assert thumbs[src_excl].frame_selected is False, (
            "View rebuild wrongly marked src_excl as selected"
        )

        # The pre-rebuild process ids must still be the beginning of the
        # undo list; display_images historically appends an identical
        # snapshot, so only the prefix matters.
        ids_after = list(app.UR.list_processids)
        assert ids_after[:len(ids_before)] == ids_before, (
            "View rebuild lost undo history entries: %r -> %r"
            % (ids_before, ids_after)
        )

        # --- 5. Undo/Redo still work after the rebuild -------------------
        steps = 0
        while (thumbs[src_excl].getState() != tools.INCLUDE
               and steps < len(ids_before)):
            app.button_undo_pressed()
            steps += 1
        assert thumbs[src_excl].getState() == tools.INCLUDE, (
            "Undo did not reach the pre-exclusion state after the rebuild"
        )
        assert steps >= 1, "At least one undo step should be needed"

        app.button_redo_pressed()
        assert thumbs[src_excl].getState() == tools.EXCLUDE, (
            "Redo did not restore the excluded state after the rebuild"
        )
        assert _button_state(app.button_undo) == "normal", (
            "Undo button should be enabled after undo/redo"
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass
