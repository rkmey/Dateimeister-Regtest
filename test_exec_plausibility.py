# -*- coding: utf-8 -*-
"""
test_exec_plausibility.py - Regressionstests fuer die Plausibilitaetspruefung
in Dateimeister_exec.MyExecWindow.

Was abgesichert wird (Commits 0c396a9, 5636d3b):
    * count_expected_copies: Anzahl, neue, ueberschriebene
    * count_expected_copies: EXCLUDE-Quellen werden abgezogen, ohne die
      Zieldaten zu veraendern (wiederholte Aufrufe liefern dasselbe)
    * Zaehlung wird 0, wenn alle Quellen eines Ziels ausgeschlossen sind
    * count_expected_deletions: nur existierende Zieldateien
    * count_missing_copy_sources: fehlende Quelldateien werden gezaehlt
    * get_copy_targets: gemeinsame Basis von copies und deletions
    * collect_expectation (copy): Text + Daten enthalten expected/new/
      override/missing_sources/override_stats/copy_pairs
    * collect_expectation (delete): Text + Daten enthalten expected_deletions
    * verify_expectation (copy): Met/unmet mit size/mtime-Vergleich
    * verify_expectation (delete): Dateien, die nicht geloescht wurden,
      werden gemeldet
    * collect_expectation ist eine PURE Funktion (kein self-Zugriff):
      exec_handler weist das Ergebnis self._expectation_text/_data zu

Wichtig zum Testaufbau:
    Die Zaehl-Logik haengt an Globals.imagetype und
    Globals.dict_thumbnails[imagetype]. Beides wird in Fixtures gesetzt
    und zurueckgesetzt. Die drei dict_*-Parameter (dict_target_count,
    dict_source_target) gehen direkt in den MyExecWindow-Konstruktor.

    exec_handler() selbst wird NICHT getestet - das machen test_exec.py
    (Stub) und test_exec_effects.py (Windows-only). Hier geht es um die
    Plausibilitaetspruefung, die vor und nach exec_handler laeuft.
    Die Zuweisung self._expectation_text/_data passiert im exec_handler,
    NICHT in collect_expectation (siehe test_collect_expectation_is_pure).

Voraussetzung:
    Keine echten cmd-Skripte, kein subprocess.Popen. Die Tests rufen die
    Zaehl- und Textmethoden direkt auf.
"""

import os

import pytest

import tools
import Dateimeister_exec as DE


# ======================================================================
# Fixtures: Globals setzen / zuruecksetzen
# ======================================================================
@pytest.fixture
def globals_imagetype_jpeg():
    """Setzt Globals.imagetype auf 'JPEG', stellt den alten Wert wieder her."""
    old = tools.Globals.imagetype
    tools.Globals.imagetype = "JPEG"
    try:
        yield "JPEG"
    finally:
        tools.Globals.imagetype = old


@pytest.fixture
def globals_thumbnails_jpeg():
    """Setzt Globals.dict_thumbnails['JPEG'] auf ein leeres dict, stellt
    den alten Wert wieder her. Tests koennen es befuellen."""
    old_thumbnails = tools.Globals.dict_thumbnails
    old_jpeg = old_thumbnails.get("JPEG") if isinstance(old_thumbnails, dict) else None
    tools.Globals.dict_thumbnails = dict(old_thumbnails) if old_thumbnails else {}
    tools.Globals.dict_thumbnails["JPEG"] = {}
    try:
        yield tools.Globals.dict_thumbnails["JPEG"]
    finally:
        tools.Globals.dict_thumbnails = old_thumbnails


# ======================================================================
# MiniThumbnail mit steuerbarem State (unabhaengig von conftest)
# ======================================================================
class _StateThumbnail:
    """Minimaler Thumbnail-Ersatz: nur getState() wird gebraucht."""
    def __init__(self, state):
        self._state = state

    def getState(self):
        return self._state


