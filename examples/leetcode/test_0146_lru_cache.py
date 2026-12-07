"""LeetCode 146. LRU Cache - a doubly linked list inside one Map, relinked by merge.

Design a cache of fixed capacity with O(1) ``get`` and ``put``; a ``put`` past
capacity evicts the least recently used key.

The whole cache is ONE ``immutables.Map`` of linked-list nodes keyed by cache
key; pointers are cache KEYS, so every rewiring is a path write::

    Map({
        HEAD: Map(prev=NIL, next=k1),               # sentinel, most recent side
        k1:   Map(value=v1, prev=HEAD, next=k2),
        ...
        TAIL: Map(prev=kn, next=NIL),               # sentinel, least recent side
    })

What this shows:

- ``tf.merge`` as a one-walk relinker: moving key ``k`` to the front is ONE
  ``tf.merge(nodes, unlink_source, to_front_source)``. Each source is a small
  nested ``Map`` stating the after-state of the touched nodes; sources apply
  left to right, and when two of them touch the same node the deep merge
  combines the field writes. Insert and move are the same expression (a
  missing key places the source node).
- Plain ``merge`` (not ``merge_with``): a source scalar REPLACES, which is
  exactly pointer assignment.
- A typed root and ``/`` for every pointer access: ``NODES / k / "next"`` is a
  ``Lens[Nodes, int]`` (``NODES = tf.at[Nodes]``), so reads come back typed
  with no annotations and ``set_`` checks that a pointer is an int. Each ``/``
  is one exact Map key, never parsed. The sentinels are negative ints so the
  Map stays int-keyed.
- What merge cannot do: delete. Eviction is ``tf.unset(tf.merge(...), NODES / lru)``.
- For contrast, ``LRUCacheSetChain`` rewires the same list with chained
  ``tf.set_`` calls; there, ORDER matters (each read must see earlier writes).
  The two build equal Maps op by op.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

HEAD = -1  # sentinel before the most recently used key
TAIL = -2  # sentinel after the least recently used key
NIL = -3  # the sentinels' outward pointers; never followed

Nodes = Map[int, Map[str, int]]

EMPTY: Nodes = Map({HEAD: Map(prev=NIL, next=TAIL), TAIL: Map(prev=HEAD, next=NIL)})

NODES = tf.at[Nodes]  # typed root: NODES / k is Lens[Nodes, Map[str, int]]


def _prev(nodes: Nodes, k: int) -> int:
    return tf.get(nodes, NODES / k / "prev")


def _next(nodes: Nodes, k: int) -> int:
    return tf.get(nodes, NODES / k / "next")


def _value(nodes: Nodes, k: int) -> int:
    return tf.get(nodes, NODES / k / "value")


def _unlink(nodes: Nodes, k: int) -> Nodes:
    """Merge source splicing k out: its neighbours point at each other."""
    p, n = _prev(nodes, k), _next(nodes, k)
    return Map({p: Map(next=n), n: Map(prev=p)})


def _first_after_unlink(nodes: Nodes, k: int) -> int:
    """The front key once k is spliced out.

    Both merge sources are computed from the OLD nodes (a batched write sees
    one snapshot), so when k is itself first the new first is k's successor.
    """
    return _next(nodes, k) if _prev(nodes, k) == HEAD else _next(nodes, HEAD)


def _to_front(k: int, value: int, first: int) -> Nodes:
    """Merge source placing k (with value) between HEAD and ``first``."""
    return Map({HEAD: Map(next=k), k: Map(value=value, prev=HEAD, next=first), first: Map(prev=k)})


class LRUCache:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity  # a fixed bound, not state
        self.nodes: Nodes = EMPTY

    def __len__(self) -> int:
        return len(self.nodes) - 2  # minus the sentinels

    def get(self, key: int) -> int:
        if not tf.has(self.nodes, NODES / key):
            return -1
        v = _value(self.nodes, key)
        self._touch(key, v)
        return v

    def put(self, key: int, value: int) -> None:
        if tf.has(self.nodes, NODES / key):
            self._touch(key, value)
        elif len(self) < self.capacity:
            first = _next(self.nodes, HEAD)
            self.nodes = tf.merge(self.nodes, _to_front(key, value, first))
        else:
            lru = _prev(self.nodes, TAIL)
            first = _first_after_unlink(self.nodes, lru)
            relinked = tf.merge(self.nodes, _unlink(self.nodes, lru), _to_front(key, value, first))
            self.nodes = tf.unset(relinked, NODES / lru)  # merge cannot delete

    def _touch(self, key: int, value: int) -> None:
        """Move key to the front with value: one merge, two sources."""
        first = _first_after_unlink(self.nodes, key)
        self.nodes = tf.merge(self.nodes, _unlink(self.nodes, key), _to_front(key, value, first))


class LRUCacheSetChain:
    """Secondary: the same list rewired with chained ``set_`` calls.

    Each write re-walks from the root, and the calls must be ordered so that
    every read sees the earlier writes (``_push_front`` reads ``HEAD.next``
    AFTER the unlink). The merge version states the target shape instead.
    """

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.nodes: Nodes = EMPTY

    def get(self, key: int) -> int:
        if not tf.has(self.nodes, NODES / key):
            return -1
        v = _value(self.nodes, key)
        self.nodes = self._push_front(self._unlink(self.nodes, key), key, v)
        return v

    def put(self, key: int, value: int) -> None:
        m = self.nodes
        if tf.has(m, NODES / key):
            m = self._unlink(m, key)
        elif len(m) - 2 == self.capacity:
            lru = _prev(m, TAIL)
            m = tf.unset(self._unlink(m, lru), NODES / lru)
        self.nodes = self._push_front(m, key, value)

    @staticmethod
    def _unlink(m: Nodes, k: int) -> Nodes:
        p, n = _prev(m, k), _next(m, k)
        m = tf.set_(m, NODES / p / "next", n)
        return tf.set_(m, NODES / n / "prev", p)

    @staticmethod
    def _push_front(m: Nodes, k: int, value: int) -> Nodes:
        first = _next(m, HEAD)  # must be read AFTER the unlink
        m = tf.set_(m, NODES / k, Map(value=value, prev=HEAD, next=first))
        m = tf.set_(m, NODES / first / "prev", k)
        return tf.set_(m, NODES / HEAD / "next", k)


# -- test helpers ----------------------------------------------------------------

AnyLRU = LRUCache | LRUCacheSetChain
IMPLS = pytest.mark.parametrize("cls", [LRUCache, LRUCacheSetChain])


class RefLRU:
    """Plain list/dict reference: list order = most recent first."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.order: list[int] = []
        self.vals: dict[int, int] = {}

    def get(self, key: int) -> int:
        if key not in self.vals:
            return -1
        self.order.remove(key)
        self.order.insert(0, key)
        return self.vals[key]

    def put(self, key: int, value: int) -> None:
        if key in self.vals:
            self.order.remove(key)
        elif len(self.order) == self.capacity:
            del self.vals[self.order.pop()]
        self.order.insert(0, key)
        self.vals[key] = value


