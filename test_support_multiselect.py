# -*- coding: utf-8 -*-
"""
test_support_multiselect.py - Regressionstests fuer die Dateimeister_support-
Neuerungen der letzten Commits:

    Block 1: Multi-Selection in lb_gen + companion_key
        * lb_gen nutzt selectmode='extended'
        * _fill_lb_gen_for_camera(camera) fuellt lb_gen und selektiert alle
        * Listbox-Eintraege zeigen die Klick-Reihenfolge: "JPEG (1)",
          "RAW (2)", ... (siehe _update_lb_gen_labels)
        * dict_gen_files_keys haelt die REINEN Typnamen (semantisch),
          unabhaengig von der Anzeige
        * _combined_key: Einzel-/Mehrfach-/Leer-Fall, sortiert, order-unabhaengig
        * _norm_path: Backslash->Slash und Lowercase
        * _get_selected_types: Klick-Reihenfolge mit Fallback
        * companion_key: Begleit-JPEG nur im selben Ordner

    Block 2: CameraChangedEvent
        * init() bindet handle_camera_changed an den EventManager
        * handle_camera_changed ruft generate(), wenn event.camera == o_camera
        * handle_camera_changed ruft generate() NICHT, wenn event.camera != o_camera
        * Kein source-Filter: jeder Aufruf mit passender Kamera triggert generate
          (Re-Entry-Schutz kommt von generate selbst, siehe Block 3)

    Block 3: generate-Re-Entry-Schutz + state_gen_required
        * _generate_in_progress initial False, um generate() gelegt
        * Doppelter generate()-Aufruf wird ignoriert (return None)
        * state_gen_required leert alle Display-Daten, aber NICHT lb_gen
        * state_gen_required setzt Globals.generated = False
        * state_gen_required nimmt KEIN Argument (Methode ohne event)

Wichtig zum Anzeige-Format:
    lb_gen zeigt die Labels MIT Positions-Nummer ("JPEG (1)"),
    dict_gen_files_keys haelt die reinen Typnamen ("JPEG").
    _get_selected_types() arbeitet mit dict_gen_files_keys, nicht mit
    lb_gen.get(). Tests, die Typen pruefen, muessen deshalb gegen
    dict_gen_files_keys pruefen, nicht gegen lb_gen.get(0, "end").

Testaufbau:
    Die reinen Funktionen (_combined_key, _norm_path, companion_key)
    laufen ohne Fixture in Millisekunden.

    Die journey_app-Tests brauchen das echte Fenster (init()-Weg).
    Sie testen nur, was sich ohne Scan/Generate pruefen laesst -
    generate() selbst ist in Dateimeister_generator.py und wird hier
    nicht ausgefuehrt (das waere ein Ablauftest).
"""

import os

import pytest

import tools
from Dateimeister_support import (
    companion_key,
    Dateimeister_support,
)


pytestmark = pytest.mark.usefixtures("tk_errors")


# ======================================================================
# Fixture: Multi-Typ-Kamera
# ======================================================================
MULTI_XML = """<?xml version="1.0" encoding="iso-8859-1"?>
<dateimeister>
  <camera name="MULTI" usedate="20260101-00:00:00">
    <type name="JPEG">
      <suffix name="JPG"><process_image process="JPEG"/></suffix>
      <suffix name="JPEG"><process_image process="JPEG"/></suffix>
      <subdir subdir="Jpeg"/>
    </type>
    <type name="RAW">
      <suffix name="NEF"><process_image process="RAW"/></suffix>
      <subdir subdir="Raw"/>
    </type>
    <type name="VIDEO">
      <suffix name="MP4"><process_image process="VIDEO"/></suffix>
      <subdir subdir="Video"/>
    </type>
  </camera>
</dateimeister>
"""