# ======================================================================
# Fixtures: Sandbox-Dateien
# ======================================================================
@pytest.fixture
def src_files(sandbox):
    """Drei Quelldateien (existieren wirklich)."""
    paths = []
    for i in range(3):
        p = os.path.join(sandbox.images, f"src_{i}.jpg")
        with open(p, "wb") as f:
            f.write(b"x")
        paths.append(p)
    return paths


@pytest.fixture
def target_files(sandbox):
    """Drei Zieldateien (existieren wirklich, damit override != new)."""
    paths = []
    for i in range(3):
        p = os.path.join(sandbox.images, f"tgt_{i}.jpg")
        with open(p, "wb") as f:
            f.write(b"x")
        paths.append(p)
    return paths


# ======================================================================
# Factory: MyExecWindow mit custom dicts
# ======================================================================
@pytest.fixture
def make_exec_window(tk_root, sandbox):
    """Factory, die ein MyExecWindow mit den uebergebenen dicts baut und
    im Teardown schliesst.

    Verwendet minimale Cmd-Skripte, damit der Konstruktor-Pfad
    (script_select etc.) nicht scheitert. Die Plausibilitaetspruefung
    selbst greift nicht auf die Skripte zu.
    """
    cmd_dir = os.path.join(sandbox.datadir, "daten", "cmd")
    os.makedirs(cmd_dir, exist_ok=True)
    copy_script = os.path.join(cmd_dir, "_copy.cmd")
    delete_script = os.path.join(cmd_dir, "_delete.cmd")
    delrelpath_script = os.path.join(cmd_dir, "_delrelpath.cmd")
    for p in (copy_script, delete_script, delrelpath_script):
        with open(p, "w", encoding="latin-1") as f:
            f.write("@echo off\r\n")

    created = []

    def _make(dict_target_count=None, dict_source_target=None, dup_key=None):
        win = DE.MyExecWindow(
            pmain=None,
            datadir=sandbox.datadir,
            cmd_files_subdir="daten/cmd",
            imagetype="JPEG",
            dict_target_count=dict_target_count or {},
            dict_source_target=dict_source_target or {},
            dup_key=dup_key or (lambda p: p),
            copyscript=copy_script,
            deletescript=delete_script,
            delrelpathscript=delrelpath_script,
        )
        created.append(win)
        return win

    try:
        yield _make
    finally:
        for win in created:
            try:
                win.close_handler()
            except Exception:
                pass


# ======================================================================
# get_copy_targets: gemeinsame Basis von copies und deletions
# ======================================================================
def test_get_copy_targets_without_excludes(make_exec_window):
    """Ohne excludes: 1:1 Kopie von dict_target_count['JPEG']."""
    win = make_exec_window(
        dict_target_count={"JPEG": {"t1": 1, "t2": 2}},
    )
    result = win.get_copy_targets("JPEG")
    assert result == {"t1": 1, "t2": 2}


def test_get_copy_targets_subtracts_excluded_sources(
        make_exec_window, globals_imagetype_jpeg, globals_thumbnails_jpeg, sandbox):
    """Eine EXCLUDE-Quelle reduziert den Zaehler ihres Ziels um 1."""
    src_a = os.path.join(sandbox.images, "src_a.jpg")
    src_b = os.path.join(sandbox.images, "src_b.jpg")
    tgt = os.path.join(sandbox.images, "tgt.jpg")

    # src_a -> tgt, src_b -> tgt : zwei Quellen fuer dasselbe Ziel
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 2}},
        dict_source_target={"JPEG": {src_a: tgt, src_b: tgt}},
    )
    globals_thumbnails_jpeg[src_a] = _StateThumbnail(tools.EXCLUDE)
    globals_thumbnails_jpeg[src_b] = _StateThumbnail(tools.INCLUDE)

    result = win.get_copy_targets("JPEG")
    assert result == {tgt: 1}


