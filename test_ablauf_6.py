# -*- coding: utf-8 -*-
"""
Ablauftest 6: Recent-Config-Menue und Config-Verwaltung auf dem
Hauptfenster.

Waehrend test_ablauf_5.py den Save/Apply/Generate-from-config-Roundtrip
abdeckt, prueft dieser Ablauf die Verwaltung der gespeicherten Configs:

    1. Zwei Configs mit unterschiedlichen Zustaenden speichern
       (save_config -> update_config_xml -> update_recent_menu)
    2. Recent-Menue: Eintraege nach usedate absteigend, neueste zuerst
    3. recent_config(cfgA) setzt config_file/Titel und wendet die
       Zustaende von cfgA per apply_config auf die Anzeige an
    4. Geloeschte Config-Datei: Recent-Eintrag wird disabled
    5. max_configfiles: mehr Configs speichern als erlaubt -> aelteste
       Eintraege werden aus der Config-XML entfernt, neueste bleibt

Prerequisites:
    * Windows (journey convention like test_ablauf_3/4/5)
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


def _norm_cfg(path):
    """Normalized config path as stored in the config xml
    (forward slashes, lowercase - same convention as update_config_xml)."""
    return re.sub(r"\\", "/", path).lower()


def _pick_two_sources(imagetype):
    """Two sources of the first duplicate target, or None."""
    dupl_dict = tools.Globals.dict_duplicates.get(imagetype, {})
    for _target, sources in sorted(dupl_dict.items()):
        if len(sources) > 1:
            return sorted(sources)[:2]
    return None


def _recent_count(app):
    """Number of entries in the recent config menu."""
    last = app.recentmenu.index("end")
    return 0 if last is None else last + 1


def _find_recent_index(app, norm_path):
    """Index of the recent menu entry whose label contains norm_path."""
    for i in range(_recent_count(app)):
        label = app.recentmenu.entrycget(i, "label")
        if norm_path in label:
            return i
    return None


def _fake_strftime(monkeypatch, start=0):
    """Deterministic, strictly increasing usedate timestamps.

    save_config writes the current second into the config xml; without
    distinct timestamps the recent menu order and the retention trimming
    would depend on ties. The counter makes each save one second newer.
    """
    import Dateimeister_support as DS

    counter = {"n": start}
    real_strftime = DS.strftime

    def _strftime(fmt, tt):
        if fmt == "%Y%m%d-%H:%M:%S":
            counter["n"] += 1
            return "20990101-00:00:%02d" % counter["n"]
        return real_strftime(fmt, tt)

    monkeypatch.setattr(DS, "strftime", _strftime)


def test_journey_recent_config_menu_and_reapply(
        journey_app, journey_dirs, journey_setup, monkeypatch):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. Quelle src1 ausschliessen, Config A speichern.
    3. include all, Quelle src2 ausschliessen, Config B speichern.
    4. Recent-Menue: Config B (neueste) steht oben, Config A darunter,
       beide Eintraege normal.
    5. recent_config(Config A): Titel/config_file gesetzt, Zustaende von
       Config A wieder aktiv (src1 EXCLUDE, src2 INCLUDE).
    6. Config B von der Platte loeschen -> Recent-Eintrag wird disabled.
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
    picked = _pick_two_sources(imagetype)
    if picked is None:
        pytest.skip(
            "Vorrat enthaelt keine Duplikate fuer imagetype=%r; "
            "Ablauf nicht testbar." % (imagetype,)
        )
    src1, src2 = picked
    thumbs = tools.Globals.dict_thumbnails[imagetype]

    # Fresh generate: no config files registered yet -> recent menu empty
    assert _recent_count(app) == 0, (
        "Recent menu should be empty after a fresh generate"
    )
    assert str(app.filemenu.entrycget(DS.MENUITEM_FILE_RECENT, "state")) \
        == "disabled", "Recent cascade should be disabled without configs"

    try:
        _fake_strftime(monkeypatch)

        # --- 1. Config A: src1 excluded ---------------------------------
        app.selection_apply({src1}, src1, None)
        app.exclude_selected()
        cfg_a = _cfg_path(journey_dirs, "ablauf6_cfg_a.xml")
        app.config_file = cfg_a
        app.save_config()
        assert os.path.isfile(cfg_a), "Config A was not written"

        # --- 2. Config B: src2 excluded, src1 included ------------------
        app.button_include_all()
        app.selection_apply({src2}, src2, None)
        app.exclude_selected()
        cfg_b = _cfg_path(journey_dirs, "ablauf6_cfg_b.xml")
        app.config_file = cfg_b
        app.save_config()
        assert os.path.isfile(cfg_b), "Config B was not written"

        # --- 3. Recent menu: newest first --------------------------------
        assert _recent_count(app) == 2, (
            "Recent menu should list both configs, has %d entries"
            % _recent_count(app)
        )
        assert str(app.filemenu.entrycget(DS.MENUITEM_FILE_RECENT, "state")) \
            == "normal", "Recent cascade should be enabled with configs"

        idx_b = _find_recent_index(app, _norm_cfg(cfg_b))
        idx_a = _find_recent_index(app, _norm_cfg(cfg_a))
        assert idx_b is not None and idx_a is not None, (
            "Recent menu does not list both configs: %r"
            % ([app.recentmenu.entrycget(i, "label")
                for i in range(_recent_count(app))],)
        )
        assert idx_b < idx_a, (
            "Newest config should be listed before the older one "
            "(B idx=%d, A idx=%d)" % (idx_b, idx_a)
        )
        assert app.recentmenu.entrycget(idx_a, "state") == "normal", (
            "Existing config A entry should be normal"
        )
        assert app.recentmenu.entrycget(idx_b, "state") == "normal", (
            "Existing config B entry should be normal"
        )

        # --- 4. recent_config applies config A ---------------------------
        assert thumbs[src2].getState() == tools.EXCLUDE
        app.recent_config(cfg_a)

        assert app.config_file == cfg_a, (
            "recent_config did not set config_file: %r" % (app.config_file,)
        )
        assert cfg_a in app.root.title(), (
            "Title should contain the config file: %r" % (app.root.title(),)
        )
        assert thumbs[src1].getState() == tools.EXCLUDE, (
            "src1 should be EXCLUDE after recent_config(cfg_a)"
        )
        assert thumbs[src2].getState() == tools.INCLUDE, (
            "src2 should be INCLUDE after recent_config(cfg_a)"
        )

        # --- 5. Deleted config: recent entry disabled --------------------
        os.remove(cfg_b)
        app.update_recent_menu(app.label_indir.cget("text"), imagetype)
        idx_b = _find_recent_index(app, _norm_cfg(cfg_b))
        idx_a = _find_recent_index(app, _norm_cfg(cfg_a))
        assert idx_b is not None and idx_a is not None, (
            "Recent menu should still list both entries after refresh"
        )
        assert app.recentmenu.entrycget(idx_b, "state") == "disabled", (
            "Deleted config B entry should be disabled"
        )
        assert app.recentmenu.entrycget(idx_a, "state") == "normal", (
            "Existing config A entry should stay normal"
        )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass


def test_journey_config_retention_limit(
        journey_app, journey_dirs, journey_setup, monkeypatch):
    """Ablauf wie vom User:

    1. Kamera OTHER, Typ JPEG, Generate.
    2. max_configfiles + 1 Configs nacheinander speichern.
    3. Die aelteste Config wird aus der Config-XML entfernt, die neueste
       bleibt registriert, die Anzahl bleibt <= max_configfiles.
    """
    app = journey_app
    journey_setup(app, camera="OTHER", types=JOURNEY_TYPES)

    app.Button_generate_pressed()
    app.root.update_idletasks()

    imagetype = tools.Globals.imagetype
    assert imagetype == "JPEG", (
        "Unexpected imagetype after generate: %r" % (imagetype,)
    )
    limit = int(app.max_configfiles)
    assert limit >= 1, "max_configfiles should be at least 1: %r" % (limit,)

    saved = []
    try:
        _fake_strftime(monkeypatch)

        for i in range(limit + 1):
            cfg = _cfg_path(journey_dirs, "ablauf6_ret_%02d.xml" % i)
            app.config_file = cfg
            app.save_config()
            assert os.path.isfile(cfg), "Config %d was not written" % i
            saved.append(cfg)

        result, _sorted_d = app.get_dict_of_config_files(
            app.label_indir.cget("text"), imagetype
        )
        registered = {_norm_cfg(k) for k in result}

        assert len(registered) <= limit, (
            "More config entries than max_configfiles=%d registered: %r"
            % (limit, sorted(registered))
        )
        assert _norm_cfg(saved[-1]) in registered, (
            "Newest config must stay registered: %r" % (saved[-1],)
        )
        assert _norm_cfg(saved[0]) not in registered, (
            "Oldest config should have been dropped: %r" % (saved[0],)
        )
        # The configs still exist on disk - only the xml entries were trimmed
        for cfg in saved:
            assert os.path.isfile(cfg), (
                "Config file disappeared from disk: %r" % (cfg,)
            )
    finally:
        try:
            app.close_child_windows()
        except Exception:
            pass