def order(c: AnyLRU) -> list[int]:
    """Keys most- to least-recent, checking the forward and backward walks agree."""
    m = c.nodes
    assert all(isinstance(node, Map) for node in m.values())  # no dict slipped in
    fwd, k = [], _next(m, HEAD)
    while k != TAIL:
        fwd.append(k)
        assert _next(m, _prev(m, k)) == k
        k = _next(m, k)
    back, k = [], _prev(m, TAIL)
    while k != HEAD:
        back.append(k)
        k = _prev(m, k)
    assert fwd == back[::-1] and len(fwd) == len(m) - 2 <= c.capacity
    return fwd


def run(cls: type[AnyLRU], ops: list[str], args: list[list[int]]) -> list[int | None]:
    """Replay a LeetCode-style op list; the first op is the constructor.

    Each op's arg list is destructured by a ``match`` into a direct method call.
    """
    assert ops[0] == "LRUCache"
    match args[0]:
        case [capacity]:
            c = cls(capacity)
        case _:
            raise ValueError(f"bad constructor args: {tuple(args[0])}")
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        result: int | None = None
        match op, a:
            case "get", [key]:
                result = c.get(key)
            case "put", [key, value]:
                c.put(key, value)
            case _:
                raise ValueError(f"bad op or args: {op}{tuple(a)}")
        out.append(result)
        order(c)
    return out


# -- tests -----------------------------------------------------------------------