def test_get_copy_targets_does_not_mutate_base(
        make_exec_window, globals_imagetype_jpeg, globals_thumbnails_jpeg, sandbox):
    """Wiederholte Aufrufe liefern dasselbe; der Original-Dict bleibt
    unveraendert."""
    src = os.path.join(sandbox.images, "src.jpg")
    tgt = os.path.join(sandbox.images, "tgt.jpg")
    base = {tgt: 2}
    win = make_exec_window(
        dict_target_count={"JPEG": base},
        dict_source_target={"JPEG": {src: tgt}},
    )
    globals_thumbnails_jpeg[src] = _StateThumbnail(tools.EXCLUDE)

    assert win.get_copy_targets("JPEG") == {tgt: 1}
    assert win.get_copy_targets("JPEG") == {tgt: 1}   # gleiches Ergebnis
    assert base == {tgt: 2}                            # Original unangetastet


# ======================================================================
# count_expected_copies
# ======================================================================
def test_count_expected_copies_all_new(make_exec_window, target_files, sandbox):
    """Drei Ziele existieren nicht: 3 expected, 0 override, 3 new."""
    target_paths = [
        os.path.join(sandbox.images, f"neu_{i}.jpg")
        for i in range(3)
    ]
    win = make_exec_window(
        dict_target_count={"JPEG": {t: 1 for t in target_paths}},
    )
    num_expected, num_override, num_new = win.count_expected_copies("JPEG")
    assert num_expected == 3
    assert num_override == 0
    assert num_new == 3


def test_count_expected_copies_all_override(make_exec_window, target_files):
    """Drei Ziele existieren: 3 expected, 3 override, 0 new."""
    win = make_exec_window(
        dict_target_count={"JPEG": {t: 1 for t in target_files}},
    )
    num_expected, num_override, num_new = win.count_expected_copies("JPEG")
    assert num_expected == 3
    assert num_override == 3
    assert num_new == 0


def test_count_expected_copies_mixed(make_exec_window, target_files, sandbox):
    """Ein existierendes + zwei neue Ziele: 3 expected, 1 override, 2 new."""
    new_paths = [
        os.path.join(sandbox.images, f"neu_{i}.jpg") for i in range(2)
    ]
    all_targets = [target_files[0]] + new_paths
    win = make_exec_window(
        dict_target_count={"JPEG": {t: 1 for t in all_targets}},
    )
    num_expected, num_override, num_new = win.count_expected_copies("JPEG")
    assert num_expected == 3
    assert num_override == 1
    assert num_new == 2


def test_count_expected_copies_empty_dict(make_exec_window):
    """Kein Ziel: 0/0/0."""
    win = make_exec_window(dict_target_count={"JPEG": {}})
    num_expected, num_override, num_new = win.count_expected_copies("JPEG")
    assert (num_expected, num_override, num_new) == (0, 0, 0)


def test_count_expected_copies_missing_imagetype(make_exec_window):
    """imagetype ist in dict_target_count nicht vorhanden: 0/0/0."""
    win = make_exec_window(dict_target_count={"ANDERER": {"x": 1}})
    num_expected, num_override, num_new = win.count_expected_copies("JPEG")
    assert (num_expected, num_override, num_new) == (0, 0, 0)


# ======================================================================
# count_expected_copies: EXCLUDE-Subtraktion
# ======================================================================
def test_count_expected_copies_target_becomes_zero(
        make_exec_window, globals_imagetype_jpeg, globals_thumbnails_jpeg, sandbox):
    """Ein Ziel mit 1 Quelle, Quelle excluded -> Zaehler wird 0 ->
    expected sinkt um 1. Der Zielpfad verschwindet aus new/override."""
    src = os.path.join(sandbox.images, "src.jpg")
    tgt = os.path.join(sandbox.images, "tgt_neu.jpg")
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 1}},
        dict_source_target={"JPEG": {src: tgt}},
    )
    globals_thumbnails_jpeg[src] = _StateThumbnail(tools.EXCLUDE)

    num_expected, num_override, num_new = win.count_expected_copies("JPEG")
    # counts = {tgt: 0} -> num_expected = 1 - 1 = 0
    assert num_expected == 0
    assert num_override == 0
    assert num_new == 0


