# -*- coding: utf-8 -*-
"""
Unit tests for Diatisch._changed and its interaction with
Diatisch.historize_process (both in Diatisch.py).

Contract:
    _changed(process_id) returns True when
      - there is no HistObj yet for process_id (initial snapshot), or
      - the selection (source or target), the image filenames
        (source or target) or the set of open FSImage files
        (source or target) differs from the stored HistObj,
    and False when nothing changed. In the False case
    historize_process returns early without adding a history entry.

Diatisch.__init__ builds Tk windows and reads ini files, so a minimal
stub object stands in for `self`. The real unbound methods
Diatisch._changed / Diatisch.historize_process are called on it, which
exercises the actual MD5 hexdigest comparisons and HistObj attribute
usage (the earlier bug compared md5 objects with strings and used wrong
attribute names, so _changed was always True or raised AttributeError).
"""

import types

import pytest

import Diatisch as DIAT


class _FakeUR:
    """Minimal undo/redo history: only what historize_process touches."""

    def __init__(self):
        self.processid_akt = 0
        self.historize_calls = 0

    def get_processid_akt(self):
        return self.processid_akt

    def historize_process(self, text=None):
        self.processid_akt += 10
        self.historize_calls += 1


class _FakeLabel:
    """Stand-in for the Label_process_id widget (no Tk needed)."""

    def __init__(self):
        self.text = "process id 0"

    def cget(self, key):
        assert key == "text"
        return self.text

    def config(self, text=None):
        self.text = text


def _fsimage_entry():
    """Minimal object shape used by historize_process:
    entry.thumbnail.image."""
    return types.SimpleNamespace(
        thumbnail=types.SimpleNamespace(image=None)
    )


def _make_stub(source_selected=(1, 0), target_selected=(1,),
               source_names=("a.jpg", "b.jpg"), target_names=("a.jpg",),
               fsimage_source=(), fsimage_target=()):
    """Build a minimal `self` for Diatisch._changed / historize_process."""
    stub = types.SimpleNamespace()

    stub.list_source_images = []
    for i, name in enumerate(source_names):
        img = DIAT.MyImage(name, 0.0, None, "src_%d" % i)
        img.selected = source_selected[i] if i < len(source_selected) else 0
        stub.list_source_images.append(img)

    stub.list_target_images = []
    for i, name in enumerate(target_names):
        img = DIAT.MyImage(name, 0.0, None, "tgt_%d" % i)
        img.selected = target_selected[i] if i < len(target_selected) else 0
        stub.list_target_images.append(img)

    stub.dict_file_FSImage_source = {
        name: _fsimage_entry() for name in fsimage_source
    }
    stub.dict_file_FSImage_target = {
        name: _fsimage_entry() for name in fsimage_target
    }

    stub.source_canvas = types.SimpleNamespace(select_ctr=0)
    stub.target_canvas = types.SimpleNamespace(select_ctr=0)
    stub.UR = _FakeUR()
    stub.dict_processid_histobj = {}
    stub.endis_buttons = lambda: None
    stub.Label_process_id = _FakeLabel()
    stub.win_processlist = None
    stub.debug = False
    stub.row_height_source = 200
    stub.row_height_target = 200
    # historize_process calls self._changed(...) and self._copy_myimage(...)
    stub._changed = lambda pid: DIAT.Diatisch._changed(stub, pid)
    stub._copy_myimage = lambda img, canvas=None: \
        DIAT.Diatisch._copy_myimage(stub, img, canvas)
    return stub


def _historized_stub(**kwargs):
    """Fresh stub with one initial HistObj; returns (stub, pid)."""
    stub = _make_stub(**kwargs)
    DIAT.Diatisch.historize_process(stub)
    pid = stub.UR.get_processid_akt()
    assert stub.dict_processid_histobj.get(pid) is not None, (
        "Initial historize_process should create a HistObj for pid %r" % pid
    )
    return stub, pid