@IMPLS
def test_official_example(cls: type[AnyLRU]) -> None:
    assert run(
        cls,
        ["LRUCache", "put", "put", "get", "put", "get", "put", "get", "get", "get"],
        [[2], [1, 1], [2, 2], [1], [3, 3], [2], [4, 4], [1], [3], [4]],
    ) == [None, None, None, 1, None, -1, None, -1, 3, 4]


@IMPLS
def test_capacity_one_evicts_the_front_key(cls: type[AnyLRU]) -> None:
    # The evicted key is also the first key: the _first_after_unlink case.
    c = cls(1)
    c.put(5, 50)
    c.put(6, 60)
    assert c.get(5) == -1 and c.get(6) == 60
    c.put(6, 61)  # update in place at capacity: no eviction
    assert c.get(6) == 61 and order(c) == [6]


@IMPLS
def test_put_on_an_existing_key_refreshes_recency(cls: type[AnyLRU]) -> None:
    c = cls(2)
    c.put(1, 1)
    c.put(2, 2)
    c.put(1, 10)
    c.put(3, 3)  # evicts 2, not 1
    assert c.get(2) == -1 and c.get(1) == 10 and c.get(3) == 3


@IMPLS
def test_get_moves_to_front_and_a_miss_changes_nothing(cls: type[AnyLRU]) -> None:
    c = cls(3)
    for k in (1, 2, 3):
        c.put(k, k * 100)
    before = c.nodes
    assert c.get(42) == -1 and c.nodes is before  # untouched, same object
    assert c.get(3) == 300 and order(c) == [3, 2, 1]  # already first
    # Moving the SECOND key: both merge sources touch the same node (key 3).
    assert c.get(2) == 200 and order(c) == [2, 3, 1]
    assert c.get(1) == 100 and order(c) == [1, 2, 3]
    c.put(4, 400)  # evicts 3, the least recent
    assert order(c) == [4, 1, 2] and c.get(3) == -1


@IMPLS
def test_boundary_keys_and_values(cls: type[AnyLRU]) -> None:
    c = cls(2)
    c.put(0, 0)
    assert c.get(0) == 0
    c.put(10**4, 10**5)
    assert c.get(10**4) == 10**5 and c.get(0) == 0


@IMPLS
def test_an_old_snapshot_is_untouched_and_restorable(cls: type[AnyLRU]) -> None:
    c = cls(2)
    c.put(1, 1)
    snap = c.nodes
    c.put(2, 2)
    c.put(3, 3)
    assert snap == Map(
        {HEAD: Map(prev=NIL, next=1), 1: Map(value=1, prev=HEAD, next=TAIL), TAIL: Map(prev=1, next=NIL)}
    )
    c.nodes = snap  # restore, then continue from it
    assert c.get(1) == 1 and c.get(2) == -1


def test_two_sources_touching_one_node_combine_their_fields() -> None:
    # k=2 is second in [1, 2, 3]: node 1 gets next=3 from the unlink AND
    # prev=2 from the push-front. One merge writes both fields.
    c = LRUCache(3)
    for k in (3, 2, 1):
        c.put(k, k)
    unlink, front = _unlink(c.nodes, 2), _to_front(2, 2, _first_after_unlink(c.nodes, 2))
    assert tf.get(unlink, NODES / 1) == Map(next=3) and tf.get(front, NODES / 1) == Map(prev=2)
    assert tf.get(tf.merge(c.nodes, unlink, front), NODES / 1) == Map(value=1, prev=2, next=3)


_ops = st.lists(st.tuples(st.booleans(), st.integers(0, 9), st.integers(0, 10**5)), max_size=60)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.integers(1, 6), _ops)
def test_matches_a_list_reference(capacity: int, ops: list[tuple[bool, int, int]]) -> None:
    c, s, ref = LRUCache(capacity), LRUCacheSetChain(capacity), RefLRU(capacity)
    for is_get, k, v in ops:
        if is_get:
            assert c.get(k) == s.get(k) == ref.get(k)
        else:
            c.put(k, v)
            s.put(k, v)
            ref.put(k, v)
        assert order(c) == ref.order
        assert c.nodes == s.nodes  # the merge and set_-chain Maps agree op by op


def test_scale_capacity_3000() -> None:
    # O(1) Map accesses per op, whatever the size.
    rng = random.Random(146)
    c = LRUCache(3000)
    for i in range(5000):
        c.put(rng.randrange(5000), i)
        c.get(rng.randrange(5000))
    assert len(c) == 3000