def test_count_expected_copies_target_still_positive_after_exclude(
        make_exec_window, globals_imagetype_jpeg, globals_thumbnails_jpeg, sandbox):
    """Ein Ziel mit 2 Quellen, eine excluded -> Zaehler wird 1, expected
    sinkt um 0, das Ziel bleibt in new/override."""
    src_a = os.path.join(sandbox.images, "src_a.jpg")
    src_b = os.path.join(sandbox.images, "src_b.jpg")
    tgt = os.path.join(sandbox.images, "tgt_neu.jpg")
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 2}},
        dict_source_target={"JPEG": {src_a: tgt, src_b: tgt}},
    )
    globals_thumbnails_jpeg[src_a] = _StateThumbnail(tools.EXCLUDE)
    globals_thumbnails_jpeg[src_b] = _StateThumbnail(tools.INCLUDE)

    num_expected, num_override, num_new = win.count_expected_copies("JPEG")
    assert num_expected == 1
    assert num_override == 0
    assert num_new == 1


# ======================================================================
# count_missing_copy_sources
# ======================================================================
def test_count_missing_copy_sources_all_present(
        make_exec_window, globals_imagetype_jpeg, src_files):
    """Alle Quellen existieren: 0 fehlend."""
    src_target = {s: os.path.join(os.path.dirname(s), "tgt.jpg") for s in src_files}
    win = make_exec_window(dict_source_target={"JPEG": src_target})
    assert win.count_missing_copy_sources("JPEG") == 0


def test_count_missing_copy_sources_one_missing(
        make_exec_window, globals_imagetype_jpeg, src_files, sandbox):
    """Eine der drei Quellen fehlt: 1 fehlend."""
    missing = os.path.join(sandbox.images, "fehlt.jpg")
    src_target = {
        src_files[0]: "tgt.jpg",
        missing: "tgt.jpg",
        src_files[1]: "tgt.jpg",
    }
    win = make_exec_window(dict_source_target={"JPEG": src_target})
    assert win.count_missing_copy_sources("JPEG") == 1


def test_count_missing_copy_sources_empty(make_exec_window):
    """Keine Quellen: 0."""
    win = make_exec_window(dict_source_target={"JPEG": {}})
    assert win.count_missing_copy_sources("JPEG") == 0


# ======================================================================
# count_expected_deletions
# ======================================================================
def test_count_expected_deletions_only_existing(
        make_exec_window, target_files, sandbox):
    """Von drei Zielen existiert eines: 1 expected deletion."""
    new_path = os.path.join(sandbox.images, "neu_geloescht.jpg")
    win = make_exec_window(
        dict_target_count={"JPEG": {target_files[0]: 1, new_path: 1}},
    )
    result = win.count_expected_deletions("JPEG")
    assert result == [target_files[0]]


def test_count_expected_deletions_respects_excludes(
        make_exec_window, globals_imagetype_jpeg, globals_thumbnails_jpeg,
        target_files, sandbox):
    """Ziel mit 2 Quellen, eine excluded -> Zaehler=1, Ziel noch expected.
    Ziel mit 1 Quelle, Quelle excluded -> Zaehler=0, NICHT expected."""
    src_a = os.path.join(sandbox.images, "src_a.jpg")
    src_b = os.path.join(sandbox.images, "src_b.jpg")
    tgt_a = target_files[0]  # 2 Quellen, 1 excluded
    tgt_b = target_files[1]  # 1 Quelle, excluded
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt_a: 2, tgt_b: 1}},
        dict_source_target={"JPEG": {src_a: tgt_a, src_b: tgt_b}},
    )
    globals_thumbnails_jpeg[src_a] = _StateThumbnail(tools.EXCLUDE)
    globals_thumbnails_jpeg[src_b] = _StateThumbnail(tools.EXCLUDE)

    result = win.count_expected_deletions("JPEG")
    assert result == [tgt_a]   # tgt_b ist count 0 -> nicht in Liste


