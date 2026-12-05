"""LeetCode 341. Flatten Nested List Iterator (Medium), solved with triefocals.

LeetCode's NestedInteger interface is not available, so the input is a nested
immutable tuple of ints (``NestedTuple``, a recursive type alias);
``from_lists`` converts the examples' Python lists.

Two iterators, both lazy, both with their whole state in ONE immutables.Map
read and written through triefocals ops:

* ``PathCursorIterator`` - the "obvious" triefocals shape:
  ``Map(root=<nested tuple>, cursor=(2, 0, 1))``, where ``cursor`` is the
  index path of the next candidate leaf. hasNext/next look it up with
  ``tf.has``/``tf.get`` on the absolute path ``["root", *cursor]``, descend
  with ``set_(["cursor", depth], 0)``, back out with ``unset(["cursor", -1])``
  and step with ``update(["cursor", -1], +1)``. Correct and readable, but
  every lookup re-walks the whole path from the root: O(depth) per step,
  O(depth^2) to reach the bottom (friction 3). Kept as the comparison, and
  cross-checked on everything except the depth-2000 run.
* ``NestedIterator`` (the LeetCode class) - the same walk with the cursor
  stored as a stack of ``Frame(items, i, below)`` records:
  ``Map(top=Frame((4, (6,)), 1, Frame(<root>, 1, None)))``. ``top.items`` is
  the tuple the cursor is in, ``top.i`` the index within it, ``below`` the
  parent frame. Every tf path has length <= 3 (``["top", "items", i]``,
  ``"top.i"``), so each step is O(1) whatever the depth. This is the
  classic stack solution - the Map holds the stack instead of a Python list.

Lazy on purpose: flattening everything in ``__init__`` into a list is the
tempting one-liner (and the reference below does exactly that), but it
does all the work up front and holds a second copy of every value; the
iterator should do O(1) amortised work per ``next``. The real subtlety is
``hasNext``: an index can be in range yet lead only to empty sublists
(``[[], [[]]]``), so ``hasNext`` must first "settle" the cursor onto the next
int leaf (skipping empties) - it cannot just test ``tf.has(cursor)``.
Settling is idempotent, so calling hasNext repeatedly is safe.

No Python recursion anywhere in the iterators (the settle step is a loop);
the reference flattener and the random generator are iterative too. Only
``from_lists`` recurses, and it is used only on small literal examples.

## Friction notes

1. Index paths into tuples read well: ``tf.get(t, [2, 0, 1])`` is exactly
   ``t[2][0][1]``, ``tf.has`` answers "in range?" without try/except, and a
   path through an int (``tf.has(t, [1, 0])`` with ``t[1] == 2``) is False,
   not a crash. ``tf.get(5, [0])`` raises KeyError (not IndexError/TypeError)
   - consistent with the Map case.
2. Negative indexes work on tuples (pydash parity): ``update(s, ["cursor",
   -1], inc)`` bumps the last token and ``unset(s, ["cursor", -1])`` pops it
   (unset on a sequence removes and shifts; ``set_`` past the end pads with
   None, so a "push" must be spelled ``set_(["cursor", len], 0)`` with the
   length in hand - no append op, same finding as wave 1). This is what
   makes the cursor-as-tuple-in-a-Map spelling compact. Note the same token
   ``-1`` on an int-keyed Map addresses key -1, not "the last entry" - the
   meaning depends on the container family at that position.
   Negative indexes are documented on ``Lens.index`` (_optics.py) and in
   _containers.py, but not in the raw-path/README docs a user reads first.
3. Deep paths: ``tf.get``/``tf.has`` at depth 2000 work under the default
   recursion limit (1000) - asserted below (``check_deep_ops``; single calls
   take ~5 ms). triefocals-4az.22's fix holds for reads into tuples. But the
   PATH-CURSOR iterator, which does one absolute lookup per descent step,
   is quadratic: measured 0.59 s / 2.3 s / 9.6 s to iterate
   ``(((...(7,)...),), 8)`` at depth 500 / 1000 / 2000 (a 2000-deep chain
   costs ~2000 lookups x ~2000 tokens). The Frame-stack iterator does the
   same depth-2000 walk linearly: ~0.17 s per 2000-deep chain (~85 us per
   step - the tf dispatch cost, not path length). FINDING: a persistent cursor into
   a deep structure wants a *zipper* (focus + path back to the root, O(1)
   moves); triefocals only offers absolute paths from a root, so a deep
   walker must cache the containers along the path itself (the Frame
   stack). A ``tf.zoom``/zipper, or ``get`` returning the parent chain,
   would let PathCursorIterator's spelling keep the Frame version's cost.
4. A tuple is not a path, but the cursor IS naturally a tuple (immutable, a
   Map value). Every lookup converts: ``["root", *cursor]``. Harmless, but
   the friendliest storage type for a path is not a PathLike. (A bare tuple
   passed as a path is read as ONE key - wave-1 finding triefocals-4az.23.)
5. Dataclass attributes in paths: ``tf.update(s, "top.i", inc)`` rebuilds the
   frozen Frame with ``i + 1`` (dotted string, attribute step) and
   ``tf.has(s, ["top", "items", i])`` reaches into the tuple held by a
   dataclass field - Map -> dataclass -> tuple in one path. Reads well.
   The index read and the item read are still two calls (``i =
   get("top.i")`` then ``get(["top", "items", i])``): a path cannot use a
   value read from the same structure ("relative"/computed tokens).
6. merge/merge_with did not fit: the writes are one-token edits (bump an
   index, push/pop a frame). FINDING: ``merge_with`` on two tuples calls
   combine ONCE on the whole pair - ``merge_with(Map(cursor=(2, 0)),
   Map(cursor=(0, 1)), combine=add)`` CONCATENATES to ``(2, 0, 0, 1)``
   rather than adding index-wise. Documented ("sequence vs sequence as ONE
   call"), but the natural reading of "merge with add" on cursors is
   element-wise; plain merge IS index-wise, so the two disagree on
   sequences.
7. Typing: ``type NestedTuple = tuple[int | NestedTuple, ...]`` (3.12 type
   statement) is accepted by mypy --strict. tf.get returns Any, so the
   leaf read needs ``isinstance(v, int)`` anyway (it doubles as the
   int-vs-sublist dispatch) and the Frame read needs a cast. Runtime type
   check (V5 ``.check(T)`` / triefocals-4az.35): the one place a wrong
   value could slip in silently is the input (a list or str inside the
   tuple tree): a list would be ``has``-indexable and iterate fine, a str
   would be descended into char by char and ``isinstance(v, int)`` would
   never fire - ``from_lists`` normalises lists, and ``_settle`` raises
   TypeError on anything that is neither int nor tuple. A ``.check(Frame)``
   on ``"top"`` writes would catch a malformed push; here pushes are only
   ``Frame(...)`` constructor calls, so it would not add much.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any, cast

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
    """The LeetCode class. State: Map(top=Frame | None) - None once exhausted."""

    def __init__(self, nestedList: NestedTuple) -> None:  # noqa: N803 - LC name
        self._s: Map[str, Frame | None] = Map(top=Frame(nestedList, 0, None))

    def _settle(self) -> None:
        """Move the cursor onto the next int leaf, or to top=None if none left."""
        s = self._s
        while (top := tf.get(s, "top")) is not None:
            i = tf.get(s, "top.i")
            if not tf.has(s, ["top", "items", i]):
                # Past the end of this tuple: pop the frame, step the parent.
                s = tf.set_(s, "top", tf.get(s, "top.below"))
                if tf.get(s, "top") is not None:
                    s = tf.update(s, "top.i", _inc)
                continue
            v = tf.get(s, ["top", "items", i])
            if isinstance(v, int):
                break
            if not isinstance(v, tuple):
                raise TypeError(f"expected int or tuple, got {type(v).__name__}")
            s = tf.set_(s, "top", Frame(v, 0, cast(Frame, top)))  # descend
        self._s = s

    def hasNext(self) -> bool:  # noqa: N802 - LC name
        self._settle()
        return tf.get(self._s, "top") is not None

    def next(self) -> int:
        self._settle()
        if tf.get(self._s, "top") is None:
            raise StopIteration
        v = int(tf.get(self._s, ["top", "items", tf.get(self._s, "top.i")]))
        self._s = tf.update(self._s, "top.i", _inc)
        return v


class PathCursorIterator:
    """Same contract; state Map(root=..., cursor=index path). O(depth) per step."""

    def __init__(self, nestedList: NestedTuple) -> None:  # noqa: N803
        self._s: Map[str, Any] = Map(root=nestedList, cursor=(0,))

    def _path(self, s: Map[str, Any]) -> list[Any]:
        return ["root", *tf.get(s, "cursor")]  # a tuple is not a path (friction 4)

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
                s = tf.set_(s, ["cursor", len(path) - 1], 0)  # push token 0
            elif len(path) == 2:
                break  # past the end of the root: exhausted
            else:  # pop the last token, step the new last one
                s = tf.update(tf.unset(s, ["cursor", -1]), ["cursor", -1], _inc)
        self._s = s

    def hasNext(self) -> bool:  # noqa: N802
        self._settle()
        return tf.has(self._s, self._path(self._s))

    def next(self) -> int:
        self._settle()
        v = int(tf.get(self._s, self._path(self._s)))  # KeyError when exhausted
        self._s = tf.update(self._s, ["cursor", -1], _inc)
        return v


# -- verification ---------------------------------------------------------------

type AnyIter = NestedIterator | PathCursorIterator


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
    """((...(leaf,)...),) with `depth` levels, built without recursion."""
    x: NestedTuple = (leaf,)
    for _ in range(depth - 1):
        x = (x,)
    return x


def random_nested(rng: random.Random) -> NestedTuple:
    """Random tree with plenty of empty sublists; built bottom-up iteratively."""
    pool: list[int | NestedTuple] = []
    for _ in range(rng.randint(0, 12)):
        r = rng.random()
        if r < 0.5 or not pool:
            pool.append(rng.randint(-(10**6), 10**6) if rng.random() < 0.8 else ())
        else:  # wrap a random contiguous run of the pool into a sublist
            a = rng.randrange(len(pool))
            b = rng.randint(a, len(pool))
            pool[a:b] = [tuple(pool[a:b])]
    return tuple(pool)


def both(xs: NestedTuple) -> list[int]:
    a, b = drain(NestedIterator(xs)), drain(PathCursorIterator(xs))
    assert a == b == reference_flatten(xs), (xs, a, b)
    return a


def check_examples() -> None:
    # Official examples.
    assert both(from_lists([[1, 1], 2, [1, 1]])) == [1, 1, 2, 1, 1]
    assert both(from_lists([1, [4, [6]]])) == [1, 4, 6]

    # Empty-sublist edge cases.
    assert both(()) == []
    assert both(from_lists([[]])) == []
    assert both(from_lists([[], [[]], [[[]]]])) == []
    assert both(from_lists([[], [1]])) == [1]
    assert both(from_lists([[1], []])) == [1]
    assert both(from_lists([[], [[], [2, []], []], 3, [[[]]]])) == [2, 3]
    # Value-range extremes and a 500-wide level.
    assert both((-(10**6), (10**6,), 0)) == [-(10**6), 10**6, 0]
    wide = tuple(range(500))
    assert both((wide, (wide,))) == [*wide, *wide]

    # hasNext is idempotent; next after exhaustion is loud.
    for cls in (NestedIterator, PathCursorIterator):
        it: AnyIter = cls(from_lists([[], [5, []], [[6]]]))
        assert it.hasNext() and it.hasNext() and it.next() == 5
        assert it.hasNext() and it.hasNext() and it.next() == 6
        assert not it.hasNext() and not it.hasNext()
        try:
            it.next()
            raise AssertionError("next() past the end must raise")
        except (StopIteration, KeyError):
            pass

    # Persistence: a state snapshot mid-iteration replays the rest exactly.
    it2 = NestedIterator(from_lists([1, [2, [3, 4]], 5]))
    assert it2.next() == 1 and it2.next() == 2
    snap = it2._s
    assert drain(it2) == [3, 4, 5]
    it2._s = snap
    assert drain(it2) == [3, 4, 5]

    # Bad leaves are refused, not silently walked (friction 7).
    for bad in (("ab",), ([1],)):
        for cls in (NestedIterator, PathCursorIterator):
            try:
                cls(cast(NestedTuple, bad)).hasNext()
                raise AssertionError("non-int, non-tuple leaf must raise")
            except TypeError:
                pass


def check_deep_ops() -> None:
    """Friction 3: tf.get/tf.has at depth ~2000, default recursion limit."""
    deep = chain(2000, 7)
    path = [0] * 2000
    assert tf.get(deep, path) == 7
    assert tf.has(deep, path) and not tf.has(deep, [*path, 0])
    assert tf.get(Map(root=deep), ["root", *path]) == 7
    assert tf.get(Map(root=deep), tf.at().key("root") // path) == 7

    # The Frame iterator walks depth 2000 (and back out) in linear time.
    t0 = time.perf_counter()
    assert drain(NestedIterator((chain(2000, 7), 8, chain(2000, 9)))) == [7, 8, 9]
    frame_s = time.perf_counter() - t0
    assert frame_s < 2.0, frame_s

    # The path-cursor iterator is quadratic in depth; run it at 400 only
    # (depth 2000 takes ~10 s - see friction 3).
    t0 = time.perf_counter()
    assert drain(PathCursorIterator((chain(400, 7), 8))) == [7, 8]
    path_s = time.perf_counter() - t0
    print(f"  depth-2000 x2 Frame iterator: {frame_s:.3f}s; depth-400 path cursor: {path_s:.3f}s")


def check_random() -> None:
    rng = random.Random(341)
    for _ in range(400):
        xs = random_nested(rng)
        expected = reference_flatten(xs)
        assert both(xs) == expected
        # Interleave extra hasNext calls at random against the reference.
        it = NestedIterator(xs)
        got: list[int] = []
        while True:
            for _ in range(rng.randint(0, 2)):
                it.hasNext()
            if not it.hasNext():
                break
            got.append(it.next())
        assert got == expected


def main() -> None:
    check_examples()
    check_deep_ops()
    check_random()
    print("0341 Flatten Nested List Iterator: all asserts passed")


if __name__ == "__main__":
    main()
