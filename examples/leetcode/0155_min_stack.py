"""LeetCode 155. Min Stack, solved with triefocals on a persistent array.

The file defines ``PArray``, a persistent (immutable) array whose whole state
is one immutables.Map, read and written only through triefocals ops:

    Map({
        "size":  n,                                          # element count
        "items": Map({0: v0, 1: v1, ..., n-1: v_{n-1}}),     # int keys 0..n-1
    })

Every PArray op returns a new PArray and leaves the old one untouched. The
size counter lives inside PArray and is only touched by append/pop, so callers
never hand-sync it.

``MinStack`` is two PArrays: ``slots`` (the stack, bottom at index 0) and
``mins`` (mins[i] = min(slots[0..i])). getMin is mins[n-1], so popping needs
no rescan. Every operation is a constant number of Map accesses (the
library's unit of access); nothing scans.

## Friction notes

What PArray now HIDES (was friction in the first version of this file):
- Size bookkeeping. The first version kept "size" beside "slots"/"mins" and
  chained three set_/update calls per push (two slots writes + one counter
  write) that could drift. Now append/pop own the counter; MinStack.push is
  two PArray.append calls and cannot desynchronise a count.
- Append-through-a-path. Tuples/lists still have no "push" write in the
  library, so "append" is spelled `set_(["items", n])` + `update("size", +1)`
  - but it is spelled once, inside PArray.append.
- The dotted-path trap. A dotted "items.3" reads int key 3 (str->int
  fallback) but on a fresh slot CREATES str key "3" (verified in v1). All
  paths are now built in one place (`_slot`) in list form, so no caller can
  write the dotted spelling by accident.
- Pop on empty. update on "size" happily goes negative and unset of a missing
  key is a silent no-op (pydash semantics), so v1's pop on an empty stack
  corrupted state silently. PArray.pop raises IndexError (like list.pop), and
  get/set raise IndexError outside 0 <= i < n instead of the library's
  KeyError or a silent create.

What PArray merely MOVES (still true underneath):
- Each append/pop is still two tf writes (item + size) building and
  discarding an intermediate Map: no multi-path write, set_with or
  update_with exists yet.
- Map access is a HAMT lookup, O(log32 n), not O(1). A real persistent
  vector (tail-buffered RRB/Clojure-style, O(1) amortised append) would be a
  library feature. FINDING: PArray looks library-worthy as a future src/
  vertical (persistent sequences with append/pop, or an append/push write op
  on index paths) - not built here, per scope.
- A Map-of-int-keys could derive size from len(items) and drop the counter
  entirely; the counter is kept because len() is not a triefocals op and the
  exercise routes state through tf.
- Typed lenses: `tf.path("size", int)` / `.check(int)` still raise
  NotImplementedError (V5 skeleton), so reads return Any; PArray hides the
  cast behind its Generic[T] signature.
- Raw-path int tokens addressing int Map keys (`["items", 3]`) remain the
  thing that makes this work; an int-key lens would need rebuilding per index
  (no parametric lens), so list paths are still simpler.
"""

import random
from collections.abc import Iterable, Iterator
from typing import Any, Generic, TypeVar, cast

import triefocals as tf
from immutables import Map

T = TypeVar("T")

SIZE = tf.path("size")  # typed path("size", int) is not implemented yet (V5)


def _slot(i: int) -> list[Any]:
    """The one place an item path is spelled - list form, int key i."""
    return ["items", i]