def test_count_expected_deletions_empty(make_exec_window):
    """Keine Ziele: leere Liste."""
    win = make_exec_window(dict_target_count={"JPEG": {}})
    assert win.count_expected_deletions("JPEG") == []


# ======================================================================
# collect_expectation - Text- und Daten-Format
# ======================================================================
def test_collect_expectation_copy_text(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """Text nennt expected/new/override/missing_sources."""
    tgt_neu = os.path.join(sandbox.images, "neu.jpg")
    win = make_exec_window(dict_target_count={"JPEG": {tgt_neu: 1}})
    win.action = "copy"

    text, data = win.collect_expectation("dummy.cmd")
    assert "Expected copies (JPEG)" in text
    assert "1 new" in text
    assert "0 overwritten" in text
    assert "0 source file(s) already missing" in text
    assert data["expected"] == 1
    assert data["new"] == 1
    assert data["override"] == 0
    assert data["missing_sources"] == 0


def test_collect_expectation_copy_with_override(
        make_exec_window, globals_imagetype_jpeg, target_files):
    """Vorhandenes Ziel: override = 1, override_stats enthaelt mtime/size."""
    win = make_exec_window(dict_target_count={"JPEG": {target_files[0]: 1}})
    win.action = "copy"

    text, data = win.collect_expectation("dummy.cmd")
    assert "1 overwritten" in text
    assert target_files[0] in data["override_stats"]
    mtime, size = data["override_stats"][target_files[0]]
    assert size == 1  # wir haben 1 Byte 'x' geschrieben
    assert isinstance(mtime, float)


def test_collect_expectation_copy_with_missing_source(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """Fehlende Quelle: missing_sources = 1."""
    tgt = os.path.join(sandbox.images, "tgt.jpg")
    missing_src = os.path.join(sandbox.images, "fehlt.jpg")
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 1}},
        dict_source_target={"JPEG": {missing_src: tgt}},
    )
    win.action = "copy"

    text, data = win.collect_expectation("dummy.cmd")
    assert "1 source file(s) already missing" in text
    assert data["missing_sources"] == 1


def test_collect_expectation_copy_pairs_exclude_respected(
        make_exec_window, globals_imagetype_jpeg, globals_thumbnails_jpeg,
        src_files, sandbox):
    """copy_pairs enthaelt nur nicht-excludierte Quellen."""
    tgt = os.path.join(sandbox.images, "tgt.jpg")
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 2}},
        dict_source_target={
            "JPEG": {src_files[0]: tgt, src_files[1]: tgt},
        },
    )
    globals_thumbnails_jpeg[src_files[0]] = _StateThumbnail(tools.EXCLUDE)
    globals_thumbnails_jpeg[src_files[1]] = _StateThumbnail(tools.INCLUDE)
    win.action = "copy"

    _, data = win.collect_expectation("dummy.cmd")
    pairs_srcs = [src for src, _tgt in data["copy_pairs"]]
    assert pairs_srcs == [src_files[1]]   # nur die nicht-excludierte


def test_collect_expectation_delete_text(
        make_exec_window, globals_imagetype_jpeg, target_files):
    """Delete: Text nennt die Anzahl existierender Dateien, Daten
    enthalten die Liste."""
    win = make_exec_window(
        dict_target_count={"JPEG": {target_files[0]: 1, target_files[1]: 1}},
    )
    win.action = "delete"

    text, data = win.collect_expectation("dummy.cmd")
    assert "Expected deletions (JPEG): 2" in text
    assert "will be deleted" in text
    assert sorted(data["expected_deletions"]) == sorted(target_files[:2])


