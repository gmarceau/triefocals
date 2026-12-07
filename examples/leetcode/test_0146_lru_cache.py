"""LeetCode 146. LRU Cache - a persistent doubly linked list, most recent first.

Design a cache of fixed capacity with O(1) ``get`` and ``put``; a ``put`` past
capacity evicts the least recently used key.

The whole cache is ONE ``DList[int, int]`` (``dlist.py``): cache key -> value,
ordered most to least recently used.

What this shows:

- An LRU cache is three list ops: ``push_front`` (insert, or move with a new
  value), ``last`` and ``remove``. The pointer plumbing and the merge
  relinking live in ``DList``.
- Persistence for free: an old ``cache`` value is a snapshot that can be
  restored.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import random

from dlist import DList
from hypothesis import given, settings
from hypothesis import strategies as st


class LRUCache:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity  # a fixed bound, not state
        self.cache: DList[int, int] = DList()

    def get(self, key: int) -> int:
        if key not in self.cache:
            return -1
        value = self.cache.get(key)
        self.cache = self.cache.push_front(key, value)
        return value

    def put(self, key: int, value: int) -> None:
        if key not in self.cache and len(self.cache) == self.capacity:
            self.cache = self.cache.remove(self.cache.last())
        self.cache = self.cache.push_front(key, value)


# -- test helpers ----------------------------------------------------------------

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


def order(c: LRUCache) -> list[int]:
    """Keys most- to least-recent, checking the capacity bound."""
    keys = list(c.cache)
    assert len(keys) <= c.capacity
    return keys


def run(ops: list[str], args: list[list[int]]) -> list[int | None]:
    """Replay a LeetCode-style op list; the first op is the constructor.

    Each op's arg list is destructured by a ``match`` into a direct method call.
    """
    assert ops[0] == "LRUCache"
    match args[0]:
        case [capacity]:
            c = LRUCache(capacity)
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


def test_official_example() -> None:
    assert run(
        ["LRUCache", "put", "put", "get", "put", "get", "put", "get", "get", "get"],
        [[2], [1, 1], [2, 2], [1], [3, 3], [2], [4, 4], [1], [3], [4]],
    ) == [None, None, None, 1, None, -1, None, -1, 3, 4]


def test_capacity_one_evicts_the_front_key() -> None:
    # The evicted key is also the first key.
    c = LRUCache(1)
    c.put(5, 50)
    c.put(6, 60)
    assert c.get(5) == -1 and c.get(6) == 60
    c.put(6, 61)  # update in place at capacity: no eviction
    assert c.get(6) == 61 and order(c) == [6]


def test_put_on_an_existing_key_refreshes_recency() -> None:
    c = LRUCache(2)
    c.put(1, 1)
    c.put(2, 2)
    c.put(1, 10)
    c.put(3, 3)  # evicts 2, not 1
    assert c.get(2) == -1 and c.get(1) == 10 and c.get(3) == 3


def test_get_moves_to_front_and_a_miss_changes_nothing() -> None:
    c = LRUCache(3)
    for k in (1, 2, 3):
        c.put(k, k * 100)
    before = c.cache
    assert c.get(42) == -1 and c.cache is before  # untouched, same object
    assert c.get(3) == 300 and order(c) == [3, 2, 1]  # already first
    assert c.get(2) == 200 and order(c) == [2, 3, 1]
    assert c.get(1) == 100 and order(c) == [1, 2, 3]
    c.put(4, 400)  # evicts 3, the least recent
    assert order(c) == [4, 1, 2] and c.get(3) == -1


def test_boundary_keys_and_values() -> None:
    c = LRUCache(2)
    c.put(0, 0)
    assert c.get(0) == 0
    c.put(10**4, 10**5)
    assert c.get(10**4) == 10**5 and c.get(0) == 0


def test_an_old_snapshot_is_untouched_and_restorable() -> None:
    c = LRUCache(2)
    c.put(1, 1)
    snap = c.cache
    c.put(2, 2)
    c.put(3, 3)
    assert snap == DList([(1, 1)])
    c.cache = snap  # restore, then continue from it
    assert c.get(1) == 1 and c.get(2) == -1


_ops = st.lists(st.tuples(st.booleans(), st.integers(0, 9), st.integers(0, 10**5)), max_size=60)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.integers(1, 6), _ops)
def test_matches_a_list_reference(capacity: int, ops: list[tuple[bool, int, int]]) -> None:
    c, ref = LRUCache(capacity), RefLRU(capacity)
    for is_get, k, v in ops:
        if is_get:
            assert c.get(k) == ref.get(k)
        else:
            c.put(k, v)
            ref.put(k, v)
        assert order(c) == ref.order


def test_scale_capacity_3000() -> None:
    # O(1) Map accesses per op, whatever the size.
    rng = random.Random(146)
    c = LRUCache(3000)
    for i in range(5000):
        c.put(rng.randrange(5000), i)
        c.get(rng.randrange(5000))
    assert len(c.cache) == 3000