class PArray(Generic[T]):
    """A persistent array: every op returns a new PArray; old ones never change."""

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
        n = tf.get(m, SIZE)
        return tf.update(tf.set_(m, _slot(n), v), SIZE, lambda k: k + 1)

    def _check(self, i: int) -> None:
        if not 0 <= i < len(self):
            raise IndexError(f"PArray index {i} out of range for length {len(self)}")

    # -- the API -----------------------------------------------------------

    def __len__(self) -> int:
        return int(tf.get(self._m, SIZE))

    def get(self, i: int) -> T:
        self._check(i)
        return cast(T, tf.get(self._m, _slot(i)))

    def set(self, i: int, v: T) -> "PArray[T]":
        self._check(i)  # never create a slot past the end
        return self._wrap(tf.set_(self._m, _slot(i), v))

    def append(self, v: T) -> "PArray[T]":
        return self._wrap(PArray._append(self._m, v))

    def pop(self) -> tuple[T, "PArray[T]"]:
        """Remove the last element -> (value, new array). Empty: IndexError."""
        n = len(self)
        if n == 0:
            raise IndexError("pop from empty PArray")
        v = cast(T, tf.get(self._m, _slot(n - 1)))
        m = tf.update(tf.unset(self._m, _slot(n - 1)), SIZE, lambda k: k - 1)
        return v, self._wrap(m)

    def __iter__(self) -> Iterator[T]:
        for i in range(len(self)):
            yield cast(T, tf.get(self._m, _slot(i)))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, PArray) and self._m == other._m

    def __hash__(self) -> int:
        return hash(self._m)

    def __repr__(self) -> str:
        return f"PArray({list(self)!r})"


class MinStack:
    def __init__(self) -> None:
        self._slots: PArray[int] = PArray()
        self._mins: PArray[int] = PArray()  # mins[i] = min(slots[0..i])

    def push(self, val: int) -> None:
        n = len(self._mins)
        prev_min = self._mins.get(n - 1) if n else val
        self._slots = self._slots.append(val)
        self._mins = self._mins.append(min(prev_min, val))

    def pop(self) -> None:
        _, self._slots = self._slots.pop()
        _, self._mins = self._mins.pop()

    def top(self) -> int:
        return self._slots.get(len(self._slots) - 1)

    def getMin(self) -> int:  # noqa: N802 - LeetCode's official name
        return self._mins.get(len(self._mins) - 1)


def run(ops: list[str], args: list[list[int]]) -> list[int | None]:
    """LeetCode-style driver: ops[0] is the constructor."""
    assert ops[0] == "MinStack"
    st = MinStack()
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        out.append(getattr(st, op)(*a))
    return out


def raises(exc: type[BaseException], fn: Any, *a: Any) -> bool:
    try:
        fn(*a)
    except exc:
        return True
    return False


def check_parray() -> None:
    # Empty array boundaries.
    e: PArray[int] = PArray()
    assert len(e) == 0 and list(e) == [] and not e
    assert raises(IndexError, e.get, 0) and raises(IndexError, e.set, 0, 1)
    assert raises(IndexError, e.pop)  # chosen behaviour: raise, like list.pop
    assert e == PArray() and len(e) == 0  # failed ops left it untouched

    # append / get / set / len / iter, and the 0 <= i < n boundaries.
    a = e.append(10).append(20).append(30)
    assert len(a) == 3 and list(a) == [10, 20, 30]
    assert a.get(0) == 10 and a.get(2) == 30
    for bad in (-1, 3, 100):
        assert raises(IndexError, a.get, bad) and raises(IndexError, a.set, bad, 0)
    b = a.set(1, 99)
    assert list(b) == [10, 99, 30] and list(a) == [10, 20, 30]
    v, c = b.pop()
    assert v == 30 and list(c) == [10, 99] and len(b) == 3
    assert PArray([10, 20, 30]) == a and a != b and hash(a) == hash(PArray([10, 20, 30]))

    # Pop back to empty equals a fresh empty array (no residue in the Map).
    x = PArray([1, 2])
    _, x = x.pop()
    _, x = x.pop()
    assert x == PArray() and raises(IndexError, x.pop)

    # Persistence: every old version still equals its snapshot.
    versions: list[tuple[PArray[int], list[int]]] = []
    arr: PArray[int] = PArray()
    for i in range(20):
        if i % 3 == 0 and arr:
            arr = arr.set(len(arr) - 1, -i)  # overwrite the last slot
        else:
            arr = arr.append(i)
        versions.append((arr, list(arr)))
    for _ in range(5):
        _, arr = arr.pop()
    for old, snap in versions:
        assert list(old) == snap and old == PArray(snap)

    # Randomized mixed ops vs a plain list (also checks every older version).
    rng = random.Random(1550)
    arr = PArray()
    ref: list[int] = []
    history: list[tuple[PArray[int], list[int]]] = []
    for _ in range(2000):
        r = rng.random()
        if r < 0.40:
            val = rng.randint(-1000, 1000)
            arr, ref = arr.append(val), [*ref, val]
        elif r < 0.65:
            if ref:
                got, arr = arr.pop()
                assert got == ref[-1]
                ref = ref[:-1]
            else:
                assert raises(IndexError, arr.pop)
        elif r < 0.85:
            i = rng.randint(-2, len(ref) + 1)
            val = rng.randint(-1000, 1000)
            if 0 <= i < len(ref):
                arr = arr.set(i, val)
                ref = [*ref[:i], val, *ref[i + 1 :]]
            else:
                assert raises(IndexError, arr.set, i, val)
        else:
            i = rng.randint(-2, len(ref) + 1)
            if 0 <= i < len(ref):
                assert arr.get(i) == ref[i]
            else:
                assert raises(IndexError, arr.get, i)
        assert len(arr) == len(ref)
        history.append((arr, ref))
    assert list(arr) == ref
    for old, snap in history[::50]:
        assert list(old) == snap


