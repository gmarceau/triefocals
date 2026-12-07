"""LeetCode 1146. Snapshot Array - snap() just keeps the Map you already have.

An array of ``length`` ints (initially 0) supports ``set(index, val)``,
``snap() -> snap_id`` and ``get(index, snap_id)``: the value at the time of
that snapshot.

``SnapshotArray`` - the persistence solution the library makes natural::

    Map(cur=Map[int index -> int val],                 # sparse: missing = 0
        snaps=Map[int snap_id -> Map[int index -> int val]])

* set  = ``tf.set_(state, CUR / i, v)`` (``tf.unset`` when v == 0, so equal
  arrays are equal Maps)
* snap = ``tf.set_(state, SNAPS / n, tf.get(state, CUR))`` - the snapshot
  KEEPS the current Map object: no copy, structural sharing.
* get  = ``tf.get(state, SNAPS / snap_id / i, default=0)``

What this shows:

- Persistence turning the "obvious but too slow" solution (store the whole
  array per snapshot) into the right one: two snaps with no set between them
  store the very same object, and a later set leaves snapshots untouched.
- ``set_`` of an unchanged value and ``unset`` of a missing key return the
  SAME Map, so sharing survives no-op writes.
- ``get(..., default=0)`` as the sparse read - and its catch: the default
  covers ANY missing segment, so an untaken ``snap_id`` would also read 0.
  The class checks bounds before the tf call.
- Typed field lenses over a record-like ``Map[str, Any]`` state:
  ``CUR: Lens[State, Arr] = tf.at[State] / "cur"`` names the field's type once,
  then ``/`` steps into data keys with the types following along
  (``SNAPS / snap_id / i`` is a ``Lens[State, int]``), so reads need no
  annotations. Each ``/`` is one exact key, never parsed.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from pydantic import TypeAdapter

import triefocals as tf

Arr = Map[int, int]
State = Map[str, Any]  # record-like: the field lenses below are its schema

# A Map[str, Any] field focuses Any; the annotation names its type once, and
# every / step below it is typed from there.
CUR: tf.Lens[State, Arr] = tf.at[State] / "cur"
SNAPS: tf.Lens[State, Map[int, Arr]] = tf.at[State] / "snaps"


def _check_index(index: int, length: int) -> None:
    if not 0 <= index < length:
        raise IndexError(f"index {index} out of range for length {length}")


class SnapshotArray:
    """Persistence solution: snap() keeps the current Map (shared, not copied)."""

    def __init__(self, length: int) -> None:
        self._length = length  # constructor constant for bounds checks only
        self._state: State = Map(cur=Map(), snaps=Map())

    def _n_snaps(self) -> int:
        return len(tf.get(self._state, SNAPS))

    def set(self, index: int, val: int) -> None:
        _check_index(index, self._length)
        if val == 0:  # keep "cur" sparse and canonical: missing == 0
            self._state = tf.unset(self._state, CUR / index)
        else:
            self._state = tf.set_(self._state, CUR / index, val)

    def snap(self) -> int:
        sid = self._n_snaps()
        self._state = tf.set_(self._state, SNAPS / sid, tf.get(self._state, CUR))
        return sid

    def get(self, index: int, snap_id: int) -> int:
        _check_index(index, self._length)
        if not 0 <= snap_id < self._n_snaps():  # default=0 would hide this
            raise IndexError(f"snap_id {snap_id} not taken yet")
        return tf.get(self._state, SNAPS / snap_id / index, default=0)


# -- test helpers ----------------------------------------------------------------

_ARR = TypeAdapter(Arr)
_SNAPS = TypeAdapter(Map[int, Arr])


def validate(sa: SnapshotArray) -> None:
    """Whole-state strict schema check (what a V5 .check(T) would do today)."""
    s = sa._state
    assert set(s.keys()) == {"cur", "snaps"}
    _ARR.validate_python(tf.get(s, "cur"), strict=True)
    _SNAPS.validate_python(tf.get(s, "snaps"), strict=True)


def run(ops: list[str], args: list[list[int]]) -> list[int | None]:
    """Replay a LeetCode-style op list; the first op is the constructor.

    The untyped args are parsed here, at the boundary, so the class only ever
    stores well-typed values.
    """
    assert ops[0] == "SnapshotArray"
    match args[0]:
        case [int() as length]:
            sa = SnapshotArray(length)
        case _:
            raise ValueError(f"bad constructor args: {tuple(args[0])}")
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        result: int | None = None
        match op, a:
            case "set", [int() as index, int() as val]:
                sa.set(index, val)
            case "snap", []:
                result = sa.snap()
            case "get", [int() as index, int() as snap_id]:
                result = sa.get(index, snap_id)
            case _:
                raise ValueError(f"bad op or args: {op}{tuple(a)}")
        out.append(result)
    return out


# -- tests -----------------------------------------------------------------------


def test_official_example() -> None:
    assert run(
        ["SnapshotArray", "set", "snap", "set", "get"], [[3], [0, 5], [], [0, 6], [0, 0]]
    ) == [None, None, 0, None, 5]


def test_never_set_reads_zero_in_every_snapshot() -> None:
    sa = SnapshotArray(1)
    assert [sa.snap() for _ in range(3)] == [0, 1, 2]
    assert all(sa.get(0, s) == 0 for s in range(3))


def test_last_set_in_a_snap_window_wins() -> None:
    sa = SnapshotArray(2)
    sa.set(1, 4)
    sa.set(1, 7)
    assert sa.snap() == 0
    sa.set(1, 0)
    assert sa.snap() == 1
    sa.set(1, 9)  # not snapped yet: invisible to every taken snapshot
    assert sa.get(1, 0) == 7 and sa.get(1, 1) == 0 and sa.get(0, 0) == 0
    validate(sa)


def test_max_value_and_last_index() -> None:
    sa = SnapshotArray(50_000)
    sa.set(49_999, 10**9)
    sa.snap()
    assert sa.get(49_999, 0) == 10**9 and sa.get(0, 0) == 0


def test_bad_index_or_untaken_snap_raises_instead_of_reading_zero() -> None:
    sa = SnapshotArray(3)
    with pytest.raises(IndexError):
        sa.get(0, 0)  # no snap yet
    sa.snap()
    with pytest.raises(IndexError):
        sa.get(0, 1)
    with pytest.raises(IndexError):
        sa.get(3, 0)
    with pytest.raises(IndexError):
        sa.set(-1, 1)


def test_why_the_bounds_check_comes_first() -> None:
    # default= covers ANY missing segment, not just the last one.
    state = Map(cur=Map(), snaps=Map({0: Map({1: 5})}))
    assert tf.get(state, SNAPS / 99 / 1, default=0) == 0  # snap 99 was never taken


def test_snapshots_share_the_current_map() -> None:
    sa = SnapshotArray(4)
    sa.set(0, 1)
    sa.snap()
    sa.snap()  # no set in between
    sa.set(2, 0)  # set to 0 of an untouched index: unset no-op
    sa.set(0, 1)  # redundant set: set_ returns the same Map
    sa.snap()
    snaps = tf.get(sa._state, SNAPS)
    s0, s1, s2 = (tf.get(snaps, [k]) for k in range(3))
    assert s0 is s1 is s2  # shared, not copied
    assert s2 is tf.get(sa._state, CUR)  # snap stored the very cur Map
    sa.set(0, 2)
    assert tf.get(snaps, [0]) == Map({0: 1})  # snapshot untouched by the later set
    assert tf.get(sa._state, CUR) == Map({0: 2}) and sa.get(0, 2) == 1
    sa.set(0, 0)
    assert tf.get(sa._state, CUR) == Map()  # sparse and canonical


_op = st.one_of(
    st.tuples(st.just("set"), st.integers(0, 7), st.sampled_from([0, 1, 7, 10**9])),
    st.tuples(st.just("snap"), st.just(0), st.just(0)),
    st.tuples(st.just("get"), st.integers(0, 7), st.integers(0, 60)),
)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.integers(1, 8), st.lists(_op, max_size=60))
def test_matches_a_full_copy_per_snap(length: int, ops: list[tuple[str, int, int]]) -> None:
    sa = SnapshotArray(length)
    ref_cur = [0] * length
    ref_snaps: list[list[int]] = []  # brute force: a full copy per snap
    for op, a, b in ops:
        if op == "set":
            sa.set(a % length, b)
            ref_cur[a % length] = b
        elif op == "snap":
            assert sa.snap() == len(ref_snaps)
            ref_snaps.append(list(ref_cur))
        elif ref_snaps:
            i, s = a % length, b % len(ref_snaps)
            assert sa.get(i, s) == ref_snaps[s][i]
    validate(sa)
    for s, snap in enumerate(ref_snaps):
        assert [sa.get(i, s) for i in range(length)] == snap
    # Each stored snapshot IS the sparse reference.
    snaps = tf.get(sa._state, SNAPS)
    for s, snap in enumerate(ref_snaps):
        assert tf.get(snaps, [s]) == Map({i: v for i, v in enumerate(snap) if v})
