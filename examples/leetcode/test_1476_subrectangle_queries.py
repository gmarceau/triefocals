"""LeetCode 1476. Subrectangle Queries - index paths into a tuple grid.

A ``rows x cols`` matrix supports ``updateSubrectangle(row1, col1, row2, col2,
newValue)`` (fill a rectangle) and ``getValue(row, col)``.

The matrix lives in ONE ``immutables.Map`` as a tuple of row tuples::

    state = Map(grid=((1, 2, 1), (4, 3, 4), ...))

What this shows:

- Index path segments into immutable tuples, read and write:
  ``tf.get(state, ["grid", r, c])`` is ``grid[r][c]``, and ``tf.set_(state,
  ["grid", r], row)`` returns a new Map whose untouched rows are SHARED
  (``is``) with the old grid. ``"grid[1][2]"``, ``"grid.1.2"`` and
  ``tf.path("grid").index(1).index(2)`` spell the same cell, as does
  ``tf.at / "grid" // [1, 2]`` (one key step, then a raw index path).
- ``SubrectangleQueries`` (the solution): one index write per updated row,
  the row rebuilt with plain tuple slicing.
- ``SubrectangleQueriesMerge`` (secondary): one ``tf.merge`` per update with a
  grid-shaped tuple source. Sequences merge index-wise; an EMPTY tuple leaves
  a row untouched; a shorter source keeps the destination's tail. Declarative,
  but there is no in-row skip and it is ~14x slower than per-row ``set_``.
- ``SubrectangleQueriesLazy`` (secondary): never write the grid; append each
  rectangle with ``tf.merge_with(state, Map(history=(rect,)),
  combine=operator.add)`` - sequence vs sequence is ONE combine call, so
  ``add`` concatenates - and scan newest-first on read.
- Pydash-parity traps, pinned: an out-of-range index write pads with None
  instead of raising.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import operator
import time
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

Grid = tuple[tuple[int, ...], ...]
Rect = tuple[int, int, int, int, int]  # row1, col1, row2, col2, newValue
State = Map[str, Any]


def _grid(state: State) -> Grid:
    g: Grid = tf.get(state, "grid")
    return g


def _initial(rectangle: list[list[int]]) -> Grid:
    return tuple(tuple(row) for row in rectangle)


class SubrectangleQueries:
    """One index write per updated row."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        self.state: State = Map(grid=_initial(rectangle))

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        s = self.state
        fill = (newValue,) * (col2 - col1 + 1)
        for r in range(row1, row2 + 1):
            row: tuple[int, ...] = tf.get(s, ["grid", r])
            s = tf.set_(s, ["grid", r], row[:col1] + fill + row[col2 + 1 :])
        self.state = s

    def getValue(self, row: int, col: int) -> int:
        val: int = tf.get(self.state, ["grid", row, col])
        return val


class SubrectangleQueriesMerge:
    """Secondary: one merge per update, with a grid-shaped source."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        self.state: State = Map(grid=_initial(rectangle))

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        g = _grid(self.state)
        fill = (newValue,) * (col2 - col1 + 1)
        # () = "leave this row alone"; each updated row repeats its own prefix
        # (no in-row skip exists); rows past row2 and cells past col2 are omitted.
        source: Grid = ((),) * row1 + tuple(g[r][:col1] + fill for r in range(row1, row2 + 1))
        self.state = tf.merge(self.state, Map(grid=source))

    def getValue(self, row: int, col: int) -> int:
        val: int = tf.get(self.state, ["grid", row, col])
        return val


class SubrectangleQueriesLazy:
    """Secondary: never write the grid; append rectangles, scan newest-first."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        empty: tuple[Rect, ...] = ()
        self.state: State = Map(grid=_initial(rectangle), history=empty)

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        rect: Rect = (row1, col1, row2, col2, newValue)
        self.state = tf.merge_with(self.state, Map(history=(rect,)), combine=operator.add)

    def getValue(self, row: int, col: int) -> int:
        history: tuple[Rect, ...] = tf.get(self.state, "history")
        for r1, c1, r2, c2, v in reversed(history):
            if r1 <= row <= r2 and c1 <= col <= c2:
                return v
        val: int = tf.get(self.state, ["grid", row, col])
        return val


# -- test helpers ----------------------------------------------------------------

AnySub = SubrectangleQueries | SubrectangleQueriesMerge | SubrectangleQueriesLazy
IMPLS = pytest.mark.parametrize("cls", [SubrectangleQueries, SubrectangleQueriesMerge, SubrectangleQueriesLazy])


