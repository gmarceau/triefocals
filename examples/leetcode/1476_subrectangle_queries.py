"""LeetCode 1476. Subrectangle Queries (Medium), solved with triefocals.

The matrix lives in ONE immutables.Map as a tuple of row tuples, read and
written only through triefocals INDEX paths (every wave-1 solution kept its
state in Maps; this one exercises ``[i]`` segments into immutable tuples):

    state: Map[str, Any] = Map(grid=((1, 2, 1), (4, 3, 4), ...))

Four solutions, cross-checked against each other and a plain list-of-lists
reference:

* ``SubrectangleQueries`` (kept, eager): one ``tf.set_(state, ["grid", r],
  row')`` per updated row, where ``row' = row[:col1] + fill + row[col2+1:]``.
  getValue is one ``tf.get(state, ["grid", r, c])``.
* ``SubrectangleQueriesMerge`` (eager): one ``tf.merge`` per update. The
  source is a grid-shaped tuple: ``()`` for each row above ``row1`` (an empty
  sequence merges into nothing - friction 3), then one row per updated row
  holding the row's own untouched prefix ``[:col1]`` followed by
  ``newValue * width``; rows below ``row2`` and cells right of ``col2`` are
  simply omitted (a shorter source sequence leaves the destination's tail).
* ``SubrectangleQueriesSetCell`` (bead option a): one ``tf.set_`` per CELL,
  ``["grid", r, c]``. Correct, and every write rebuilds a row tuple AND the
  grid tuple - friction 2 has the cost.
* ``SubrectangleQueriesLazy`` (bead option b): the grid is never written; a
  ``history`` tuple of rectangles grows by one ``tf.merge_with(...,
  combine=operator.add)`` per update and getValue scans it newest-first.

Auxiliary state outside the Map: none. ``rows``/``cols`` are read off the
grid tuple (``len`` is not a triefocals op).

## Friction notes

1. Index paths into tuples just work for reads and writes:
   ``tf.get(state, ["grid", r, c])``, ``"grid[1][2]"`` and ``"grid.1.2"``
   all read the same cell, and ``set_`` returns a new Map whose untouched
   row tuples are shared (``is``) with the old grid. Persistence makes the
   snapshot assertions in the self-check free. ``set_`` of an unchanged value
   returns the same Map object, as does a no-op merge.
2. Cost (max constraints: 500 full-grid updates on 100x100, each followed by
   a getValue; measured on this machine):
   * per-cell ``set_`` (option a): ~93 ms per update, ~46 s for 500. Each
     write walks the path and rebuilds the row tuple (O(cols)) AND the grid
     tuple (O(rows)): 10^4 walks and ~2*10^6 element copies per update.
   * one ``tf.merge`` per update: ~11 ms per update, ~5.6 s for 500 - merge
     walks the source index-wise and dispatches per CELL (~1 us per cell)
     even where a whole row is replaced.
   * per-row ``set_`` (kept): ~0.8 ms per update, ~0.39 s for 500 - 100
     walks of a 2-segment path, each rebuilding one grid tuple; the row is
     built with plain tuple slicing.
   * ``tf.update(state, "grid", splice_rows)``: ~0.04 ms per update, but the
     library does nothing there - the whole edit is a Python function over
     the grid tuple.
   * lazy: ~5 us per update+get at this shape (the newest rectangle always
     hits); its worst case is a miss scanning all <=500 rectangles.
   FINDING (range write): there is no range/slice write - ``set_``
   addresses ONE slot, so "fill this rectangle" is a loop of set_ calls or a
   hand-built merge source. A ``set_`` over slice segments (``["grid",
   slice(r1, r2+1), slice(c1, c2+1)]``) or a Traversal-based set (V6
   ``each``/``filter``) would say it in one call. FINDING (merge speed):
   index-wise merge of a long scalar run costs ~14x the per-row set_ that
   produces the same tuples; a fast path for "source sequence of scalars
   replaces this slice" would close most of it.
3. merge as a sub-grid editor - exact observed behavior on
   ``Map(grid=((1,2,1),(4,3,4),(3,2,1)))``:
   * sequences DO merge index-wise: ``Map(grid=((7,),))`` changes only cell
     (0,0); ``Map(grid=((7,7,7),))`` replaces row 0 and keeps rows 1..2.
   * a SHORTER source keeps the destination tail; a LONGER source appends
     (``((7,),)*4`` grows the grid to 4 rows, the 4th being ``(7,)``).
   * merge cannot skip index 0 with a scalar/None: ``(None, (8, 8))``
     REPLACES row 0 with ``None`` (source scalar replaces). The skip that
     works is an EMPTY tuple: ``((), (8, 8))`` leaves row 0 untouched and
     sets (1,0),(1,1) - so updating rows 1..2 only is
     ``Map(grid=((), row1', row2'))``. That is the trick the merge variant
     uses; it is not documented as a "skip" and reads like a puzzle - it is
     really "an empty sequence merges into anything as a no-op".
   * inside a row there is no skip at all: cells are scalars, and every
     source scalar replaces. To start at ``col1`` the source must repeat the
     row's current prefix ``row[:col1]`` (merge sees equal values; harmless
     but it is a read-modify-write after all). FINDING: a "hole" sentinel
     (``tf.SKIP`` / ``tf.KEEP``) usable as a merge-source placeholder would
     make index-wise merge a true sparse editor for sequences. Today the
     cheapest sparse spelling for sequences is a Map source - but that is
     a family mismatch: ``Map(grid=Map({1: Map({1: 0})}))`` REPLACES the
     whole grid with the Map (destination family wins only mapping-into-
     mapping), and a dict source lands verbatim, so a sparse index-keyed
     source is not an option.
   * a list source merges into a tuple fine (``Map(grid=[[7]])`` -> tuple
     grid with (0,0)=7): the destination family wins for sequences too.
4. merge_with on sequences is all-or-nothing: the docs say a
   sequence-vs-sequence collision is ONE combine call for the whole pair, and
   indeed ``merge_with(state, Map(grid=((None, 0),)), combine=keep_if_none)``
   gets ``combine(old_grid, ((None, 0),))`` once - so combine cannot act as
   a per-cell "skip None" rule. It is exactly right for the lazy history,
   though: ``merge_with(state, Map(history=(rect,)), combine=operator.add)``
   appends ``rect`` in one walk and reads well (steering idiom). The
   alternatives - ``tf.update(state, "history", lambda h: h + (rect,))``
   and ``tf.set_(state, ["history", len(h)], rect)`` (an index write ONE
   past the end appends) - work too; update is the most obvious, merge_with
   wins only if other fields are edited in the same walk.
5. Out-of-range index writes are silent: ``set_(state, ["grid", 5, 0], 9)``
   on a 3-row grid pads with ``None`` rows: ``(..., None, None, (9,))``, and
   ``["grid", 3, 0]`` appends a 1-cell row. Negative indices address from
   the end, Python-style (``["grid", -1, 0]``). Both are pydash parity, and
   both mean an off-by-one in row2/col2 corrupts the grid shape instead of
   raising. A V5 ``.check(tuple[tuple[int, ...], ...])`` would catch the
   ``None`` padding but not a ragged row of ints; only a shape-aware check
   (rows x cols) would. The self-check asserts the shape after every op.
6. FINDING (Lens footgun, silent corruption): ``tf.at`` takes a TYPE, not a
   key - but ``tf.at("grid")`` is accepted at runtime (root="grid", no
   steps) and is the IDENTITY lens. So ``tf.at("grid").index(1).index(2)``
   (the spelling the bead text suggested) addresses ``state[1][2]``, and
   ``set_`` returns ``Map({1: (None, None, 9), 'grid': ...})`` - a new
   int key at the root, padded with None, no error; ``tf.get`` on it says
   missing. mypy --strict does reject ``at("grid")`` (str is not a type),
   so typed code is safe; untyped/REPL code is not. ``at()`` should raise
   TypeError for a non-type argument. Correct spellings:
   ``tf.path("grid").index(r).index(c)`` or ``tf.at().key("grid").index(r)
   .index(c)``.
7. Typing: ``tf.get`` on a token-list path returns Any, hence the ``int()``
   in ``getValue`` and ``_grid``'s cast. ``State = Map[str, Any]`` because
   the lazy variant mixes a grid and a history under one Map; nothing stops
   a ``str`` newValue landing in a cell (LeetCode never sends one, but
   ``set_`` and merge accept anything). A V5 check on ``Map[str, Grid]`` or
   the checked-merge spike (triefocals-4az.35) would catch it; nothing today.
8. Lazy verdict: triefocals has little to say there - the scan over
   history is plain Python over a tuple; the library only stores and
   appends it. It is the fastest at these bounds (500 ops caps the scan),
   but it is not a matrix. Per-row ``set_`` is kept as the official class:
   every cell read is one index path, every update is one index write per
   row with untouched rows shared, and it is 14x faster than the merge
   spelling, which reads more declaratively but needs the ``()`` row-skip
   and the repeated prefix (friction 3) to say the same thing.
"""