def test_changed_true_without_histobj():
    """No HistObj for the process id -> True (save the initial state)."""
    stub = _make_stub()
    assert DIAT.Diatisch._changed(stub, 999) is True


def test_historize_then_changed_false_and_no_duplicate_entry():
    """After historizing an unchanged state _changed is False (not True
    and no AttributeError), so a second historize_process is a no-op."""
    stub = _make_stub(fsimage_source=("s1.jpg",),
                      fsimage_target=("t1.jpg",))

    DIAT.Diatisch.historize_process(stub)
    pid1 = stub.UR.get_processid_akt()
    assert stub.UR.historize_calls == 1
    assert pid1 in stub.dict_processid_histobj

    assert DIAT.Diatisch._changed(stub, pid1) is False, (
        "_changed must be False when selection, filenames and FSImage "
        "sets match the stored HistObj"
    )

    # Second call without any change: _changed returns False, so no new
    # history entry and no new process id.
    DIAT.Diatisch.historize_process(stub)
    assert set(stub.dict_processid_histobj) == {pid1}, (
        "Unchanged state must not create another history entry: %r"
        % (sorted(stub.dict_processid_histobj),)
    )
    assert stub.UR.processid_akt == pid1
    assert stub.UR.historize_calls == 1


_MUTATIONS = [
    ("source_selection",
     lambda s: setattr(s.list_source_images[0], "selected", 0)),
    ("target_selection",
     lambda s: setattr(s.list_target_images[0], "selected", 0)),
    ("source_filename",
     lambda s: setattr(s.list_source_images[0], "filename", "renamed.jpg")),
    ("target_filename",
     lambda s: setattr(s.list_target_images[0], "filename", "renamed.jpg")),
    ("source_filename_removed",
     lambda s: s.list_source_images.pop()),
    ("target_filename_added",
     lambda s: s.list_target_images.append(
         DIAT.MyImage("extra.jpg", 0.0, None, "tgt_extra"))),
    ("source_reordered",
     lambda s: s.list_source_images.reverse()),
    ("target_reordered",
     lambda s: s.list_target_images.reverse()),
    ("fsimage_source_added",
     lambda s: s.dict_file_FSImage_source.__setitem__(
         "new_source.jpg", _fsimage_entry())),
    ("fsimage_target_removed",
     lambda s: s.dict_file_FSImage_target.pop("t1.jpg")),
]


@pytest.mark.parametrize("name,mutate", _MUTATIONS,
                         ids=[name for name, _m in _MUTATIONS])
def test_changed_true_after_mutation(name, mutate):
    """Any change to selection, filenames or open FSImage sets -> True."""
    stub, pid = _historized_stub(fsimage_source=("s1.jpg",),
                                 fsimage_target=("t1.jpg",),
                                 target_names=("a.jpg", "b.jpg"))
    assert DIAT.Diatisch._changed(stub, pid) is False

    mutate(stub)

    assert DIAT.Diatisch._changed(stub, pid) is True, (
        "Mutation %r should make _changed return True" % name
    )


def test_historize_after_change_creates_new_entry():
    """A real change is historized as a new process id; afterwards the
    new snapshot compares equal and the old one differs."""
    stub, pid1 = _historized_stub(fsimage_source=("s1.jpg",))

    stub.list_source_images[0].selected = 0
    assert DIAT.Diatisch._changed(stub, pid1) is True

    DIAT.Diatisch.historize_process(stub)
    pid2 = stub.UR.get_processid_akt()
    assert pid2 != pid1
    assert set(stub.dict_processid_histobj) == {pid1, pid2}
    assert stub.UR.historize_calls == 2

    assert DIAT.Diatisch._changed(stub, pid2) is False, (
        "New HistObj should match the current state"
    )
    assert DIAT.Diatisch._changed(stub, pid1) is True, (
        "Old HistObj should no longer match the current state"
    )