class RefSubrect:
    """Plain list-of-lists reference."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        self.m = [list(row) for row in rectangle]

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        for r in range(row1, row2 + 1):
            for c in range(col1, col2 + 1):
                self.m[r][c] = newValue

    def getValue(self, row: int, col: int) -> int:
        return self.m[row][col]


def check_shape(q: AnySub, rows: int, cols: int) -> None:
    """The grid never changes shape and holds only ints."""
    g = _grid(q.state)
    assert isinstance(g, tuple) and len(g) == rows
    assert all(isinstance(row, tuple) and len(row) == cols for row in g)
    assert all(type(x) is int for row in g for x in row)


def run(cls: type[AnySub], ops: list[str], args: list[list[Any]]) -> list[int | None]:
    """Replay a LeetCode-style op list; the first op is the constructor.

    The untyped args are parsed here, at the boundary, so the class only ever
    stores well-typed values.
    """
    assert ops[0] == "SubrectangleQueries"
    match args[0]:
        case [[*rectangle]]:
            q = cls(rectangle)
        case _:
            raise ValueError(f"bad constructor args: {tuple(args[0])}")
    rows, cols = len(rectangle), len(rectangle[0])
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        result: int | None = None
        match op, a:
            case "updateSubrectangle", [int() as row1, int() as col1, int() as row2, int() as col2, int() as new]:
                q.updateSubrectangle(row1, col1, row2, col2, new)
            case "getValue", [int() as row, int() as col]:
                result = q.getValue(row, col)
            case _:
                raise ValueError(f"bad op or args: {op}{tuple(a)}")
        out.append(result)
        check_shape(q, rows, cols)
    return out


def all_values(q: AnySub, rows: int, cols: int) -> list[list[int]]:
    return [[q.getValue(r, c) for c in range(cols)] for r in range(rows)]


# -- tests -----------------------------------------------------------------------


@IMPLS
def test_official_example_1(cls: type[AnySub]) -> None:
    assert run(
        cls,
        ["SubrectangleQueries", "getValue", "updateSubrectangle", "getValue", "getValue",
         "updateSubrectangle", "getValue", "getValue"],
        [[[[1, 2, 1], [4, 3, 4], [3, 2, 1], [1, 1, 1]]], [0, 2], [0, 0, 3, 2, 5], [0, 2], [3, 1],
         [3, 0, 3, 2, 10], [3, 1], [0, 2]],
    ) == [None, 1, None, 5, 5, None, 10, 5]  # fmt: skip


@IMPLS
def test_official_example_2(cls: type[AnySub]) -> None:
    assert run(
        cls,
        ["SubrectangleQueries", "getValue", "updateSubrectangle", "getValue", "getValue",
         "updateSubrectangle", "getValue"],
        [[[[1, 1, 1], [2, 2, 2], [3, 3, 3]]], [0, 0], [0, 0, 2, 2, 100], [0, 0], [2, 2],
         [1, 1, 2, 2, 20], [2, 2]],
    ) == [None, 1, None, 100, 100, None, 20]  # fmt: skip


@IMPLS
def test_one_by_one_grid(cls: type[AnySub]) -> None:
    q = cls([[7]])
    assert q.getValue(0, 0) == 7
    q.updateSubrectangle(0, 0, 0, 0, 10**9)
    assert q.getValue(0, 0) == 10**9
    check_shape(q, 1, 1)


@IMPLS
def test_interior_rectangle_leaves_the_border(cls: type[AnySub]) -> None:
    # Exercises the merge variant's () row skip and repeated row prefix.
    q = cls([[r * 10 + c for c in range(5)] for r in range(4)])
    q.updateSubrectangle(1, 2, 2, 3, 99)
    assert all_values(q, 4, 5) == [
        [99 if 1 <= r <= 2 and 2 <= c <= 3 else r * 10 + c for c in range(5)] for r in range(4)
    ]
    check_shape(q, 4, 5)


@IMPLS
def test_strips_and_a_later_overlapping_update_wins(cls: type[AnySub]) -> None:
    q = cls([[0] * 3 for _ in range(3)])
    q.updateSubrectangle(2, 0, 2, 2, 1)  # last row
    q.updateSubrectangle(0, 2, 2, 2, 2)  # last column, overlaps (2, 2)
    assert all_values(q, 3, 3) == [[0, 0, 2], [0, 0, 2], [1, 1, 2]]


@IMPLS
def test_an_old_snapshot_is_untouched_and_rows_are_shared(cls: type[AnySub]) -> None:
    q = cls([[1, 2], [3, 4], [5, 6]])
    snap = q.state
    q.updateSubrectangle(1, 0, 1, 1, 0)
    assert tf.get(snap, "grid") == ((1, 2), (3, 4), (5, 6))
    if cls is not SubrectangleQueriesLazy:
        assert _grid(q.state)[0] is _grid(snap)[0] and _grid(q.state)[2] is _grid(snap)[2]
    q.state = snap  # restore, then continue from it
    assert q.getValue(1, 1) == 4


def test_five_spellings_of_one_cell() -> None:
    state = Map(grid=((1, 2, 1), (4, 3, 4)))
    lens = tf.path("grid").index(1).index(2)
    assert tf.get(state, ["grid", 1, 2]) == tf.get(state, "grid[1][2]") == 4
    assert tf.get(state, "grid.1.2") == tf.get(state, lens) == 4
    assert tf.get(state, tf.at / "grid" // [1, 2]) == 4  # one key step + a raw index path
    assert tf.set_(state, lens, 9) == Map(grid=((1, 2, 1), (4, 3, 9)))
    assert tf.set_(state, ["grid", 1, 2], 4) is state  # unchanged value: same Map


def test_merge_on_sequences_is_index_wise() -> None:
    state = Map(grid=((1, 2, 1), (4, 3, 4), (3, 2, 1)))
    assert tf.merge(state, Map(grid=((7,),))) == Map(grid=((7, 2, 1), (4, 3, 4), (3, 2, 1)))
    # An EMPTY tuple merges as a no-op: the only way to skip a row.
    assert tf.merge(state, Map(grid=((), (8, 8)))) == Map(grid=((1, 2, 1), (8, 8, 4), (3, 2, 1)))
    # A scalar is not a skip: None REPLACES the row.
    assert _grid(tf.merge(state, Map(grid=(None, (8, 8)))))[0] is None
    # A longer source appends; a list source merges into the tuple family.
    assert len(_grid(tf.merge(state, Map(grid=((7,),) * 4)))) == 4
    assert tf.merge(state, Map(grid=[[7]])) == tf.merge(state, Map(grid=((7,),)))


def test_merge_with_on_sequences_is_one_combine_call() -> None:
    calls: list[tuple[Any, Any]] = []

    def spy(d: Any, s: Any) -> Any:
        calls.append((d, s))
        return d

    state = Map(grid=((1, 2), (3, 4)))
    tf.merge_with(state, Map(grid=((None, 0),)), combine=spy)
    assert calls == [(((1, 2), (3, 4)), ((None, 0),))]  # the whole grid, once


def test_out_of_range_index_writes_pad_with_none() -> None:
    state = Map(grid=((1,), (2,), (3,)))
    padded = tf.get(tf.set_(state, ["grid", 5, 0], 9), "grid")  # Any: no longer a Grid
    assert padded == ((1,), (2,), (3,), None, None, (9,))
    assert _grid(tf.set_(state, ["grid", 3, 0], 9)) == ((1,), (2,), (3,), (9,))  # appends
    assert tf.get(state, ["grid", -1, 0]) == 3  # negative: from the end


_rect = st.integers(1, 6).flatmap(
    lambda rows: st.integers(1, 6).flatmap(
        lambda cols: st.tuples(
            st.lists(st.lists(st.integers(1, 9), min_size=cols, max_size=cols), min_size=rows, max_size=rows),
            st.lists(
                st.tuples(
                    st.booleans(),
                    st.integers(0, rows - 1), st.integers(0, cols - 1),
                    st.integers(0, rows - 1), st.integers(0, cols - 1),
                    st.integers(1, 10**9),
                ),
                max_size=30,
            ),
        )
    )
)  # fmt: skip


@settings(max_examples=200, deadline=None, derandomize=True)
@given(_rect)
def test_matches_a_list_reference(case: tuple[list[list[int]], list[tuple[bool, int, int, int, int, int]]]) -> None:
    rect, ops = case
    rows, cols = len(rect), len(rect[0])
    qs: list[AnySub] = [SubrectangleQueries(rect), SubrectangleQueriesMerge(rect), SubrectangleQueriesLazy(rect)]
    ref = RefSubrect(rect)
    for is_update, ra, ca, rb, cb, v in ops:
        if is_update:
            r1, r2 = sorted((ra, rb))
            c1, c2 = sorted((ca, cb))
            for q in qs:
                q.updateSubrectangle(r1, c1, r2, c2, v)
            ref.updateSubrectangle(r1, c1, r2, c2, v)
        else:
            assert [q.getValue(ra, ca) for q in qs] == [ref.getValue(ra, ca)] * 3
    for q in qs:
        check_shape(q, rows, cols)
    assert qs[0].state == qs[1].state  # the two eager spellings build equal states
    assert _grid(qs[0].state) == _initial(ref.m)


@pytest.mark.parametrize(("cls", "updates"), [(SubrectangleQueries, 500), (SubrectangleQueriesLazy, 500),
                                              (SubrectangleQueriesMerge, 20)])  # fmt: skip
def test_max_constraints_full_grid_updates(cls: type[AnySub], updates: int) -> None:
    # 100x100 grid, full-grid updates each followed by a read. The merge
    # spelling (~11 ms per update) runs a few only; FINDINGS has the timings.
    q = cls([[1] * 100 for _ in range(100)])
    t0 = time.perf_counter()
    for i in range(updates):
        q.updateSubrectangle(0, 0, 99, 99, i + 1)
        assert q.getValue(i % 100, (i * 7) % 100) == i + 1
    assert time.perf_counter() - t0 < 5.0
