# -*- coding: utf-8 -*-
"""
test_eventmanager.py - Regressionstests fuer tools.EventManager und
die Event-Datenklassen.

Was abgesichert wird:
    * bind / generate ruft Listener in Reihenfolge auf
    * unbind eines unbekannten Listeners ist harmlos
    * generate iteriert ueber eine KOPIE -> unbind waehrend generate
      ist sicher (Commit 5d0584c: Event-Handling statt Polling)
    * unbind waehrend generate beeinflusst den LAUFENDEN Durchlauf nicht
    * Listener, die sich waehrend generate selbst binden, werden im
      NAECHSTEN generate aufgerufen
    * generate fuer unbekanntes Event ist ein No-op
    * Event-Datenklassen tragen die Attribute korrekt
"""

import pytest

import tools


# ======================================================================
# EventManager: Grundverhalten
# ======================================================================
def test_bind_then_generate_calls_listener():
    em = tools.EventManager()
    got = []
    em.bind("X", got.append)
    em.generate("X", "payload")
    assert got == ["payload"]


def test_generate_unknown_event_is_noop():
    em = tools.EventManager()
    em.generate("gibtsnicht", object())   # keine Exception


def test_bind_multiple_listeners_order_preserved():
    em = tools.EventManager()
    got = []
    em.bind("X", lambda e: got.append("a"))
    em.bind("X", lambda e: got.append("b"))
    em.bind("X", lambda e: got.append("c"))
    em.generate("X", None)
    assert got == ["a", "b", "c"]


def test_unbind_removes_listener():
    em = tools.EventManager()
    got = []
    cb = got.append
    em.bind("X", cb)
    em.unbind("X", cb)
    em.generate("X", "payload")
    assert got == []
    # Nach dem unbind ist der Event-Name aufgeraeumt
    assert "X" not in em.listeners


def test_unbind_unknown_listener_no_error():
    em = tools.EventManager()
    # weder Event noch Listener existieren
    em.unbind("gibtsnicht", lambda e: None)
    em.bind("X", lambda e: None)
    em.unbind("X", lambda e: None)   # anderer Listener
    assert len(em.listeners["X"]) == 1


def test_unbind_all_listeners_removes_event_key():
    em = tools.EventManager()
    cb1 = lambda e: None
    cb2 = lambda e: None
    em.bind("X", cb1)
    em.bind("X", cb2)
    em.unbind("X", cb1)
    assert "X" in em.listeners
    em.unbind("X", cb2)
    assert "X" not in em.listeners


# ======================================================================
# EventManager: Kopie-Iteration (Commit 5d0584c)
# ======================================================================
def test_generate_iterates_over_copy_unbind_during_generate():
    """Ein Listener, der sich waehrend generate selbst unbindet, darf
    den laufenden Durchlauf nicht beeinflussen."""
    em = tools.EventManager()
    got = []

    def cb_a(e):
        got.append("a")
        em.unbind("X", cb_a)

    def cb_b(e):
        got.append("b")

    em.bind("X", cb_a)
    em.bind("X", cb_b)
    em.generate("X", None)
    assert got == ["a", "b"]    # b wird trotzdem noch aufgerufen

    # Beim zweiten generate ist cb_a weg
    got.clear()
    em.generate("X", None)
    assert got == ["b"]


def test_generate_iterates_over_copy_bind_during_generate():
    """Ein Listener, der sich waehrend generate selbst bindet, wird im
    LAUFENDEN Durchlauf nicht aufgerufen, im naechsten schon."""
    em = tools.EventManager()
    got = []

    def cb_late(e):
        got.append("late")

    def cb_first(e):
        got.append("first")
        if "late" not in got:
            em.bind("X", cb_late)

    em.bind("X", cb_first)
    em.generate("X", None)
    assert got == ["first"]      # cb_late NICHT im selben Durchlauf
    got.clear()
    em.generate("X", None)
    assert got == ["first", "late"]


# ======================================================================
# Event-Datenklassen
# ======================================================================
def test_file_state_event_attributes():
    ev = tools.FileStateEvent("a.jpg", tools.EXCLUDE, do_historize=False)
    assert ev.filename == "a.jpg"
    assert ev.state == tools.EXCLUDE
    assert ev.do_historize is False


def test_file_state_event_defaults():
    ev = tools.FileStateEvent("a.jpg", tools.INCLUDE)
    assert ev.do_historize is True


def test_closing_event_attributes():
    obj = object()
    ev = tools.ClosingEvent("a.jpg", obj)
    assert ev.filename == "a.jpg"
    assert ev.obj is obj


def test_fsaction_event_attributes():
    obj = object()
    ev = tools.FSActionEvent("a.jpg", obj)
    assert ev.filename == "a.jpg"
    assert ev.obj is obj


def test_print_request_event_attributes():
    obj = object()
    ev = tools.PrintRequestEvent("a.jpg", source=obj)
    assert ev.filename == "a.jpg"
    assert ev.source is obj


def test_print_request_event_default_source_none():
    ev = tools.PrintRequestEvent("a.jpg")
    assert ev.source is None


def test_camera_changed_event_attributes():
    obj = object()
    ev = tools.CameraChangedEvent("DIATISCH", source=obj)
    assert ev.camera == "DIATISCH"
    assert ev.source is obj


# ======================================================================
# Zusammenspiel mit der globals_event_manager-Fixture
# ======================================================================
def test_globals_event_manager_fixture_is_fresh(globals_event_manager):
    """Die conftest-Fixture liefert einen frischen, leeren EventManager."""
    assert globals_event_manager.listeners == {}


def test_globals_event_manager_fixture_isolated(globals_event_manager):
    """Eintraege aus einem Test duerfen nicht in den naechsten lecken."""
    globals_event_manager.bind("X", lambda e: None)
    assert "X" in globals_event_manager.listeners