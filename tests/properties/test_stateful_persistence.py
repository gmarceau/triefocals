"""Persistence (PT-S2): every earlier version stays unchanged forever.

Subclasses PT-S1's differential machine (``OpSequenceVsModel``), so the same random
``set_`` / ``update`` / ``unset`` sequences run, still checked against the plain-dict
model. On top of that, every version the machine ever holds (the initial ``Map`` and
each result an op returned) is kept alive together with a deep snapshot taken the
moment it appeared. The invariant re-checks *all* kept versions after every step:
a later op that alias-mutated a shared sub-structure (structural sharing gone wrong,
or an identity short-circuit handing back an object that a later op mutates in
place) would make an old version drift from its snapshot.

Versions are captured by turning ``current`` into a property: every assignment the
parent machine makes (``start`` and each accepted op) records the new object, so
this file depends only on PT-S1 storing its state in ``self.current``.

The snapshot is ``freeze(thaw(v))``: a fresh tree sharing no container with ``v``
(only immutable leaves), compared with ``==`` (``immutables.Map`` / ``tuple``
equality). Ops returning the very same object (identity short-circuits) are
counted, and that object must also still equal its original snapshot.

Runs longer sequences than PT-S1 (``STEPS`` below) under its own stateful settings.
"""

from typing import Any

from hypothesis import event, settings
from hypothesis.stateful import invariant
from immutables import Map

from strategies.data import freeze, thaw
from test_stateful_model import OpSequenceVsModel

STEPS = 150
"""PT-S1 runs 50 steps; persistence bugs need a long history of shared structure."""


class PersistenceMachine(OpSequenceVsModel):
    """PT-S1's machine, keeping every version with a snapshot taken at creation."""

    _current: Map[Any, Any]
    _versions: list[tuple[Map[Any, Any], Map[Any, Any]]]
    _seen: set[int]

    @property
    def current(self) -> Map[Any, Any]:
        return self._current

    @current.setter
    def current(self, v: Map[Any, Any]) -> None:
        if not hasattr(self, "_versions"):
            self._versions = []
            self._seen = set()
        if hasattr(self, "_current") and v is self._current:
            event("persistence: identity short-circuit")
        elif id(v) in self._seen:
            # Kept versions stay alive, so an id match is the same object: an op
            # handed back an earlier version. Legitimate (e.g. set then reset).
            event("persistence: earlier version returned")
        else:
            self._seen.add(id(v))
            self._versions.append((v, freeze(thaw(v))))
        self._current = v

    @invariant()
    def earlier_versions_unchanged(self) -> None:
        for i, (version, snapshot) in enumerate(getattr(self, "_versions", [])):
            assert version == snapshot, f"version #{i} changed after creation: {version!r} != snapshot {snapshot!r}"


PersistenceMachine.TestCase.settings = settings(settings(), stateful_step_count=STEPS)
test_earlier_versions_stay_unchanged = PersistenceMachine.TestCase
