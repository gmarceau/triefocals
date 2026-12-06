"""PArray - a small persistent array whose whole state is one immutables.Map.

Shared by the LeetCode reference solutions (155 Min Stack, 199 Binary Tree
Right Side View). Tests: ``test_parray.py``.

What this shows:

- A persistent data structure built only from ``tf.get`` / ``tf.set_`` /
  ``tf.update`` / ``tf.unset`` on one Map. Every op returns a new value; old
  versions never change, so snapshot-and-compare tests come for free.
- Raw-path int tokens addressing int Map keys: ``["items", 3]`` is key ``3``
  of the ``"items"`` Map - no lens needed.
- ``tf.path("size")`` as a named, reusable path; ``tf.update`` with a lambda
  as a counter bump.

Friction notes and findings: examples/leetcode/FINDINGS.md (155 section).
"""

from collections.abc import Iterable, Iterator
from typing import Any, Generic, TypeVar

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