@pytest.fixture
def tmp_xml_multi(sandbox):
    """XML mit Kamera MULTI und drei Typen. Setzt Globals.config_files_xml
    und stellt den alten Wert zurueck."""
    xml_file = os.path.join(sandbox.xml, "multi.xml")
    with open(xml_file, "w", encoding="iso-8859-1") as f:
        f.write(MULTI_XML)
    old = getattr(tools.Globals, "config_files_xml", None)
    tools.Globals.config_files_xml = xml_file
    try:
        yield xml_file
    finally:
        tools.Globals.config_files_xml = old


# ======================================================================
# Hilfsfunktionen
# ======================================================================
def _make_multi_known(app):
    """Laedt die Kamera-Daten neu, damit MULTI aus tmp_xml_multi bekannt ist."""
    app.dict_cameras, app.dict_subdirs, app.dict_process_image = app.get_camera_xml()
    return app.dict_cameras


# ======================================================================
# BLOCK 1a: reine Funktionen (ohne GUI)
# ======================================================================
class TestCombinedKey:
    """_combined_key: baut den Display-Schluessel aus der Typen-Liste."""

    def test_single_type_unchanged(self):
        """Ein Typ: unveraendert (damit alte Aufrufer weiter funktionieren)."""
        assert Dateimeister_support._combined_key(["JPEG"]) == "JPEG"
        assert Dateimeister_support._combined_key(["RAW"]) == "RAW"

    def test_empty_returns_empty_string(self):
        assert Dateimeister_support._combined_key([]) == ""

    def test_multiple_sorted(self):
        """Mehrere Typen: alphabetisch sortiert, mit '-' verbunden."""
        assert Dateimeister_support._combined_key(["JPEG", "RAW"]) == "JPEG-RAW"
        assert Dateimeister_support._combined_key(["RAW", "VIDEO"]) == "RAW-VIDEO"

    def test_multiple_order_independent(self):
        """Klick-Reihenfolge darf den Schluessel NICHT beeinflussen."""
        a = Dateimeister_support._combined_key(["JPEG", "RAW", "VIDEO"])
        b = Dateimeister_support._combined_key(["VIDEO", "RAW", "JPEG"])
        c = Dateimeister_support._combined_key(["RAW", "VIDEO", "JPEG"])
        assert a == b == c == "JPEG-RAW-VIDEO"

    def test_three_types(self):
        assert Dateimeister_support._combined_key(
            ["JPEG", "RAW", "VIDEO"]) == "JPEG-RAW-VIDEO"

    def test_same_set_same_key(self):
        """Zwei verschiedene Listen mit derselben Menge -> gleicher Key."""
        assert (Dateimeister_support._combined_key(["JPEG", "RAW"])
                == Dateimeister_support._combined_key(["RAW", "JPEG"]))


class TestNormPath:
    """_norm_path: Backslash->Slash und Lowercase."""

    def test_backslash_to_slash(self):
        assert Dateimeister_support._norm_path(
            r"C:\Users\Test\file.JPG") == "c:/users/test/file.jpg"

    def test_lowercase(self):
        assert Dateimeister_support._norm_path("ABC/DEF.JPG") == "abc/def.jpg"

    def test_none_returns_empty(self):
        assert Dateimeister_support._norm_path(None) == ""

    def test_empty_returns_empty(self):
        assert Dateimeister_support._norm_path("") == ""

    def test_mixed_slashes(self):
        assert Dateimeister_support._norm_path(
            "C:/Foo\\Bar/baz.jpg") == "c:/foo/bar/baz.jpg"


