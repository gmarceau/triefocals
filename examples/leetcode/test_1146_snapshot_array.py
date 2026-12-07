"""LeetCode 1146. Snapshot Array - snap() just keeps the Map you already have.

An array of ``length`` ints (initially 0) supports ``set(index, val)``,
``snap() -> snap_id`` and ``get(index, snap_id)``: the value at the time of
that snapshot.

``SnapshotArray`` - the persistence solution the library makes natural. The
class itself is the record::

    self.cur: Map[int index -> int val]       # sparse: missing = 0
    self.snaps: PArray[Map[int index -> int val]]   # indexed by snap_id

* set  = ``(at(self.cur) / i).set(v)`` (``.unset()`` when v == 0, so equal
  arrays are equal Maps)
* snap = ``self.snaps.append(self.cur)`` - the snapshot KEEPS the current
  Map object: no copy, structural sharing.
* get  = ``(at(self.snaps.get(snap_id)) / i).get(0)``

What this shows:

- Persistence turning the "obvious but too slow" solution (store the whole
  array per snapshot) into the right one: two snaps with no set between them
  store the very same object, and a later set leaves snapshots untouched.
- ``set`` of an unchanged value and ``unset`` of a missing key return the
  SAME Map, so sharing survives no-op writes.
- ``get(0)`` as the sparse read; an untaken ``snap_id`` raises from
  ``PArray.get`` instead of reading 0.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from parray import PArray
from pydantic import TypeAdapter

from triefocals import at

Arr = Map[int, int]


def _check_index(index: int, length: int) -> None:
    if not 0 <= index < length:
        raise IndexError(f"index {index} out of range for length {length}")


class SnapshotArray:
    """Persistence solution: snap() keeps the current Map (shared, not copied)."""

    def __init__(self, length: int) -> None:
        self.length = length  # constructor constant for bounds checks only
        self.cur: Arr = Map()
        self.snaps: PArray[Arr] = PArray()

    def set(self, index: int, val: int) -> None:
        _check_index(index, self.length)
        if val == 0:  # keep cur sparse and canonical: missing == 0
            self.cur = (at(self.cur) / index).unset()
        else:
            self.cur = (at(self.cur) / index).set(val)

    def snap(self) -> int:
        self.snaps = self.snaps.append(self.cur)
        return len(self.snaps) - 1

    def get(self, index: int, snap_id: int) -> int:
        _check_index(index, self.length)
        return (at(self.snaps.get(snap_id)) / index).get(default=0)  # untaken snap_id: IndexError


# -- test helpers ----------------------------------------------------------------

_ARR = TypeAdapter(Arr)


def validate(sa: SnapshotArray) -> None:
    """Strict schema check of cur and every snapshot (what is stored, not declared)."""
    for arr in (sa.cur, *sa.snaps):
        _ARR.validate_python(arr, strict=True)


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


def test_snapshots_share_the_current_map() -> None:
    sa = SnapshotArray(4)
    sa.set(0, 1)
    sa.snap()
    sa.snap()  # no set in between
    sa.set(2, 0)  # set to 0 of an untouched index: unset no-op
    sa.set(0, 1)  # redundant set: set_ returns the same Map
    sa.snap()
    snaps = sa.snaps
    s0, s1, s2 = snaps
    assert s0 is s1 is s2  # shared, not copied
    assert s2 is sa.cur  # snap stored the very cur Map
    sa.set(0, 2)
    assert snaps.get(0) == Map({0: 1})  # snapshot untouched by the later set
    assert sa.cur == Map({0: 2}) and sa.get(0, 2) == 1
    sa.set(0, 0)
    assert sa.cur == Map()  # sparse and canonical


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
    for s, snap in enumerate(ref_snaps):
        assert sa.snaps.get(s) == Map({i: v for i, v in enumerate(snap) if v})
