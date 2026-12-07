"""LeetCode 341. Flatten Nested List Iterator - a lazy cursor kept in one Map.

Implement an iterator (``next`` / ``hasNext``) over the integers of a nested
list, in order. LeetCode's ``NestedInteger`` is not available, so the input is
a nested tuple of ints (``NestedTuple``); ``from_lists`` converts the examples.

The subtlety is ``hasNext``: an index can be in range yet lead only to empty
sublists (``[[], [[]]]``), so ``hasNext`` first *settles* the cursor onto the
next int leaf. Settling is idempotent, and nothing is flattened up front.

What this shows:

- Paths that cross containers of different kinds: ``["top", "items", i]``
  goes Map -> frozen dataclass field -> tuple index, and
  ``tf.update(s, "top.i", inc)`` rebuilds the frozen ``Frame`` with ``i + 1``.
- ``tf.has`` on an index path as an "in range?" test, no try/except.
- Index paths into nested tuples at depth 2000 (``tf.get`` / ``tf.has`` on a
  2000-token path) under the default recursion limit; ``tf.at / "root" //
  path`` steps into one key, then appends the raw index path.
- Why ``NestedIterator`` keeps a stack of ``Frame`` records instead of an
  absolute index path: every tf path stays <= 3 long, so a step is O(1) at
  any depth. ``PathCursorIterator`` (secondary, for contrast) keeps the
  obvious ``cursor=(2, 0, 1)`` index path and looks up ``["root", *cursor]``
  each step - readable, with neat negative-index edits (``update(["cursor",
  -1], inc)`` bumps the last token, ``unset(["cursor", -1])`` pops it), but
  every lookup re-walks from the root: quadratic in depth.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

type NestedTuple = tuple[int | NestedTuple, ...]
type NestedList = list[int | NestedList]


def from_lists(xs: NestedList) -> NestedTuple:
    """Nested lists -> nested tuples (recursive: small literal examples only)."""
    return tuple(x if isinstance(x, int) else from_lists(x) for x in xs)


def _inc(i: int) -> int:
    return i + 1


@dataclass(frozen=True, slots=True)
class Frame:
    """One level of the cursor: the tuple we are in, our index, the parent."""

    items: NestedTuple
    i: int
    below: Frame | None


class NestedIterator:
    """The LeetCode class. State: ``Map(top=Frame | None)``, None once exhausted."""

    def __init__(self, nestedList: NestedTuple) -> None:
        self._s: Map[str, Frame | None] = Map(top=Frame(nestedList, 0, None))

    def _settle(self) -> None:
        """Move the cursor onto the next int leaf, or to top=None if none left."""
        s = self._s
        while (top := tf.get(s, "top")) is not None:
            i = tf.get(s, "top.i")  # a path cannot embed a value read from s itself
            if not tf.has(s, ["top", "items", i]):
                # Past the end of this tuple: pop the frame, step the parent.
                s = tf.set_(s, "top", tf.get(s, "top.below"))
                if tf.get(s, "top") is not None:
                    s = tf.update(s, "top.i", _inc)
                continue
            v = tf.get(s, ["top", "items", i])
            if isinstance(v, int):
                break
            if not isinstance(v, tuple):  # a str would otherwise be walked char by char
                raise TypeError(f"expected int or tuple, got {type(v).__name__}")
            s = tf.set_(s, "top", Frame(v, 0, top))  # descend
        self._s = s

    def hasNext(self) -> bool:
        self._settle()
        return tf.get(self._s, "top") is not None

    def next(self) -> int:
        self._settle()
        if tf.get(self._s, "top") is None:
            raise StopIteration
        # Raw-path get returns Any; _settle just checked the leaf is an int.
        v: int = tf.get(self._s, ["top", "items", tf.get(self._s, "top.i")])
        self._s = tf.update(self._s, "top.i", _inc)
        return v


class PathCursorIterator:
    """Secondary: ``Map(root=..., cursor=index path)``. O(depth) per step."""

    def __init__(self, nestedList: NestedTuple) -> None:
        self._s: Map[str, Any] = Map(root=nestedList, cursor=(0,))

    def _path(self, s: Map[str, Any]) -> list[Any]:
        # The cursor is naturally a tuple, but a bare tuple is ONE key, not a path.
        return ["root", *tf.get(s, "cursor")]

    def _settle(self) -> None:
        s = self._s
        while True:
            path = self._path(s)
            if tf.has(s, path):
                v = tf.get(s, path)
                if isinstance(v, int):
                    break
                if not isinstance(v, tuple):
                    raise TypeError(f"expected int or tuple, got {type(v).__name__}")
                s = tf.set_(s, ["cursor", len(path) - 1], 0)  # push token 0 (no append op)
            elif len(path) == 2:
                break  # past the end of the root: exhausted
            else:  # pop the last token, step the new last one
                s = tf.update(tf.unset(s, ["cursor", -1]), ["cursor", -1], _inc)
        self._s = s

    def hasNext(self) -> bool:
        self._settle()
        return tf.has(self._s, self._path(self._s))

    def next(self) -> int:
        self._settle()
        v: int = tf.get(self._s, self._path(self._s))  # KeyError when exhausted
        self._s = tf.update(self._s, ["cursor", -1], _inc)
        return v


# -- test helpers ----------------------------------------------------------------

AnyIter = NestedIterator | PathCursorIterator
IMPLS = pytest.mark.parametrize("cls", [NestedIterator, PathCursorIterator])


def drain(it: AnyIter) -> list[int]:
    """The judge's loop."""
    res: list[int] = []
    while it.hasNext():
        res.append(it.next())
    return res


