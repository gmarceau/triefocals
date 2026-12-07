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
  The classes check bounds before the tf call.
- Typed field lenses over a record-like ``Map[str, Any]`` state:
  ``CUR: Lens[State, Arr] = tf.at[State] / "cur"`` names the field's type once,
  then ``/`` steps into data keys with the types following along
  (``SNAPS / snap_id / i`` is a ``Lens[State, int]``), so reads need no
  annotations. Each ``/`` is one exact key, never parsed.
- ``SnapshotArrayHistory`` (secondary): the classic per-index
  ``(snap_id, val)`` history + bisect, where set is ONE
  ``tf.merge_with(..., combine=_push)`` - a new history is placed as-is, an
  existing tuple is handed to combine whole (sequence vs sequence is one call).

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import bisect
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from pydantic import TypeAdapter

import triefocals as tf

Arr = Map[int, int]
History = tuple[tuple[int, int], ...]
State = Map[str, Any]  # record-like: the field lenses below are its schema

# A Map[str, Any] field focuses Any; the annotation names its type once, and
# every / step below it is typed from there.
CUR: tf.Lens[State, Arr] = tf.at[State] / "cur"
SNAPS: tf.Lens[State, Map[int, Arr]] = tf.at[State] / "snaps"
SNAP_ID: tf.Lens[State, int] = tf.at[State] / "snap_id"
HIST: tf.Lens[State, Map[int, History]] = tf.at[State] / "hist"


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


def _push(old: History, new: History) -> History:
    """merge_with combine: append (sid, v), or overwrite the same-snap entry."""
    if old[-1][0] == new[0][0]:
        return old[:-1] + new
    return old + new


class SnapshotArrayHistory:
    """Secondary: the classic per-index (snap_id, val) history + binary search."""

    def __init__(self, length: int) -> None:
        self._length = length
        self._state: State = Map(snap_id=0, hist=Map())

    def set(self, index: int, val: int) -> None:
        _check_index(index, self._length)
        sid = tf.get(self._state, SNAP_ID)
        # Map(...) at every level: merge places a missing subtree untouched.
        src = Map(hist=Map({index: ((sid, val),)}))
        self._state = tf.merge_with(self._state, src, combine=_push)

    def snap(self) -> int:
        sid = tf.get(self._state, SNAP_ID)
        self._state = tf.update(self._state, SNAP_ID, lambda n: n + 1)
        return sid

    def get(self, index: int, snap_id: int) -> int:
        _check_index(index, self._length)
        if not 0 <= snap_id < tf.get(self._state, SNAP_ID):
            raise IndexError(f"snap_id {snap_id} not taken yet")
        hist = tf.get(self._state, HIST / index, default=())
        # Last entry with sid <= snap_id; (snap_id, inf) sorts after all of them.
        pos = bisect.bisect_right(hist, (snap_id, float("inf")))
        return hist[pos - 1][1] if pos else 0


# -- test helpers ----------------------------------------------------------------

AnySnap = SnapshotArray | SnapshotArrayHistory
IMPLS = pytest.mark.parametrize("impl", [SnapshotArray, SnapshotArrayHistory])

_ARR = TypeAdapter(Arr)
_SNAPS = TypeAdapter(Map[int, Arr])
_HIST = TypeAdapter(Map[int, History])


def validate(sa: AnySnap) -> None:
    """Whole-state strict schema check (what a V5 .check(T) would do today)."""
    s = sa._state
    if isinstance(sa, SnapshotArray):
        assert set(s.keys()) == {"cur", "snaps"}
        _ARR.validate_python(tf.get(s, "cur"), strict=True)
        _SNAPS.validate_python(tf.get(s, "snaps"), strict=True)
    else:
        assert set(s.keys()) == {"snap_id", "hist"}
        assert type(tf.get(s, "snap_id")) is int
        _HIST.validate_python(tf.get(s, "hist"), strict=True)