from __future__ import annotations

import operator
import random
import time
from typing import Any

from immutables import Map

import triefocals as tf

Grid = tuple[tuple[int, ...], ...]
Rect = tuple[int, int, int, int, int]  # row1, col1, row2, col2, newValue
State = Map[str, Any]


def _grid(state: State) -> Grid:
    g: Grid = tf.get(state, "grid")
    return g


class SubrectangleQueries:
    """Eager: one index write per updated row (kept; friction 2 and 8)."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        self.state: State = Map(grid=tuple(tuple(row) for row in rectangle))

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        s = self.state
        fill = (newValue,) * (col2 - col1 + 1)
        for r in range(row1, row2 + 1):
            row: tuple[int, ...] = tf.get(s, ["grid", r])
            s = tf.set_(s, ["grid", r], row[:col1] + fill + row[col2 + 1 :])
        self.state = s

    def getValue(self, row: int, col: int) -> int:
        return int(tf.get(self.state, ["grid", row, col]))


class SubrectangleQueriesMerge:
    """Eager: one merge per update (friction 3)."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        self.state: State = Map(grid=tuple(tuple(row) for row in rectangle))

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        g = _grid(self.state)
        fill = (newValue,) * (col2 - col1 + 1)
        # () = "leave this row alone"; each updated row repeats its own prefix
        # (no in-row skip exists); rows past row2 and cells past col2 are omitted.
        source: Grid = ((),) * row1 + tuple(g[r][:col1] + fill for r in range(row1, row2 + 1))
        self.state = tf.merge(self.state, Map(grid=source))

    def getValue(self, row: int, col: int) -> int:
        return int(tf.get(self.state, ["grid", row, col]))