def test_collect_expectation_is_pure(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """collect_expectation() ist eine PURE Funktion: sie gibt (text, data)
    zurueck und aendert self NICHT.

    Die Zuweisung self._expectation_text/_data passiert im Aufrufer
    (exec_handler). Diesen Unterschied bewusst testen: sonst koennte ein
    spaeterer Refactor die Zuweisung in collect_expectation verschieben,
    und der naechste Leser wuerde verwirrt.

    History: der erste Entwurf dieses Tests pruefte das Gegenteil
    (self._expectation_text == text) und schlug fehl. Der Fehlschlag
    war korrekt - collect_expectation ist pure. Der Test prueft jetzt
    die tatsaechliche API-Garantie.
    """
    tgt = os.path.join(sandbox.images, "neu.jpg")
    win = make_exec_window(dict_target_count={"JPEG": {tgt: 1}})
    win.action = "copy"

    # Vor dem Aufruf: die Attribute sind leer (aus __init__)
    assert win._expectation_text == ""
    assert win._expectation_data == {}

    text, data = win.collect_expectation("dummy.cmd")

    # Rueckgabewerte korrekt
    assert text != ""
    assert data["expected"] == 1

    # self-Attribute UNVERAENDERT (pure Funktion)
    assert win._expectation_text == "", (
        "collect_expectation hat self._expectation_text gesetzt - "
        "das sollte der exec_handler machen, damit die Funktion pure bleibt")
    assert win._expectation_data == {}, (
        "collect_expectation hat self._expectation_data gesetzt - "
        "das sollte der exec_handler machen")


# ======================================================================
# verify_expectation - copy
# ======================================================================
def test_verify_expectation_copy_met(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """Quelle und Ziel existieren mit gleicher Groesse:
    'expectation met'."""
    src = os.path.join(sandbox.images, "src.jpg")
    tgt = os.path.join(sandbox.images, "tgt.jpg")
    with open(src, "wb") as f:
        f.write(b"AAA")
    with open(tgt, "wb") as f:
        f.write(b"AAA")
    os.utime(src, (1000, 1000))
    os.utime(tgt, (1000, 1000))

    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 1}},
        dict_source_target={"JPEG": {src: tgt}},
    )
    win.action = "copy"
    win._expectation_data = {
        "expected": 1,
        "new": 1,
        "override": 0,
        "missing_sources": 0,
        "override_stats": {},
        "copy_pairs": [(src, tgt)],
    }
    text = win.verify_expectation()
    assert "expectation met" in text
    assert "size mismatch" not in text or "0 size mismatch" in text


def test_verify_expectation_copy_size_mismatch(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """Ziel hat andere Groesse als Quelle: 'expectation NOT met',
    Details enthalten den Pfad."""
    src = os.path.join(sandbox.images, "src.jpg")
    tgt = os.path.join(sandbox.images, "tgt.jpg")
    with open(src, "wb") as f:
        f.write(b"AAA")
    with open(tgt, "wb") as f:
        f.write(b"AA")   # kuerzer -> truncated
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 1}},
        dict_source_target={"JPEG": {src: tgt}},
    )
    win.action = "copy"
    win._expectation_data = {
        "expected": 1, "new": 0, "override": 1,
        "missing_sources": 0, "override_stats": {},
        "copy_pairs": [(src, tgt)],
    }
    text = win.verify_expectation()
    assert "expectation NOT met" in text
    assert tgt in text
    assert "size" in text


def test_verify_expectation_copy_missing_target(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """Ziel fehlt komplett: 'expectation NOT met'."""
    src = os.path.join(sandbox.images, "src.jpg")
    tgt = os.path.join(sandbox.images, "gibtsnicht.jpg")
    with open(src, "wb") as f:
        f.write(b"AAA")
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 1}},
        dict_source_target={"JPEG": {src: tgt}},
    )
    win.action = "copy"
    win._expectation_data = {
        "expected": 1, "new": 1, "override": 0,
        "missing_sources": 0, "override_stats": {},
        "copy_pairs": [(src, tgt)],
    }
    text = win.verify_expectation()
    assert "expectation NOT met" in text