def reference_flatten(xs: NestedTuple) -> list[int]:
    """Plain eager flatten with an explicit stack (no recursion)."""
    out: list[int] = []
    stack: list[Any] = [iter(xs)]
    while stack:
        x = next(stack[-1], None)
        if x is None:
            stack.pop()
        elif isinstance(x, int):
            out.append(x)
        else:
            stack.append(iter(x))
    return out


def chain(depth: int, leaf: int) -> NestedTuple:
    """``((...(leaf,)...),)`` with ``depth`` levels, built without recursion."""
    x: NestedTuple = (leaf,)
    for _ in range(depth - 1):
        x = (x,)
    return x


def both(xs: NestedTuple) -> list[int]:
    a, b = drain(NestedIterator(xs)), drain(PathCursorIterator(xs))
    assert a == b == reference_flatten(xs)
    return a


# -- tests -----------------------------------------------------------------------


def test_official_examples() -> None:
    assert both(from_lists([[1, 1], 2, [1, 1]])) == [1, 1, 2, 1, 1]
    assert both(from_lists([1, [4, [6]]])) == [1, 4, 6]


@pytest.mark.parametrize(
    ("nested", "flat"),
    [
        ([], []),
        ([[]], []),
        ([[], [[]], [[[]]]], []),
        ([[], [1]], [1]),
        ([[1], []], [1]),
        ([[], [[], [2, []], []], 3, [[[]]]], [2, 3]),
        ([-(10**6), [10**6], 0], [-(10**6), 10**6, 0]),
    ],
)
def test_empty_sublists_are_skipped(nested: NestedList, flat: list[int]) -> None:
    assert both(from_lists(nested)) == flat


def test_a_wide_level() -> None:
    wide = tuple(range(500))
    assert both((wide, (wide,))) == [*wide, *wide]


@IMPLS
def test_hasnext_is_idempotent_and_next_past_the_end_raises(cls: type[AnyIter]) -> None:
    it = cls(from_lists([[], [5, []], [[6]]]))
    assert it.hasNext() and it.hasNext() and it.next() == 5
    assert it.hasNext() and it.hasNext() and it.next() == 6
    assert not it.hasNext() and not it.hasNext()
    with pytest.raises((StopIteration, KeyError)):
        it.next()


