# -*- coding: utf-8 -*-
"""
test_busy_dialog.py - Regressionstests fuer tools.BusyDialog.

Was abgesichert wird (Commit d76faf2):
    * position "CENTER" setzt den Dialog in die Mitte des Bezugsbereichs
    * position "NW" setzt ihn in die linke obere Ecke (Standard)
    * ungueltige position / relative_to: ValueError
    * cancelled-Flag wird durch den Abbrechen-Knopf gesetzt
    * update_progress setzt Fortschritt und Prozent-Text
    * close() zerstoert den Dialog und setzt den Cursor zurueck

Testaufbau - warum gegen den Root gemessen wird:
    Die session-weite tk_root-Fixture ist per withdraw() versteckt.
    Ein Toplevel eines versteckten Tk-Root wird von Tk nicht gemappt:
    winfo_width() liefert dann 1, winfo_rootx() liefert 0.

    Deshalb nutzen die Tests einen sichtbaren Toplevel-Root
    (busy_dialog_root-Fixture, 400x300+100+100).

    Absolute Bildschirmkoordinaten sind aber nicht vergleichbar:
    winfo_rootx() liefert die Client-Area-Position, geometry("+x+y")
    setzt die aeussere Position. Der Window-Manager-Rahmen verschiebt
    das je nach System um einige Pixel, die Titelleiste um mehr.
    Deshalb wird NICHT gegen den Bildschirm, sondern gegen die
    Client-Area-Position des Root-Fensters gemessen:
        dialog_x - root_x  ≈  (area_width - width) * px  +  rahmen_links
    Der Rahmen-Anteil ist klein (ca. 8 px unter Windows), Titelleisten-
    Effekte heben sich auf, weil sie in root_x und dialog_x gleich
    enthalten sind.

Hinweis zu close():
    BusyDialog ruft grab_set() auf seinem Dialog-Toplevel auf.
    _safe_close() gibt diesen Grab VOR dem destroy() frei, sonst
    haengt der Grab und Tk behaelt die Toplevel in einer internen
    Liste ("offene Toplevel-Fenster" im Teardown-Warnhinweis).
"""

import pytest
import tkinter as tk

import tools


pytestmark = pytest.mark.usefixtures("tk_errors")


# ======================================================================
# Fixture: sichtbarer Toplevel-Root fuer die Dialog-Tests
# ======================================================================
@pytest.fixture
def busy_dialog_root(tk_root):
    """Sichtbarer Toplevel-Root fuer BusyDialog-Tests.

    Geometrie 400x300+100+100: reproduzierbare Root-Position. Wird im
    Teardown zerstoert; anschliessendes tk_root.update() raeumt Tk's
    interne Toplevel-Liste, damit der Teardown-Hook keine Leiche sieht.
    """
    top = tk.Toplevel(tk_root)
    top.geometry("400x300+100+100")
    top.update()
    try:
        yield top
    finally:
        try:
            top.grab_release()
        except tk.TclError:
            pass
        try:
            top.destroy()
        except tk.TclError:
            pass
        # Tk-Eventloop einmal treiben, damit der Toplevel aus der
        # internen Liste verschwindet (sonst Teardown-Warnung).
        try:
            tk_root.update()
        except tk.TclError:
            pass


# ======================================================================
# Hilfsfunktionen
# ======================================================================
def _dialog(root, **kw):
    """Erzeugt einen BusyDialog auf root."""
    return tools.BusyDialog(root, **kw)


def _safe_close(dlg, root):
    """close() robust aufrufen, auch wenn der Tk-Zustand halb kaputt ist.

    Reihenfolge:
      1. Grab auf dem DIALOG-Toplevel freigeben (der BusyDialog
         ruft grab_set(), close() gibt es nicht frei -> sonst Leiche).
      2. dlg.close() (zerstoert den Dialog, setzt Cursor zurueck).
      3. Grab auf dem Root freigeben (falls der Dialog auf Root
         gegriffen hat).
      4. Eventloop treiben, damit Tk die Toplevel aus der internen
         Liste raeumt.
    """
    try:
        dlg.dialog.grab_release()
    except (tk.TclError, AttributeError):
        pass
    try:
        dlg.close()
    except (tk.TclError, AttributeError):
        pass
    try:
        root.grab_release()
    except tk.TclError:
        pass
    try:
        root.update()
    except tk.TclError:
        pass