class TestCompanionKey:
    """companion_key: Begleit-JPEG nur im selben Ordner."""

    def test_same_folder_same_key(self):
        k1 = companion_key("/foo/bar/IMG_0001.NEF", "IMG_0001")
        k2 = companion_key("/foo/bar/IMG_0001.JPG", "IMG_0001")
        assert k1 == k2

    def test_different_folder_different_key(self):
        """Gleicher Vorname in anderem Ordner -> anderer Key. Verhindert,
        dass IMG_0001.NEF das IMG_0001.jpg eines anderen Ordners bekommt."""
        k1 = companion_key("/foo/bar/IMG_0001.NEF", "IMG_0001")
        k2 = companion_key("/foo/baz/IMG_0001.JPG", "IMG_0001")
        assert k1 != k2

    def test_firstname_case_insensitive(self):
        k1 = companion_key("/foo/IMG_0001.NEF", "img_0001")
        k2 = companion_key("/foo/IMG_0001.JPG", "IMG_0001")
        assert k1 == k2

    def test_separator_normalized(self):
        """'/' und '\\' im selben Ordner ergeben denselben Key."""
        k1 = companion_key("C:/foo/bar/IMG_0001.NEF", "IMG_0001")
        k2 = companion_key("C:\\foo\\bar\\IMG_0001.JPG", "IMG_0001")
        assert k1 == k2

    def test_return_is_tuple(self):
        """Rueckgabe ist (folder, firstname_upper) - dokumentiert die Form."""
        k = companion_key("/foo/IMG_0001.NEF", "IMG_0001")
        assert isinstance(k, tuple)
        assert len(k) == 2


# ======================================================================
# BLOCK 1b: journey_app - lb_gen-Konfiguration und Befuellung
# ======================================================================
def test_lb_gen_uses_extended_selectmode(journey_app):
    """lb_gen nutzt selectmode='extended' (fuer Strg/Shift-Mehrfachauswahl)."""
    assert str(journey_app.lb_gen.cget("selectmode")) == "extended"


def test_lb_gen_exportselection_false(journey_app):
    """exportselection=False, sonst wuerde ein Klick in ein anderes
    Widget die Auswahl in lb_gen loeschen."""
    assert journey_app.lb_gen.cget("exportselection") in (False, 0, "0")


def test_multiselect_state_initial(journey_app):
    """Initial-Zustand der Multi-Select-Attribute."""
    assert journey_app.locked_lb_gen is False
    assert journey_app._generate_in_progress is False
    assert isinstance(journey_app.dict_gen_files_keys, list)
    assert isinstance(journey_app.imagetypes_click_order, list)


def test_fill_lb_gen_for_camera_shows_labels_with_position(
        journey_app, tmp_xml_multi):
    """_fill_lb_gen_for_camera('MULTI') zeigt die Labels MIT Positions-
    Nummer in der Listbox ('JPEG (1)', 'RAW (2)', 'VIDEO (3)').

    Das ist der Sinn von _update_lb_gen_labels: der Anwender sieht,
    in welcher Reihenfolge er die Typen angeklickt hat."""
    _make_multi_known(journey_app)

    journey_app._fill_lb_gen_for_camera("MULTI")

    entries = journey_app.lb_gen.get(0, "end")
    assert "JPEG (1)" in entries, f"Entries: {entries}"
    assert "RAW (2)" in entries, f"Entries: {entries}"
    assert "VIDEO (3)" in entries, f"Entries: {entries}"

    # Alle selektiert (Anzahl, nicht Inhalt)
    selection = journey_app.lb_gen.curselection()
    assert len(selection) == len(entries), (
        f"erwartet {len(entries)} selektierte, "
        f"tatsaechlich {len(selection)}")


def test_fill_lb_gen_for_camera_populates_keys_without_position(
        journey_app, tmp_xml_multi):
    """dict_gen_files_keys haelt die REINEN Typnamen (ohne Positions-
    nummer). Die Anzeige-Form lebt nur in der Listbox."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")

    keys = journey_app.dict_gen_files_keys
    assert "JPEG" in keys, f"keys: {keys}"
    assert "RAW" in keys, f"keys: {keys}"
    assert "VIDEO" in keys, f"keys: {keys}"
    # und keine Positions-Nummern in den Schluesseln
    for k in keys:
        assert "(" not in k, f"Positions-Nummer in key: {k!r}"


def test_fill_lb_gen_for_camera_empty_for_unknown(journey_app):
    """Unbekannte Kamera: lb_gen bleibt leer, keine Exception."""
    journey_app._fill_lb_gen_for_camera("GIBTSNICHT")
    assert journey_app.lb_gen.size() == 0


def test_fill_lb_gen_sets_click_order(journey_app, tmp_xml_multi):
    """Nach dem Fuellen entspricht die Klick-Reihenfolge der Listen-Reihenfolge."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")

    n = len(journey_app.dict_gen_files_keys)
    assert journey_app.imagetypes_click_order == list(range(n))


