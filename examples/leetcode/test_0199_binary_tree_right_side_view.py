"""LeetCode 199. Binary Tree Right Side View - a tree of immutable Maps.

Given a binary tree, return the values visible from its right side, top to
bottom: the rightmost node at each depth.

What this shows:

- Trees as nested ``immutables.Map`` nodes, ``Map(val=int, left=..., right=...)``
  with ``None`` for a missing child.
- Building the tree bottom-up by plain recursion: each node is a fresh
  ``Map`` made from its already-built children, so no write is needed.
- Threading persistent state through a recursive DFS: the right-side views
  are a ``PArray`` (``parray.py``) indexed by depth, so "first visit at this
  depth" is just ``depth == len(views)`` - no separate depth counter.
- Lens spellings of the same path: ``tf.at / "left" / "right"`` (each ``/``
  one exact key, never parsed) and ``tf.at // "left.right"`` (the raw pydash
  path as a lens).

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

from itertools import accumulate
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from parray import PArray

import triefocals as tf

# The recursive node type is not expressible without a Map schema.
Node = Map[str, Any] | None


def build(values: list[int | None]) -> Node:
    """Build a tree from LeetCode's level-order array form.

    In that form every non-None value owns the next two slots (its left and
    right child), in level order, starting at index 1; a None owns none. So
    the node at ``values[i]``, the k-th non-None value, has its children at
    ``2k + 1`` and ``2k + 2`` - and the tree is a plain recursion over i.
    """
    # rank[i] = how many non-None values come before index i.
    rank = list(accumulate((int(v is not None) for v in values), initial=0))

    def subtree(i: int) -> Node:
        v = values[i] if i < len(values) else None
        if v is None:
            return None
        k = rank[i]
        return Map(val=v, left=subtree(2 * k + 1), right=subtree(2 * k + 2))

    return subtree(0)


class Solution:
    def rightSideView(self, root: Node) -> list[int]:
        # views[depth] = the rightmost value at that depth.
        return list(self._visit(root, 0, PArray()))

    def _visit(self, n: Node, depth: int, views: PArray[int]) -> PArray[int]:
        if n is None:
            return views
        # Right child first: the first node reached at a depth is the rightmost,
        # and depths are reached in order, so a new depth is always the next slot.
        if depth == len(views):
            views = views.append(tf.get(n, "val"))
        views = self._visit(tf.get(n, "right"), depth + 1, views)
        return self._visit(tf.get(n, "left"), depth + 1, views)


def right_side_view(values: list[int | None]) -> list[int]:
    return Solution().rightSideView(build(values))


def reference_right_side_view(values: list[int | None]) -> list[int]:
    """Plain-Python reference: level-order walk of the array, no tree built."""
    if not values or values[0] is None:
        return []
    out: list[int] = []
    level: list[int] = [values[0]]
    i = 1
    while level:
        out.append(level[-1])
        below: list[int] = []
        for _ in level:
            for _side in range(2):
                v = values[i] if i < len(values) else None
                if v is not None:
                    below.append(v)
                i += 1
        level = below
    return out


def test_official_examples() -> None:
    assert right_side_view([1, 2, 3, None, 5, None, 4]) == [1, 3, 4]
    assert right_side_view([1, None, 3]) == [1, 3]
    assert right_side_view([]) == []


def test_built_tree_reads_through_paths_and_lenses() -> None:
    t = build([1, 2, 3, None, 5, None, 4])
    assert tf.get(t, ["right", "right", "val"]) == 4
    assert tf.get(t, ["left", "right", "val"]) == 5
    assert tf.get(t, ["left", "left"]) is None  # a None child is just a value
    assert tf.get(t, tf.at / "left" / "right" / "val") == 5
    assert tf.get(t, tf.at // "left.right.val") == 5


def test_single_node() -> None:
    assert right_side_view([7]) == [7]


def test_left_only_spine_is_visible_from_the_right() -> None:
    assert right_side_view([1, 2, None, 3, None, 4]) == [1, 2, 3, 4]


def test_deeper_left_subtree_shows_below_a_shallow_right_side() -> None:
    assert right_side_view([1, 2, 3, 4]) == [1, 3, 4]
    assert right_side_view([1, 2, 3, None, 5, None, None, 6]) == [1, 3, 5, 6]


def test_negative_and_zero_values_full_tree() -> None:
    assert right_side_view([0, -1, -2, -3, -4, -5, -6]) == [0, -2, -6]


def test_hundred_node_complete_tree() -> None:
    assert right_side_view(list(range(1, 101))) == [1, 3, 7, 15, 31, 63, 100]


def test_solving_leaves_the_input_tree_untouched() -> None:
    before = build([1, 2, 3])
    Solution().rightSideView(before)
    assert before == build([1, 2, 3])


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.lists(st.one_of(st.none(), st.integers(-100, 100)), max_size=60))
def test_matches_a_plain_python_reference(values: list[int | None]) -> None:
    assert right_side_view(values) == reference_right_side_view(values)