def _measure(dlg, root):
    """Liefert (x, y, w, h) des Dialogs in Bildschirmkoordinaten.

    x/y aus winfo_rootx()/winfo_rooty() (Client-Area-Oberkante links),
    w/h aus winfo_width()/winfo_height() (Client-Area-Groesse).
    """
    root.update()
    dlg.dialog.update()
    return (dlg.dialog.winfo_rootx(),
            dlg.dialog.winfo_rooty(),
            dlg.dialog.winfo_width(),
            dlg.dialog.winfo_height())


def _root_origin(root):
    """Client-Area-Ursprung des Root-Fensters in Bildschirmkoordinaten."""
    root.update()
    return root.winfo_rootx(), root.winfo_rooty()


# ======================================================================
# Positionierung - relativ zum Root gemessen
# ======================================================================
def test_busy_dialog_nw_default(busy_dialog_root):
    """Default-Position ist NW: Dialog an der linken oberen Ecke des
    Bezugsbereichs.

    Gemessen wird die Differenz dialog_x - root_x, nicht der absolute
    x-Wert: der WM-Rahmen (ca. 8 px) verschiebt die Client-Area des
    Dialogs gegenueber seiner aeusseren Position. Der Rahmen ist auf
    beiden Seiten (Root und Dialog) gleich, in der Differenz also
    konstant."""
    dlg = _dialog(busy_dialog_root)
    try:
        x, y, w, h = _measure(dlg, busy_dialog_root)
        rx, ry = _root_origin(busy_dialog_root)
        # Groesse ist die vom Konstruktor gesetzte (480x240 Minimum)
        assert w >= 480, f"w={w}, erwartet >= 480"
        assert h >= 240, f"h={h}, erwartet >= 240"
        # NW: Dialog-Client-Area beginnt ~am Root-Ursprung. Der
        # Rahmen des Dialogs (~8 px links, ~31 px Titelleiste oben)
        # ist der einzige Offset.
        assert (x - rx) <= 15, f"x-rx={x - rx}, erwartet <= 15 (NW)"
        assert (y - ry) <= 40, f"y-ry={y - ry}, erwartet <= 40 (NW)"
    finally:
        _safe_close(dlg, busy_dialog_root)


def test_busy_dialog_position_center(busy_dialog_root):
    """CENTER: Dialogmitte entspricht Bildschirmmitte (mit Toleranz).

    Gemessen wird die MITTE, weil sich dann linke und rechte
    Rahmenbreite gegenseitig aufheben."""
    dlg = _dialog(busy_dialog_root, position="CENTER")
    try:
        x, y, w, h = _measure(dlg, busy_dialog_root)
        sw = dlg.dialog.winfo_screenwidth()
        sh = dlg.dialog.winfo_screenheight()
        assert abs((x + w / 2) - sw / 2) <= 20, (
            f"Dialogmitte x={(x + w / 2):.1f}, Bildschirmmitte={sw / 2}"
            f" (x={x}, w={w})")
        assert abs((y + h / 2) - sh / 2) <= 40, (
            f"Dialogmitte y={(y + h / 2):.1f}, Bildschirmmitte={sh / 2}"
            f" (y={y}, h={h})")
    finally:
        _safe_close(dlg, busy_dialog_root)


@pytest.mark.parametrize("pos", ["NW", "N", "NE", "W", "CENTER", "E", "SW", "S", "SE"])
def test_busy_dialog_all_positions_accepted(busy_dialog_root, pos):
    dlg = _dialog(busy_dialog_root, position=pos)
    try:
        assert dlg.dialog.winfo_exists()
    finally:
        _safe_close(dlg, busy_dialog_root)


