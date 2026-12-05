"""LeetCode 155. Min Stack - on a persistent array built from one Map.

Design a stack with push, pop, top and getMin, each in constant time.

What this shows:

- A small persistent data structure (``PArray``) whose whole state is one
  ``immutables.Map``, read and written only through ``tf.get`` / ``tf.set_`` /
  ``tf.update`` / ``tf.unset``. Every op returns a new value; old versions
  never change, so snapshot-and-compare tests come for free.
- Raw-path int tokens addressing int Map keys: ``["items", 3]`` is key ``3``
  of the ``"items"`` Map - no lens needed.
- ``tf.path("size")`` as a named, reusable path; ``tf.update`` with a lambda
  as a counter bump.
- Composite values instead of a multi-path write: each stack depth is ONE
  frozen ``Entry(val, min_so_far)``, so push/pop are one write each and the
  two views (top, min) can never drift apart.

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

T = TypeVar("T")

SIZE = tf.path("size")


def _slot(i: int) -> list[Any]:
    # The one place an item path is spelled. List form on purpose: the dotted
    # "items.3" READS int key 3 (str->int fallback) but on a fresh slot WRITES
    # str key "3".
    return ["items", i]


class PArray(Generic[T]):
    """A persistent array: every op returns a new PArray; old ones never change.

    State layout (one Map; the size counter is owned by append/pop)::

        Map(size=n, items=Map({0: v0, 1: v1, ..., n-1: v_{n-1}}))
    """

    __slots__ = ("_m",)

    def __init__(self, items: Iterable[T] = ()) -> None:
        m: Map[str, Any] = Map(size=0, items=Map())
        for v in items:
            m = PArray._append(m, v)
        self._m = m

    @classmethod
    def _wrap(cls, m: Map[str, Any]) -> "PArray[T]":
        arr: PArray[T] = cls.__new__(cls)
        arr._m = m
        return arr

    @staticmethod
    def _append(m: Map[str, Any], v: Any) -> Map[str, Any]:
        # No "push" write on index paths: append is set_ at slot n + a size bump.
        n = tf.get(m, SIZE)
        return tf.update(tf.set_(m, _slot(n), v), SIZE, lambda k: k + 1)

    def _check(self, i: int) -> None:
        # Bounds are ours: tf.get would raise KeyError, tf.set_ would create.
        if not 0 <= i < len(self):
            raise IndexError(f"PArray index {i} out of range for length {len(self)}")

    def __len__(self) -> int:
        n: int = tf.get(self._m, SIZE)
        return n

    def get(self, i: int) -> T:
        self._check(i)
        v: T = tf.get(self._m, _slot(i))
        return v

    def set(self, i: int, v: T) -> "PArray[T]":
        self._check(i)
        return self._wrap(tf.set_(self._m, _slot(i), v))

    def append(self, v: T) -> "PArray[T]":
        return self._wrap(PArray._append(self._m, v))

    def pop(self) -> tuple[T, "PArray[T]"]:
        """Remove the last element -> (value, new array). Empty: IndexError."""
        n = len(self)
        if n == 0:
            # Without this guard, update("size") goes negative and unset of a
            # missing key is a silent no-op (pydash semantics).
            raise IndexError("pop from empty PArray")
        v: T = tf.get(self._m, _slot(n - 1))
        m = tf.update(tf.unset(self._m, _slot(n - 1)), SIZE, lambda k: k - 1)
        return v, self._wrap(m)

    def last(self) -> T:
        """The last element. Empty: IndexError (like ``lst[-1]``)."""
        n = len(self)
        if n == 0:
            raise IndexError("last of empty PArray")
        v: T = tf.get(self._m, _slot(n - 1))
        return v

    def __iter__(self) -> Iterator[T]:
        for i in range(len(self)):
            v: T = tf.get(self._m, _slot(i))
            yield v

    def __eq__(self, other: object) -> bool:
        return isinstance(other, PArray) and self._m == other._m

    def __hash__(self) -> int:
        return hash(self._m)

    def __repr__(self) -> str:
        return f"PArray({list(self)!r})"


@dataclass(frozen=True, slots=True)
class Entry:
    """One stack depth: the pushed value and the min of the stack through it."""

    val: int
    min_so_far: int


class MinStack:
    def __init__(self) -> None:
        self._stack: PArray[Entry] = PArray()  # bottom at index 0

    def push(self, val: int) -> None:
        low = min(self._stack.last().min_so_far, val) if self._stack else val
        self._stack = self._stack.append(Entry(val, low))

    def pop(self) -> None:
        _, self._stack = self._stack.pop()

    def top(self) -> int:
        return self._stack.last().val

    def getMin(self) -> int:  # noqa: N802 - LeetCode's official name
        return self._stack.last().min_so_far


def run(ops: list[str], args: list[list[object]]) -> list[int | None]:
    """LeetCode-style driver: ops[0] is the constructor.

    The untyped args are parsed here, at the boundary, so the stack only ever
    stores well-typed values.
    """
    assert ops[0] == "MinStack" and args[0] == []
    stack = MinStack()
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        result: int | None = None
        match op, a:
            case "push", [int() as val]:
                stack.push(val)
            case "pop", []:
                stack.pop()
            case "top", []:
                result = stack.top()
            case "getMin", []:
                result = stack.getMin()
            case _:
                raise ValueError(f"bad op or args: {op}{tuple(a)}")
        out.append(result)
    return out


# -- MinStack ---------------------------------------------------------------


def test_official_example() -> None:
    assert run(
        ["MinStack", "push", "push", "push", "getMin", "pop", "top", "getMin"],
        [[], [-2], [0], [-3], [], [], [], []],
    ) == [None, None, None, None, -3, None, 0, -2]


def test_single_element_then_reuse_after_empty() -> None:
    s = MinStack()
    s.push(5)
    assert s.top() == 5 and s.getMin() == 5
    assert s._stack == PArray([Entry(5, 5)])
    s.pop()
    assert s._stack == PArray()
    s.push(7)
    assert s.top() == 7 and s.getMin() == 7


def test_duplicate_minimums_survive_one_pop() -> None:
    s = MinStack()
    for v in (2, 0, 3, 0):
        s.push(v)
    assert s.getMin() == 0
    s.pop()
    assert s.getMin() == 0 and s.top() == 3
    s.pop()
    s.pop()
    assert s.getMin() == 2 and s.top() == 2


def test_int32_extremes() -> None:
    lo, hi = -(2**31), 2**31 - 1
    s = MinStack()
    s.push(hi)
    assert s.getMin() == hi
    s.push(lo)
    assert s.getMin() == lo and s.top() == lo
    s.push(hi)
    assert s.getMin() == lo and s.top() == hi
    s.pop()
    s.pop()
    assert s.getMin() == hi and s.top() == hi


def test_earlier_state_is_a_free_snapshot() -> None:
    s = MinStack()
    s.push(1)
    snap = s._stack
    s.push(-1)
    assert s._stack.last() == Entry(-1, -1)
    s.pop()
    s.pop()
    assert snap == PArray([Entry(1, 1)])
    assert snap._m == Map(size=1, items=Map({0: Entry(1, 1)}))


def test_replacing_an_entry_updates_top_and_min_together() -> None:
    # One write to one slot changes both views: there is no second array to sync.
    s = MinStack()
    for v in (4, 2, 6):
        s.push(v)
    before = s._stack
    s._stack = s._stack.set(len(s._stack) - 1, Entry(-9, -9))
    assert s.top() == -9 and s.getMin() == -9
    s.pop()
    assert s.top() == 2 and s.getMin() == 2
    assert before.last() == Entry(6, 2)


def test_pop_on_empty_is_loud() -> None:
    # LeetCode never does it; PArray raises instead of corrupting the counter.
    with pytest.raises(IndexError):
        MinStack().pop()


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.lists(st.one_of(st.none(), st.integers(-50, 50)), max_size=80))
def test_min_stack_matches_a_list_reference(ops: list[int | None]) -> None:
    # None = pop (when non-empty), an int = push.
    s = MinStack()
    ref: list[int] = []
    for op in ops:
        if op is None:
            if ref:
                s.pop()
                ref.pop()
        else:
            s.push(op)
            ref.append(op)
        if ref:
            assert s.top() == ref[-1] and s.getMin() == min(ref)
    assert [e.val for e in s._stack] == ref
    assert [e.min_so_far for e in s._stack] == [min(ref[: i + 1]) for i in range(len(ref))]


# -- PArray -----------------------------------------------------------------


def test_empty_parray_raises_on_every_read_and_pop() -> None:
    e: PArray[int] = PArray()
    assert len(e) == 0 and list(e) == [] and not e
    for op in (lambda: e.get(0), lambda: e.set(0, 1), e.pop, e.last):
        with pytest.raises(IndexError):
            op()
    assert e == PArray()  # the failed ops left it untouched


def test_parray_basics() -> None:
    a = PArray[int]().append(10).append(20).append(30)
    assert len(a) == 3 and list(a) == [10, 20, 30]
    assert a.get(0) == 10 and a.get(2) == 30
    assert PArray([7]).last() == 7 and a.last() == 30
    assert a._m == Map(size=3, items=Map({0: 10, 1: 20, 2: 30}))
    assert PArray([10, 20, 30]) == a and hash(a) == hash(PArray([10, 20, 30]))


@pytest.mark.parametrize("bad", [-1, 3, 100])
def test_parray_index_out_of_range(bad: int) -> None:
    a = PArray([10, 20, 30])
    with pytest.raises(IndexError):
        a.get(bad)
    with pytest.raises(IndexError):
        a.set(bad, 0)  # never creates a slot past the end


def test_parray_writes_leave_old_versions_alone() -> None:
    a = PArray([10, 20, 30])
    assert a.set(2, 31).last() == 31 and a.last() == 30
    b = a.set(1, 99)
    assert list(b) == [10, 99, 30] and list(a) == [10, 20, 30] and a != b
    v, c = b.pop()
    assert v == 30 and list(c) == [10, 99] and len(b) == 3


def test_pop_back_to_empty_equals_a_fresh_array() -> None:
    # No residue in the Map: the counter and the items both go back to empty.
    x = PArray([1, 2])
    _, x = x.pop()
    _, x = x.pop()
    assert x == PArray()
    with pytest.raises(IndexError):
        x.pop()


_parray_ops = st.lists(
    st.tuples(
        st.sampled_from(["append", "pop", "set", "get"]),
        st.integers(-2, 25),  # index for set/get, deliberately sometimes out of range
        st.integers(-1000, 1000),  # value for append/set
    ),
    max_size=60,
)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(_parray_ops)
def test_parray_matches_a_list_reference(ops: list[tuple[str, int, int]]) -> None:
    arr: PArray[int] = PArray()
    ref: list[int] = []
    history: list[tuple[PArray[int], list[int]]] = []
    for op, i, val in ops:
        in_range = 0 <= i < len(ref)
        if op == "append":
            arr, ref = arr.append(val), [*ref, val]
        elif op == "pop" and ref:
            got, arr = arr.pop()
            assert got == ref[-1]
            ref = ref[:-1]
        elif op == "set" and in_range:
            arr = arr.set(i, val)
            ref = [*ref[:i], val, *ref[i + 1 :]]
        elif op == "get" and in_range:
            assert arr.get(i) == ref[i]
        else:  # pop on empty, or set/get out of range
            with pytest.raises(IndexError):
                if op == "pop":
                    arr.pop()
                elif op == "set":
                    arr.set(i, val)
                else:
                    arr.get(i)
        assert len(arr) == len(ref)
        if ref:
            assert arr.last() == ref[-1]
        history.append((arr, ref))
    assert list(arr) == ref
    # Persistence: every older version still reads as its snapshot.
    for old, snap in history:
        assert list(old) == snap and old == PArray(snap)