def check_min_stack() -> None:
    # Official example.
    assert run(
        ["MinStack", "push", "push", "push", "getMin", "pop", "top", "getMin"],
        [[], [-2], [0], [-3], [], [], [], []],
    ) == [None, None, None, None, -3, None, 0, -2]

    # Single element: top == min; pop back to empty, then reuse.
    st = MinStack()
    st.push(5)
    assert st.top() == 5 and st.getMin() == 5
    st.pop()
    assert st._slots == PArray() and st._mins == PArray()
    st.push(7)
    assert st.top() == 7 and st.getMin() == 7

    # Duplicate minimums: popping one copy keeps the other as min.
    st = MinStack()
    for v in (2, 0, 3, 0):
        st.push(v)
    assert st.getMin() == 0
    st.pop()
    assert st.getMin() == 0 and st.top() == 3
    st.pop()
    st.pop()
    assert st.getMin() == 2 and st.top() == 2

    # Extremes of the value range, strictly decreasing then increasing.
    lo, hi = -(2**31), 2**31 - 1
    st = MinStack()
    st.push(hi)
    assert st.getMin() == hi
    st.push(lo)
    assert st.getMin() == lo and st.top() == lo
    st.push(hi)
    assert st.getMin() == lo and st.top() == hi
    st.pop()
    st.pop()
    assert st.getMin() == hi and st.top() == hi

    # Immutability: an earlier state snapshot is untouched by later ops.
    st = MinStack()
    st.push(1)
    snap = (st._slots, st._mins)
    st.push(-1)
    st.pop()
    st.pop()
    assert snap == (PArray([1]), PArray([1]))
    assert snap[0]._m == Map(size=1, items=Map({0: 1}))

    # Pop on empty: LC never does it; PArray makes it loud instead of corrupting.
    assert raises(IndexError, MinStack().pop)

    # Against a reference implementation on a random op sequence.
    rng = random.Random(155)
    st = MinStack()
    ref: list[int] = []
    for _ in range(3000):
        if ref and rng.random() < 0.45:
            st.pop()
            ref.pop()
        else:
            v = rng.randint(-50, 50)
            st.push(v)
            ref.append(v)
        if ref:
            assert st.top() == ref[-1] and st.getMin() == min(ref)
    assert len(st._slots) == len(ref) and list(st._slots) == ref


def main() -> None:
    check_parray()
    check_min_stack()
    print("0155 Min Stack: all asserts passed")


if __name__ == "__main__":
    main()
