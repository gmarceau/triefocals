"""DList - a small persistent doubly linked list whose whole state is one immutables.Map.

Shared by the LeetCode reference solutions (146 LRU Cache, 432 All O'one Data
Structure). Tests: ``test_dlist.py``.

What this shows:

- A persistent linked list kept in ONE flat Map of frozen ``_Node`` records
  keyed by the list's own keys; pointers are keys, so every rewiring is a
  write and old versions never change.
- ``tf.merge`` as a one-walk relinker: placing a key is ONE
  ``tf.merge(nodes, unlink, link)``. Each source is a small Map stating the
  after-state of the nodes it touches: ``Map(next=n)`` overwrites one field of
  a node, a whole ``_Node`` is placed for a key that may be new. When both
  sources touch one node, the deep merge combines their field writes. Insert
  and move are the same expression.
- What merge cannot do: delete. ``remove`` is a merge that relinks the
  neighbours, then ``(at(nodes) / k).unset()``.
- A value-bound focus for a payload edit:
  ``(at(nodes) / k).field(lambda n: n.value).update(f)``.

Friction notes and findings: examples/leetcode/FINDINGS.md (146 and 432 sections).
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from immutables import Map

import triefocals as tf
from triefocals import at

K = TypeVar("K")
V = TypeVar("V")


class _End:
    """A private sentinel key: no user key (int or otherwise) can equal it."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<DList {self.name}>"


_HEAD = _End("head")  # before the first key
_TAIL = _End("tail")  # after the last key


@dataclass(frozen=True)
class _Node:
    prev: Any  # a key, _HEAD, or None (HEAD's outward pointer, never followed)
    next: Any  # a key, _TAIL, or None (TAIL's outward pointer, never followed)
    value: Any = None  # the sentinels carry no value


_EMPTY: Map[Any, _Node] = Map({_HEAD: _Node(prev=None, next=_TAIL), _TAIL: _Node(prev=_HEAD, next=None)})


class DList(Generic[K, V]):
    """A persistent doubly linked list of distinct keys, each with a value.

    Every op returns a new DList; old ones never change. All ops are O(1)
    HAMT accesses except iteration. State layout: one flat Map, with private
    sentinel keys at both ends (conventional, not circular)::

        Map({<head>: _Node(None, k1), k1: _Node(<head>, k2, v1), ...,
             kn: _Node(k_{n-1}, <tail>, vn), <tail>: _Node(kn, None)})

    The layout is determined by the contents, so equality is Map equality.
    """

    __slots__ = ("_m",)

    def __init__(self, items: Iterable[tuple[K, V]] = ()) -> None:
        self._m = _EMPTY
        for k, v in items:
            self._m = self._place(k, v, self._m[_TAIL].prev, _TAIL)._m

    @classmethod
    def _wrap(cls, m: Map[Any, _Node]) -> "DList[K, V]":
        d: DList[K, V] = cls.__new__(cls)
        d._m = m
        return d

    def _place(self, k: K, v: V, a: Any, b: Any) -> "DList[K, V]":
        """Put k (with value v) between adjacent a and b, moving it if present.

        ``a`` and ``b`` are adjacent once k is spliced out. Both sources are
        computed from the OLD nodes (one merge sees one snapshot) and are
        applied left to right; when both touch one node, its fields combine.
        """
        m = self._m
        sources: list[Map[Any, Any]] = []
        if k in m:
            p, n = m[k].prev, m[k].next
            sources.append(Map({p: Map(next=n), n: Map(prev=p)}))  # p != n: never a self-link
        link: dict[Any, Map[str, Any] | _Node] = {a: Map(next=k), k: _Node(prev=a, next=b, value=v), b: Map(prev=k)}
        sources.append(Map(link))
        return self._wrap(tf.merge(m, *sources))

    def _node(self, k: K) -> _Node:
        if k not in self._m:  # a sentinel is never a K
            raise KeyError(k)
        return self._m[k]

    def __len__(self) -> int:
        return len(self._m) - 2  # minus the sentinels

    def __contains__(self, k: object) -> bool:
        return (at(self._m) / k).has()

    def get(self, k: K) -> V:
        """The value at k. Missing: KeyError."""
        v: V = self._node(k).value
        return v

    def first(self) -> K:
        """The first key. Empty: IndexError."""
        if not self:
            raise IndexError("first of empty DList")
        k: K = self._m[_HEAD].next
        return k

    def last(self) -> K:
        """The last key. Empty: IndexError."""
        if not self:
            raise IndexError("last of empty DList")
        k: K = self._m[_TAIL].prev
        return k

    def push_front(self, k: K, v: V) -> "DList[K, V]":
        """k (with value v) first; a key already present moves."""
        first = self._m[_HEAD].next
        if first == k:  # k is first: once spliced out, its successor is
            first = self._m[k].next
        return self._place(k, v, _HEAD, first)

    def insert_after(self, anchor: K, k: K, v: V) -> "DList[K, V]":
        """k (with value v) right after ``anchor``; a key already present moves."""
        if anchor == k:
            raise ValueError(f"cannot insert {k!r} after itself")
        b = self._node(anchor).next
        if b == k:
            b = self._m[k].next
        return self._place(k, v, anchor, b)

    def insert_before(self, anchor: K, k: K, v: V) -> "DList[K, V]":
        """k (with value v) right before ``anchor``; a key already present moves."""
        if anchor == k:
            raise ValueError(f"cannot insert {k!r} before itself")
        a = self._node(anchor).prev
        if a == k:
            a = self._m[k].prev
        return self._place(k, v, a, anchor)

    def update(self, k: K, f: Callable[[V], V]) -> "DList[K, V]":
        """The value at k replaced by ``f(value)``; k keeps its place. Missing: KeyError."""
        self._node(k)
        return self._wrap((at(self._m) / k).field(lambda n: n.value).update(f))

    def remove(self, k: K) -> "DList[K, V]":
        """The list without k. Missing: KeyError."""
        p, n = self._node(k).prev, self._node(k).next
        relinked = tf.merge(self._m, Map({p: Map(next=n), n: Map(prev=p)}))
        return self._wrap((at(relinked) / k).unset())  # merge cannot delete

    def __iter__(self) -> Iterator[K]:
        k = self._m[_HEAD].next
        while k is not _TAIL:
            yield k
            k = self._m[k].next

    def __reversed__(self) -> Iterator[K]:
        k = self._m[_TAIL].prev
        while k is not _HEAD:
            yield k
            k = self._m[k].prev

    def items(self) -> Iterator[tuple[K, V]]:
        """(key, value) pairs, front to back."""
        for k in self:
            yield k, self._m[k].value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, DList) and self._m == other._m

    def __repr__(self) -> str:
        return f"DList({list(self.items())!r})"
