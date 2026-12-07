"""PArray - a small persistent array whose whole state is one immutables.Map.

Shared by the LeetCode reference solutions (155 Min Stack, 199 Binary Tree
Right Side View, 1797 Authentication Manager's expiry queue). Tests: ``test_parray.py``.

What this shows:

- A persistent data structure built only from ``tf.get`` / ``tf.set_`` /
  ``tf.update`` / ``tf.pop`` / ``tf.merge_with`` on one Map. Every op returns a new value; old
  versions never change, so snapshot-and-compare tests come for free.
- Raw-path int tokens addressing int Map keys: ``[3]`` is key ``3`` - no lens
  needed - next to ``tf.at / sentinel`` (one exact key) for the private
  counter keys.
- ``tf.update`` with a lambda as a counter bump.
- O(1) removal at BOTH ends (one HAMT delete + a counter bump): items live at
  keys ``start .. start+size-1``, so ``popleft`` just moves ``start``.

Friction notes and findings: examples/leetcode/FINDINGS.md (155 section).
"""

import operator
from collections.abc import Iterable, Iterator
from typing import Any, Generic, TypeVar

from immutables import Map

import triefocals as tf

T = TypeVar("T")


class _Counter:
    """A private Map key: no user key (int or otherwise) can equal it."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<PArray {self.name}>"


_START_KEY = _Counter("start")
_SIZE_KEY = _Counter("size")
START: tf.Lens[Any, int] = tf.at / _START_KEY
SIZE: tf.Lens[Any, int] = tf.at / _SIZE_KEY


def _slot(k: int) -> list[Any]:
    # The one place an item path is spelled. List form on purpose: a dotted
    # "3" would WRITE str key "3" on a fresh slot.
    return [k]


class PArray(Generic[T]):
    """A persistent array: every op returns a new PArray; old ones never change.

    State layout: one flat Map. Index ``i`` lives at int key ``start + i``;
    ``start`` and ``size`` live under private sentinel keys (owned by
    append/pop/popleft), so they never clash with the items::

        Map({<start>: s, <size>: n, s: v0, s+1: v1, ..., s+n-1: v_{n-1}})

    Equality compares contents, since the same elements can sit at different
    offsets.
    """

    __slots__ = ("_m",)

    def __init__(self, items: Iterable[T] = ()) -> None:
        m: Map[Any, Any] = Map({_START_KEY: 0, _SIZE_KEY: 0})
        for v in items:
            m = PArray._append(m, v)
        self._m = m

    @classmethod
    def _wrap(cls, m: Map[Any, Any]) -> "PArray[T]":
        arr: PArray[T] = cls.__new__(cls)
        arr._m = m
        return arr

    def to_map(self) -> Map[Any, Any]:
        """The state Map, for algorithms this interface can't express.

        Item ``i`` is at int key ``self.start + i``; absolute keys never move,
        so they can be stored and edited later. Edit only the int keys and
        hand the result back to :meth:`from_map`; the two counter keys are
        private.
        """
        return self._m

    @classmethod
    def from_map(cls, m: Map[Any, Any], *, start: int | None = None, size: int | None = None) -> "PArray[T]":
        """Wrap a Map whose items sit at int keys ``start .. start+size-1``.

        ``start`` / ``size`` default to the counters stored in ``m`` (a Map
        from :meth:`to_map`), else to ``0`` / the number of items (a plain
        dense ``Map({0: a, 1: b, ...})``). Not validated: a key missing inside
        the range (a hole) is the caller's to skip; reading it through this
        interface raises KeyError.
        """
        if start is None:
            start = tf.get(m, START, default=0)
        if size is None:
            size = tf.get(m, SIZE, default=len(m) - (_START_KEY in m) - (_SIZE_KEY in m))
        return cls._wrap(tf.merge(m, Map({_START_KEY: start, _SIZE_KEY: size})))

    @property
    def start(self) -> int:
        """The absolute key of index 0 in :meth:`to_map`."""
        return tf.get(self._m, START)

    @staticmethod
    def _append(m: Map[Any, Any], v: Any) -> Map[Any, Any]:
        # No "push" write on index paths: append is set_ at the end + a size bump.
        end = tf.get(m, START) + tf.get(m, SIZE)
        return tf.update(tf.set_(m, _slot(end), v), SIZE, lambda k: k + 1)

    def _key(self, i: int) -> int:
        # Bounds are ours: tf.get would raise KeyError, tf.set_ would create.
        if not 0 <= i < len(self):
            raise IndexError(f"PArray index {i} out of range for length {len(self)}")
        return self.start + i

    def __len__(self) -> int:
        return tf.get(self._m, SIZE)

    def get(self, i: int) -> T:
        v: T = tf.get(self._m, _slot(self._key(i)))
        return v

    def set(self, i: int, v: T) -> "PArray[T]":
        return self._wrap(tf.set_(self._m, _slot(self._key(i)), v))

    def append(self, v: T) -> "PArray[T]":
        return self._wrap(PArray._append(self._m, v))

    def pop(self) -> tuple[T, "PArray[T]"]:
        """Remove the last element -> (value, new array). Empty: IndexError."""
        if not self:
            # Our own message; _key would raise IndexError too (index -1).
            raise IndexError("pop from empty PArray")
        v, m = tf.pop(self._m, _slot(self._key(len(self) - 1)))  # one walk: value + delete
        m = tf.update(m, SIZE, lambda n: n - 1)  # the counter is still its own write
        return v, self._wrap(m)

    def popleft(self) -> tuple[T, "PArray[T]"]:
        """Remove the first element -> (value, new array). Empty: IndexError."""
        if not self:
            raise IndexError("popleft from empty PArray")
        v, m = tf.pop(self._m, _slot(self._key(0)))
        # Both counters in one walk: merge_with adds the deltas where they collide.
        m = tf.merge_with(m, Map({_START_KEY: 1, _SIZE_KEY: -1}), combine=operator.add)
        return v, self._wrap(m)

    def last(self) -> T:
        """The last element. Empty: IndexError (like ``lst[-1]``)."""
        if not self:
            raise IndexError("last of empty PArray")
        return self.get(len(self) - 1)

    def __iter__(self) -> Iterator[T]:
        start = self.start
        for k in range(start, start + len(self)):
            v: T = tf.get(self._m, _slot(k))
            yield v

    def __reversed__(self) -> Iterator[T]:
        start = self.start
        for k in reversed(range(start, start + len(self))):
            v: T = tf.get(self._m, _slot(k))
            yield v

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PArray):
            return False
        return self._m == other._m or (len(self) == len(other) and list(self) == list(other))

    def __hash__(self) -> int:
        return hash(tuple(self))

    def __repr__(self) -> str:
        return f"PArray({list(self)!r})"