def test_a_mid_iteration_snapshot_replays_the_rest() -> None:
    it = NestedIterator(from_lists([1, [2, [3, 4]], 5]))
    assert it.next() == 1 and it.next() == 2
    snap = it._s
    assert drain(it) == [3, 4, 5]
    it._s = snap
    assert drain(it) == [3, 4, 5]


@IMPLS
@pytest.mark.parametrize("bad", [("ab",), ([1],)])
def test_non_int_non_tuple_leaves_are_refused(cls: type[AnyIter], bad: object) -> None:
    with pytest.raises(TypeError):
        cls(cast(NestedTuple, bad)).hasNext()


def test_index_paths_into_tuples() -> None:
    t = from_lists([1, 2, [3, [4, 5]]])
    assert tf.get(t, [2, 1, 0]) == 4  # t[2][1][0]
    assert tf.has(t, [2, 1]) and not tf.has(t, [3])
    assert not tf.has(t, [1, 0])  # through an int: False, not a crash
    assert tf.get(t, [-1, -1, -1]) == 5  # negative indexes, Python-style
    # Push and pop on a tuple-valued field, as PathCursorIterator does:
    s = Map(cursor=(2, 0))
    assert tf.set_(s, ["cursor", 2], 0) == Map(cursor=(2, 0, 0))
    assert tf.unset(s, ["cursor", -1]) == Map(cursor=(2,))
    assert tf.update(s, ["cursor", -1], _inc) == Map(cursor=(2, 1))


def test_paths_cross_map_dataclass_and_tuple() -> None:
    s = Map(top=Frame((4, (6,)), 1, None))
    assert tf.get(s, ["top", "items", 1, 0]) == 6
    s2 = tf.update(s, "top.i", _inc)  # rebuilds the frozen Frame
    assert tf.get(s2, "top") == Frame((4, (6,)), 2, None) and tf.get(s, "top.i") == 1


def test_reads_at_depth_2000() -> None:
    deep = chain(2000, 7)
    path = [0] * 2000
    assert tf.get(deep, path) == 7
    assert tf.has(deep, path) and not tf.has(deep, [*path, 0])
    assert tf.get(Map(root=deep), ["root", *path]) == 7
    assert tf.get(Map(root=deep), tf.at / "root" // path) == 7


def test_frame_iterator_walks_depth_2000_in_linear_time() -> None:
    t0 = time.perf_counter()
    assert drain(NestedIterator((chain(2000, 7), 8, chain(2000, 9)))) == [7, 8, 9]
    assert time.perf_counter() - t0 < 2.0  # ~0.35 s; the path cursor would take ~20 s


def test_path_cursor_iterator_at_moderate_depth() -> None:
    # Quadratic in depth (0.6 s / 2.3 s / 9.6 s at 500 / 1000 / 2000 when
    # measured), so the default run keeps it shallow.
    assert drain(PathCursorIterator((chain(300, 7), 8))) == [7, 8]


@st.composite
def nested_tuples(draw: st.DrawFn) -> NestedTuple:
    """Random trees with plenty of empty sublists, built bottom-up (no recursion)."""
    pool: list[int | NestedTuple] = []
    for _ in range(draw(st.integers(0, 12))):
        if not pool or draw(st.booleans()):
            pool.append(draw(st.integers(-(10**6), 10**6) | st.just(())))
        else:  # wrap a contiguous run of the pool into a sublist
            a = draw(st.integers(0, len(pool) - 1))
            b = draw(st.integers(a, len(pool)))
            pool[a:b] = [tuple(pool[a:b])]
    return tuple(pool)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(nested_tuples(), st.lists(st.integers(0, 2), max_size=40))
def test_matches_an_eager_flatten(xs: NestedTuple, extra_hasnext: list[int]) -> None:
    expected = both(xs)
    # Interleave extra hasNext calls: settling must be idempotent.
    it, got, calls = NestedIterator(xs), [], iter(extra_hasnext)
    while True:
        for _ in range(next(calls, 0)):
            it.hasNext()
        if not it.hasNext():
            break
        got.append(it.next())
    assert got == expected