def test_verify_expectation_copy_mtime_mismatch(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """Gleiche Groesse, aber mtime weicht > 2s ab: mtime_mismatch."""
    src = os.path.join(sandbox.images, "src.jpg")
    tgt = os.path.join(sandbox.images, "tgt.jpg")
    with open(src, "wb") as f:
        f.write(b"AAA")
    with open(tgt, "wb") as f:
        f.write(b"AAA")
    os.utime(src, (1000, 1000))
    os.utime(tgt, (1010, 1010))   # 10s spaeter
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 1}},
        dict_source_target={"JPEG": {src: tgt}},
    )
    win.action = "copy"
    win._expectation_data = {
        "expected": 1, "new": 0, "override": 1,
        "missing_sources": 0, "override_stats": {},
        "copy_pairs": [(src, tgt)],
    }
    text = win.verify_expectation()
    assert "mtime mismatch" in text.lower() or "NOT met" in text


# ======================================================================
# verify_expectation - delete
# ======================================================================
def test_verify_expectation_delete_all_gone(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """Erwartete Dateien existieren nicht mehr: met."""
    tgt = os.path.join(sandbox.images, "geloescht.jpg")
    # existiert absichtlich nicht
    win = make_exec_window()
    win.action = "delete"
    win._expectation_data = {"expected_deletions": [tgt]}
    text = win.verify_expectation()
    assert "expectation met" in text
    assert "1 of 1" in text


def test_verify_expectation_delete_some_left(
        make_exec_window, globals_imagetype_jpeg, target_files):
    """Eine der zwei erwarteten Dateien existiert noch: NOT met, mit
    Pfad in der Ausgabe."""
    win = make_exec_window()
    win.action = "delete"
    win._expectation_data = {"expected_deletions": [target_files[0], target_files[1]]}
    text = win.verify_expectation()
    assert "expectation NOT met" in text
    assert "not deleted:" in text
    assert target_files[0] in text


# ======================================================================
# Zusammenspiel: collect -> verify
# ======================================================================
def test_collect_then_verify_copy_round_trip(
        make_exec_window, globals_imagetype_jpeg, sandbox):
    """collect_expectation baut Daten, die verify_expectation direkt
    weiterverwenden kann (Struktur-Kompatibilitaet)."""
    src = os.path.join(sandbox.images, "src.jpg")
    tgt = os.path.join(sandbox.images, "neu.jpg")
    with open(src, "wb") as f:
        f.write(b"AAA")
    # Ziel existiert nicht -> new
    win = make_exec_window(
        dict_target_count={"JPEG": {tgt: 1}},
        dict_source_target={"JPEG": {src: tgt}},
    )
    win.action = "copy"
    _, data = win.collect_expectation("dummy.cmd")
    # Der Aufrufer (exec_handler) wuerde hier zuweisen:
    win._expectation_data = data

    # Zieldatei anlegen, damit verify 'met' sagen kann
    with open(tgt, "wb") as f:
        f.write(b"AAA")
    os.utime(src, (1000, 1000))
    os.utime(tgt, (1000, 1000))

    text = win.verify_expectation()
    assert "expectation met" in text


def test_collect_then_verify_delete_round_trip(
        make_exec_window, globals_imagetype_jpeg, target_files):
    """collect_expectation (delete) -> verify_expectation, Datei
    inzwischen weg: met."""
    win = make_exec_window(
        dict_target_count={"JPEG": {target_files[0]: 1}},
    )
    win.action = "delete"
    _, data = win.collect_expectation("dummy.cmd")
    win._expectation_data = data
    # Die Datei tatsaechlich entfernen (simuliert den delete-Lauf)
    os.remove(target_files[0])

    text = win.verify_expectation()
    assert "expectation met" in text