# ======================================================================
# BLOCK 1b: _get_selected_types
# ======================================================================
def test_get_selected_types_all(journey_app, tmp_xml_multi):
    """Alle selektiert: alle Typen in Klick-Reihenfolge zurueck."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")

    types = journey_app._get_selected_types()
    assert set(types) == {"JPEG", "RAW", "VIDEO"}


def test_get_selected_types_subset(journey_app, tmp_xml_multi):
    """Nur zwei selektiert: nur die zwei zurueck."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")

    keys = journey_app.dict_gen_files_keys
    i_jpeg = keys.index("JPEG")
    i_raw = keys.index("RAW")
    journey_app.lb_gen.selection_clear(0, "end")
    journey_app.lb_gen.selection_set(i_jpeg)
    journey_app.lb_gen.selection_set(i_raw)
    journey_app.imagetypes_click_order = [i_jpeg, i_raw]

    types = journey_app._get_selected_types()
    assert set(types) == {"JPEG", "RAW"}
    assert len(types) == 2


def test_get_selected_types_none(journey_app, tmp_xml_multi):
    """Nichts selektiert: leere Liste."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")
    journey_app.lb_gen.selection_clear(0, "end")
    journey_app.imagetypes_click_order = []

    assert journey_app._get_selected_types() == []


def test_get_selected_types_click_order_respected(journey_app, tmp_xml_multi):
    """Klick-Reihenfolge: RAW vor JPEG in imagetypes_click_order -> zuerst RAW."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")

    keys = journey_app.dict_gen_files_keys
    i_jpeg = keys.index("JPEG")
    i_raw = keys.index("RAW")
    journey_app.lb_gen.selection_clear(0, "end")
    journey_app.lb_gen.selection_set(i_jpeg)
    journey_app.lb_gen.selection_set(i_raw)
    journey_app.imagetypes_click_order = [i_raw, i_jpeg]   # RAW zuerst geklickt

    types = journey_app._get_selected_types()
    assert types == ["RAW", "JPEG"]