class SubrectangleQueriesSetCell:
    """Eager, one set_ per cell (bead option a; friction 2 has the cost)."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        self.state: State = Map(grid=tuple(tuple(row) for row in rectangle))

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        s = self.state
        for r in range(row1, row2 + 1):
            for c in range(col1, col2 + 1):
                s = tf.set_(s, ["grid", r, c], newValue)
        self.state = s

    def getValue(self, row: int, col: int) -> int:
        return int(tf.get(self.state, tf.path("grid").index(row).index(col)))


class SubrectangleQueriesLazy:
    """Lazy: never write the grid; append rectangles, scan newest-first."""

    def __init__(self, rectangle: list[list[int]]) -> None:
        empty: tuple[Rect, ...] = ()
        self.state: State = Map(grid=tuple(tuple(row) for row in rectangle), history=empty)

    def updateSubrectangle(self, row1: int, col1: int, row2: int, col2: int, newValue: int) -> None:
        rect: Rect = (row1, col1, row2, col2, newValue)
        # sequence vs sequence is ONE combine call: old_history + (rect,) (friction 4)
        self.state = tf.merge_with(self.state, Map(history=(rect,)), combine=operator.add)

    def getValue(self, row: int, col: int) -> int:
        history: tuple[Rect, ...] = tf.get(self.state, "history")
        for r1, c1, r2, c2, v in reversed(history):
            if r1 <= row <= r2 and c1 <= col <= c2:
                return v
        return int(tf.get(self.state, ["grid", row, col]))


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


AnySub = SubrectangleQueries | SubrectangleQueriesMerge | SubrectangleQueriesSetCell | SubrectangleQueriesLazy
CLASSES: tuple[type[AnySub], ...] = (
    SubrectangleQueries, SubrectangleQueriesMerge, SubrectangleQueriesSetCell, SubrectangleQueriesLazy)


def check_shape(q: AnySub, rows: int, cols: int) -> None:
    """The grid never changes shape and holds only ints (friction 5)."""
    g = _grid(q.state)
    assert isinstance(g, tuple) and len(g) == rows
    assert all(isinstance(row, tuple) and len(row) == cols for row in g)
    assert all(type(x) is int for row in g for x in row)


def run(cls: type[AnySub], ops: list[str], args: list[list[Any]]) -> list[int | None]:
    """LeetCode-style driver: ops[0] is the constructor."""
    assert ops[0] == "SubrectangleQueries"
    q = cls(*args[0])
    rows, cols = len(args[0][0]), len(args[0][0][0])
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        out.append(getattr(q, op)(*a))
        check_shape(q, rows, cols)
    return out


def check_examples(cls: type[AnySub]) -> None:
    # Official example 1.
    assert run(
        cls,
        ["SubrectangleQueries", "getValue", "updateSubrectangle", "getValue", "getValue",
         "updateSubrectangle", "getValue", "getValue"],
        [[[[1, 2, 1], [4, 3, 4], [3, 2, 1], [1, 1, 1]]], [0, 2], [0, 0, 3, 2, 5], [0, 2], [3, 1],
         [3, 0, 3, 2, 10], [3, 1], [0, 2]],
    ) == [None, 1, None, 5, 5, None, 10, 5]

    # Official example 2.
    assert run(
        cls,
        ["SubrectangleQueries", "getValue", "updateSubrectangle", "getValue", "getValue",
         "updateSubrectangle", "getValue"],
        [[[[1, 1, 1], [2, 2, 2], [3, 3, 3]]], [0, 0], [0, 0, 2, 2, 100], [0, 0], [2, 2],
         [1, 1, 2, 2, 20], [2, 2]],
    ) == [None, 1, None, 100, 100, None, 20]

    # 1x1 grid: the whole grid is one cell; max value boundary.
    q = cls([[7]])
    assert q.getValue(0, 0) == 7
    q.updateSubrectangle(0, 0, 0, 0, 10**9)
    assert q.getValue(0, 0) == 10**9
    check_shape(q, 1, 1)

    # Interior rectangle (row1, col1 > 0, row2, col2 < last): the border is
    # untouched - exercises the () row skip and the repeated row prefix.
    q = cls([[r * 10 + c for c in range(5)] for r in range(4)])
    q.updateSubrectangle(1, 2, 2, 3, 99)
    for r in range(4):
        for c in range(5):
            want = 99 if 1 <= r <= 2 and 2 <= c <= 3 else r * 10 + c
            assert q.getValue(r, c) == want, (r, c)
    check_shape(q, 4, 5)

    # Single-row and single-column strips, last row / last column; a later
    # overlapping update wins over an earlier one.
    q = cls([[0] * 3 for _ in range(3)])
    q.updateSubrectangle(2, 0, 2, 2, 1)  # last row
    q.updateSubrectangle(0, 2, 2, 2, 2)  # last column, overlaps (2,2)
    assert [[q.getValue(r, c) for c in range(3)] for r in range(3)] == [[0, 0, 2], [0, 0, 2], [1, 1, 2]]

    # Persistence: a snapshot of the state is untouched by later updates, and
    # unchanged rows are shared with the previous grid.
    q = cls([[1, 2], [3, 4], [5, 6]])
    snap = q.state
    q.updateSubrectangle(1, 0, 1, 1, 0)
    assert tf.get(snap, "grid") == ((1, 2), (3, 4), (5, 6))
    if not isinstance(q, SubrectangleQueriesLazy):
        assert _grid(q.state)[0] is _grid(snap)[0] and _grid(q.state)[2] is _grid(snap)[2]
    q.state = snap  # restore, then continue from it
    assert q.getValue(1, 1) == 4


def check_random(cls: type[AnySub]) -> None:
    rng = random.Random(1476)
    for _ in range(300):
        rows, cols = rng.randint(1, 6), rng.randint(1, 6)
        rect = [[rng.randint(1, 9) for _ in range(cols)] for _ in range(rows)]
        q, ref = cls(rect), RefSubrect(rect)
        for _ in range(rng.randint(1, 30)):
            if rng.random() < 0.4:
                r1, r2 = sorted((rng.randrange(rows), rng.randrange(rows)))
                c1, c2 = sorted((rng.randrange(cols), rng.randrange(cols)))
                v = rng.randint(1, 10**9)
                q.updateSubrectangle(r1, c1, r2, c2, v)
                ref.updateSubrectangle(r1, c1, r2, c2, v)
            else:
                r, c = rng.randrange(rows), rng.randrange(cols)
                assert q.getValue(r, c) == ref.getValue(r, c)
        check_shape(q, rows, cols)
        if not isinstance(q, SubrectangleQueriesLazy):
            assert _grid(q.state) == tuple(tuple(row) for row in ref.m)


def check_agree() -> None:
    """The three eager variants build equal states, op by op."""
    rng = random.Random(14760)
    rect = [[rng.randint(1, 9) for _ in range(8)] for _ in range(7)]
    a, b, m = SubrectangleQueries(rect), SubrectangleQueriesSetCell(rect), SubrectangleQueriesMerge(rect)
    for _ in range(500):
        r1, r2 = sorted((rng.randrange(7), rng.randrange(7)))
        c1, c2 = sorted((rng.randrange(8), rng.randrange(8)))
        v = rng.randint(1, 99)
        a.updateSubrectangle(r1, c1, r2, c2, v)
        b.updateSubrectangle(r1, c1, r2, c2, v)
        m.updateSubrectangle(r1, c1, r2, c2, v)
        assert a.state == b.state == m.state


def scale_smoke(cls: type[AnySub], updates: int) -> float:
    """Max-size grid, full-grid updates interleaved with reads (friction 2)."""
    q = cls([[1] * 100 for _ in range(100)])
    t0 = time.perf_counter()
    for i in range(updates):
        q.updateSubrectangle(0, 0, 99, 99, i + 1)
        assert q.getValue(i % 100, (i * 7) % 100) == i + 1
    return time.perf_counter() - t0


def main() -> None:
    for cls in CLASSES:
        check_examples(cls)
        check_random(cls)
    check_agree()
    # Max constraints: 500 ops on 100x100 for the kept and lazy classes. The
    # slower spellings run a few updates only - friction 2 has their full cost.
    scale_smoke(SubrectangleQueries, 500)
    scale_smoke(SubrectangleQueriesLazy, 500)
    scale_smoke(SubrectangleQueriesMerge, 20)
    scale_smoke(SubrectangleQueriesSetCell, 5)
    print("1476 Subrectangle Queries: all asserts passed")


if __name__ == "__main__":
    main()