def run(impl: type[AnySnap], ops: list[str], args: list[list[int]]) -> list[int | None]:
    """Replay a LeetCode-style op list; the first op is the constructor.

    The untyped args are parsed here, at the boundary, so the class only ever
    stores well-typed values.
    """
    assert ops[0] == "SnapshotArray"
    match args[0]:
        case [int() as length]:
            sa = impl(length)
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


@IMPLS
def test_official_example(impl: type[AnySnap]) -> None:
    assert run(
        impl, ["SnapshotArray", "set", "snap", "set", "get"], [[3], [0, 5], [], [0, 6], [0, 0]]
    ) == [None, None, 0, None, 5]


@IMPLS
def test_never_set_reads_zero_in_every_snapshot(impl: type[AnySnap]) -> None:
    sa = impl(1)
    assert [sa.snap() for _ in range(3)] == [0, 1, 2]
    assert all(sa.get(0, s) == 0 for s in range(3))


@IMPLS
def test_last_set_in_a_snap_window_wins(impl: type[AnySnap]) -> None:
    sa = impl(2)
    sa.set(1, 4)
    sa.set(1, 7)
    assert sa.snap() == 0
    sa.set(1, 0)
    assert sa.snap() == 1
    sa.set(1, 9)  # not snapped yet: invisible to every taken snapshot
    assert sa.get(1, 0) == 7 and sa.get(1, 1) == 0 and sa.get(0, 0) == 0
    validate(sa)


@IMPLS
def test_max_value_and_last_index(impl: type[AnySnap]) -> None:
    sa = impl(50_000)
    sa.set(49_999, 10**9)
    sa.snap()
    assert sa.get(49_999, 0) == 10**9 and sa.get(0, 0) == 0


@IMPLS
def test_bad_index_or_untaken_snap_raises_instead_of_reading_zero(impl: type[AnySnap]) -> None:
    sa = impl(3)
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


def test_history_overwrites_within_a_snap_and_appends_across() -> None:
    h = SnapshotArrayHistory(2)
    h.set(0, 3)
    h.set(0, 4)  # same snap window: combine overwrites
    h.snap()
    h.snap()
    h.set(0, 5)  # new window: combine appends
    assert tf.get(h._state, HIST / 0) == ((0, 4), (2, 5))
    assert h.get(0, 0) == 4 and h.get(0, 1) == 4


_op = st.one_of(
    st.tuples(st.just("set"), st.integers(0, 7), st.sampled_from([0, 1, 7, 10**9])),
    st.tuples(st.just("snap"), st.just(0), st.just(0)),
    st.tuples(st.just("get"), st.integers(0, 7), st.integers(0, 60)),
)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.integers(1, 8), st.lists(_op, max_size=60))
def test_matches_a_full_copy_per_snap(length: int, ops: list[tuple[str, int, int]]) -> None:
    impls: list[AnySnap] = [SnapshotArray(length), SnapshotArrayHistory(length)]
    ref_cur = [0] * length
    ref_snaps: list[list[int]] = []  # brute force: a full copy per snap
    for op, a, b in ops:
        if op == "set":
            for sa in impls:
                sa.set(a % length, b)
            ref_cur[a % length] = b
        elif op == "snap":
            assert [sa.snap() for sa in impls] == [len(ref_snaps)] * 2
            ref_snaps.append(list(ref_cur))
        elif ref_snaps:
            i, s = a % length, b % len(ref_snaps)
            assert [sa.get(i, s) for sa in impls] == [ref_snaps[s][i]] * 2
    for sa in impls:
        validate(sa)
        for s, snap in enumerate(ref_snaps):
            assert [sa.get(i, s) for i in range(length)] == snap
    # Persistence solution: each stored snapshot IS the sparse reference.
    snaps = tf.get(impls[0]._state, SNAPS)
    for s, snap in enumerate(ref_snaps):
        assert tf.get(snaps, [s]) == Map({i: v for i, v in enumerate(snap) if v})