def test_get_selected_types_fallback_for_inconsistent_order(
        journey_app, tmp_xml_multi):
    """Wenn imagetypes_click_order einen Index nicht enthaelt, aber die
    Auswahl schon, wird der Index am Ende angehaengt (Fallback)."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")

    keys = journey_app.dict_gen_files_keys
    i_jpeg = keys.index("JPEG")
    i_raw = keys.index("RAW")
    journey_app.lb_gen.selection_clear(0, "end")
    journey_app.lb_gen.selection_set(i_jpeg)
    journey_app.lb_gen.selection_set(i_raw)
    # Klick-Order kennt nur JPEG - RAW wird per Fallback angehaengt
    journey_app.imagetypes_click_order = [i_jpeg]

    types = journey_app._get_selected_types()
    assert types[0] == "JPEG"        # aus click_order
    assert "RAW" in types             # per Fallback
    assert len(types) == 2


# ======================================================================
# BLOCK 2: handle_camera_changed
# ======================================================================
def test_camera_changed_handler_is_bound(journey_app):
    """init() bindet handle_camera_changed an CameraChangedEvent."""
    listeners = tools.Globals.eventManager.listeners.get(
        "CameraChangedEvent", [])
    assert listeners, "init() hat keinen CameraChangedEvent-Listener gebunden"
    # Mindestens einer gehoert zu journey_app
    assert any(
        getattr(cb, "__self__", None) is journey_app
        for cb in listeners
    )


def test_camera_changed_triggers_generate_when_camera_matches(
        journey_app, monkeypatch):
    """event.camera == o_camera -> generate() wird aufgerufen."""
    journey_app.o_camera.delete(0, "end")
    journey_app.o_camera.insert(0, "MULTI")
    calls = []
    monkeypatch.setattr(journey_app, "generate",
                        lambda *a, **kw: calls.append(a))

    ev = tools.CameraChangedEvent("MULTI", source=object())
    journey_app.handle_camera_changed(ev)

    assert calls == [()], f"generate wurde {len(calls)}x aufgerufen, erwartet 1x"


def test_camera_changed_does_not_trigger_when_camera_differs(
        journey_app, monkeypatch):
    """event.camera != o_camera -> generate() wird NICHT aufgerufen."""
    journey_app.o_camera.delete(0, "end")
    journey_app.o_camera.insert(0, "MULTI")
    calls = []
    monkeypatch.setattr(journey_app, "generate",
                        lambda *a, **kw: calls.append(a))

    ev = tools.CameraChangedEvent("OTHER", source=object())
    journey_app.handle_camera_changed(ev)

    assert calls == [], "generate darf bei anderer Kamera nicht laufen"


def test_camera_changed_reloads_camera_data(journey_app, monkeypatch):
    """handle_camera_changed ruft get_camera_xml(camera=thiscamera) neu auf."""
    journey_app.o_camera.delete(0, "end")
    journey_app.o_camera.insert(0, "MULTI")
    calls = []
    monkeypatch.setattr(journey_app, "get_camera_xml",
                        lambda *a, **kw: (calls.append(kw) or
                                          ({}, {}, {})))
    monkeypatch.setattr(journey_app, "generate", lambda *a, **kw: None)

    ev = tools.CameraChangedEvent("MULTI", source=object())
    journey_app.handle_camera_changed(ev)

    assert calls == [{"camera": "MULTI"}]


def test_camera_changed_same_source_no_special_case(journey_app, monkeypatch):
    """handle_camera_changed prueft event.source NICHT - auch ein
    Self-Event mit passender Kamera triggert generate(). Der Re-Entry-
    Schutz kommt von generate() selbst (Block 3)."""
    journey_app.o_camera.delete(0, "end")
    journey_app.o_camera.insert(0, "MULTI")
    calls = []
    monkeypatch.setattr(journey_app, "generate",
                        lambda *a, **kw: calls.append(a))

    ev = tools.CameraChangedEvent("MULTI", source=journey_app)
    journey_app.handle_camera_changed(ev)

    assert len(calls) == 1


# ======================================================================
# BLOCK 3: generate-Re-Entry-Schutz
# ======================================================================
def test_generate_blocks_reentry(journey_app, monkeypatch):
    """Zweiter generate()-Aufruf waehrend _generate_in_progress=True
    wird ignoriert (return None), _generate_impl wird nur einmal gerufen."""
    journey_app._generate_in_progress = False
    impl_calls = []

    def fake_impl(*args, **kwargs):
        impl_calls.append((args, kwargs))
        return "result"

    monkeypatch.setattr(journey_app, "_generate_impl", fake_impl)

    r1 = journey_app.generate()
    assert r1 == "result"
    assert len(impl_calls) == 1

    # Zweiter Aufruf, waehrend _generate_in_progress=True (simuliert Re-Entry):
    journey_app._generate_in_progress = True
    r2 = journey_app.generate()
    assert r2 is None
    assert len(impl_calls) == 1, "generate-Re-Entry wurde nicht geblockt"


def test_generate_resets_in_progress_on_exception(
        journey_app, monkeypatch):
    """Auch wenn _generate_impl wirft, wird _generate_in_progress im
    finally zurueckgesetzt."""
    journey_app._generate_in_progress = False

    def boom(*args, **kwargs):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(journey_app, "_generate_impl", boom)

    with pytest.raises(RuntimeError):
        journey_app.generate()
    assert journey_app._generate_in_progress is False


def test_generate_sets_flag_during_impl(journey_app, monkeypatch):
    """Waehrend _generate_impl laeuft, ist _generate_in_progress True."""
    journey_app._generate_in_progress = False
    seen = []

    def fake_impl(*args, **kwargs):
        seen.append(journey_app._generate_in_progress)
        return None

    monkeypatch.setattr(journey_app, "_generate_impl", fake_impl)
    journey_app.generate()
    assert seen == [True]
    assert journey_app._generate_in_progress is False


# ======================================================================
# BLOCK 3: state_gen_required
# ======================================================================
def test_state_gen_required_takes_no_argument(journey_app):
    """Signatur: state_gen_required(self) - keine Event-Argumente."""
    journey_app.state_gen_required()


def test_state_gen_required_clears_display_data(journey_app):
    """state_gen_required raeumt die Display-Daten fuer Globals.imagetype
    weg (Commit d76faf2: nach Cancel soll der naechste Generate frisch scannen)."""
    old_imagetype = tools.Globals.imagetype
    tools.Globals.imagetype = "JPEG"
    try:
        journey_app.dict_source_target = {"JPEG": {"a": "b"}}
        journey_app.dict_source_target_jpeg = {"JPEG": {"a": "b"}}
        journey_app.dict_source_target_tooold = {"JPEG": {"a": "b"}}
        journey_app.dict_suffixes_count = {"JPEG": {"jpg": 1}}
        journey_app.dict_relpath = {"JPEG": {"a": "b"}}
        journey_app.dict_gen_files = {"JPEG": {}}
        journey_app.dict_gen_files_delete = {"JPEG": {}}
        journey_app.dict_gen_files_delrelpath = {"JPEG": {}}
        journey_app.dict_sort_method = {"JPEG": "1"}
        tools.Globals.dict_duplicates = {"JPEG": {}}

        journey_app.state_gen_required()

        assert "JPEG" not in journey_app.dict_source_target
        assert "JPEG" not in journey_app.dict_source_target_jpeg
        assert "JPEG" not in journey_app.dict_source_target_tooold
        assert "JPEG" not in journey_app.dict_suffixes_count
        assert "JPEG" not in journey_app.dict_relpath
        assert "JPEG" not in journey_app.dict_gen_files
        assert "JPEG" not in journey_app.dict_gen_files_delete
        assert "JPEG" not in journey_app.dict_gen_files_delrelpath
        assert "JPEG" not in journey_app.dict_sort_method
        assert "JPEG" not in tools.Globals.dict_duplicates
    finally:
        tools.Globals.imagetype = old_imagetype


def test_state_gen_required_does_not_clear_lb_gen(journey_app, tmp_xml_multi):
    """Kernaussage: lb_gen bleibt UNVERAENDERT (ist Generate-Eingabe,
    darf durch Options-Aenderungen nicht verloren gehen)."""
    _make_multi_known(journey_app)
    journey_app._fill_lb_gen_for_camera("MULTI")

    before = journey_app.lb_gen.get(0, "end")
    assert before, "lb_gen sollte nach fill nicht leer sein"

    journey_app.state_gen_required()

    after = journey_app.lb_gen.get(0, "end")
    assert after == before, "lb_gen darf von state_gen_required nicht geleert werden"


def test_state_gen_required_sets_generated_false(journey_app):
    """Globals.generated wird auf False gesetzt."""
    tools.Globals.generated = True
    try:
        journey_app.state_gen_required()
        assert tools.Globals.generated is False
    finally:
        tools.Globals.generated = False


def test_state_gen_required_disables_buttons(journey_app):
    """Alle Folge-Buttons werden disabled."""
    journey_app.state_gen_required()

    for btn in (journey_app.button_undo, journey_app.button_redo,
                journey_app.button_exclude, journey_app.button_include,
                journey_app.button_include_sel, journey_app.button_exclude_sel,
                journey_app.button_show_sel, journey_app.button_print_sel,
                journey_app.button_exec, journey_app.button_duplicates):
        state = str(btn.cget("state"))
        assert state == "disabled", (
            f"{btn} ist nicht disabled, sondern {state}")


def test_state_gen_required_idempotent(journey_app):
    """Zweifacher Aufruf: keine Exception, gleicher Zustand."""
    journey_app.state_gen_required()
    journey_app.state_gen_required()
    assert tools.Globals.generated is False