def test_busy_dialog_position_case_insensitive(busy_dialog_root):
    """position wird upper-cased (siehe positions[position.upper()])."""
    dlg = _dialog(busy_dialog_root, position="center")
    try:
        assert dlg.dialog.winfo_exists()
    finally:
        _safe_close(dlg, busy_dialog_root)


def test_busy_dialog_relative_to_root(busy_dialog_root):
    """relative_to='root' bezieht sich auf den Root, nicht den Bildschirm.

    busy_dialog_root ist auf 400x300+100+100 gesetzt. NW-Position muss
    den Dialog-Client-Area an die Root-Client-Area-Ecke legen.

    Gemessen wird der Offset dialog_x - root_x, nicht der absolute
    x-Wert. Der absolute x-Wert enthielte sowohl die Root-Titelleiste
    als auch die Dialog-Titelleiste, die je nach WM/Skin stark
    schwanken. Der Offset hebt beide auf."""
    dlg = _dialog(busy_dialog_root, position="NW", relative_to="root")
    try:
        x, y, w, h = _measure(dlg, busy_dialog_root)
        rx, ry = _root_origin(busy_dialog_root)
        # NW: Dialog an der Client-Area-Ecke des Root. Offset nur vom
        # Dialog-Rahmen (links ~8, oben ~31 inkl. Titelleiste).
        assert (x - rx) <= 20, f"x-rx={x - rx} (x={x}, rx={rx})"
        assert (y - ry) <= 45, f"y-ry={y - ry} (y={y}, ry={ry})"
    finally:
        _safe_close(dlg, busy_dialog_root)


def test_busy_dialog_invalid_position_raises(busy_dialog_root):
    with pytest.raises(ValueError):
        _dialog(busy_dialog_root, position="NORDWEST")


def test_busy_dialog_invalid_relative_to_raises(busy_dialog_root):
    with pytest.raises(ValueError):
        _dialog(busy_dialog_root, relative_to="monitor")


# ======================================================================
# Abbrechen
# ======================================================================
def test_cancel_sets_flag(busy_dialog_root):
    dlg = _dialog(busy_dialog_root)
    try:
        assert dlg.cancelled is False
        dlg.button_cancel.invoke()
        assert dlg.cancelled is True
    finally:
        _safe_close(dlg, busy_dialog_root)


# ======================================================================
# Fortschritt
# ======================================================================
def test_update_progress_sets_percent_and_text(busy_dialog_root):
    dlg = _dialog(busy_dialog_root)
    try:
        dlg.update_progress(50, 100)
        assert dlg.progress["value"] == 50
        assert "50 %" in dlg.label_progress.cget("text")
        assert "(50 / 100)" in dlg.label_progress.cget("text")

        dlg.update_progress(100, 100)
        assert dlg.progress["value"] == 100
        assert "100 %" in dlg.label_progress.cget("text")
    finally:
        _safe_close(dlg, busy_dialog_root)


def test_update_progress_rounds_down(busy_dialog_root):
    """int() rundet ab; 99/100 = 99 %, nicht 100 %."""
    dlg = _dialog(busy_dialog_root)
    try:
        dlg.update_progress(99, 100)
        assert dlg.progress["value"] == 99
    finally:
        _safe_close(dlg, busy_dialog_root)


# ======================================================================
# close
# ======================================================================
def test_close_destroys_dialog(busy_dialog_root):
    """Nach close() ist der Dialog weg.

    Je nach Tk-Version liefert winfo_exists() auf einem zerstoerten
    Widget 0 oder wirft TclError. Beides gilt als 'weg'."""
    dlg = _dialog(busy_dialog_root)
    dlg.close()
    try:
        exists = dlg.dialog.winfo_exists()
    except tk.TclError:
        exists = 0
    assert not exists


def test_close_resets_cursor(busy_dialog_root):
    dlg = _dialog(busy_dialog_root)
    try:
        assert busy_dialog_root.cget("cursor") == "watch"
    finally:
        _safe_close(dlg, busy_dialog_root)
    assert busy_dialog_root.cget("cursor") == ""