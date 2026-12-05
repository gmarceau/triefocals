"""LeetCode 199. Binary Tree Right Side View - a tree of immutable Maps.

Given a binary tree, return the values visible from its right side, top to
bottom: the rightmost node at each depth.

What this shows:

- Trees as nested ``immutables.Map`` nodes, ``Map(val=int, left=..., right=...)``
  with ``None`` for a missing child.
- Building a persistent tree by path: ``tf.set_(root, ["left", "right"], node)``
  replaces a ``None`` slot deep in the tree and rebuilds only the spine above it.
- Mixed str/int token-list paths: ``["views", depth]`` reads int key ``depth``
  of the ``"views"`` Map.
- Threading an immutable state Map through a recursive DFS, one ``tf.get`` /
  ``tf.set_`` / ``tf.has`` per step; ``tf.update`` with a lambda as a counter.
- A Lens spelling of the same path: ``tf.at().key("left").key("right")``.

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

# The recursive node type is not expressible without a Map schema.
Node = Map[str, Any] | None


def node(val: int) -> Map[str, Any]:
    return Map(val=val, left=None, right=None)


def build(values: list[int | None]) -> Node:
    """Build a tree from LeetCode's level-order array form.

    The queue holds the PATH of each still-open node: in a persistent tree you
    cannot keep a reference to a node and mutate it, so you remember where it
    is and write there with ``tf.set_``.
    """
    if not values or values[0] is None:
        return None
    root = node(values[0])
    open_paths: deque[list[str]] = deque([[]])
    i = 1
    while open_paths and i < len(values):
        parent = open_paths.popleft()
        for side in ("left", "right"):
            # A local, not values[i]: mypy narrows a name through `is not None`.
            v = values[i] if i < len(values) else None
            if v is not None:
                child_path = [*parent, side]
                root = tf.set_(root, child_path, node(v))
                open_paths.append(child_path)
            i += 1
    return root


class Solution:
    def rightSideView(self, root: Node) -> list[int]:
        # 'views' maps int depth -> rightmost value; 'levels' counts the depths.
        state: Map[str, Any] = Map(views=Map(), levels=0)
        state = self._visit(root, 0, state)
        return [tf.get(state, ["views", d]) for d in range(tf.get(state, "levels"))]

    def _visit(self, n: Node, depth: int, state: Map[str, Any]) -> Map[str, Any]:
        if n is None:
            return state
        # Right child first: the first node reached at a depth is the rightmost.
        if not tf.has(state, ["views", depth]):
            state = tf.set_(state, ["views", depth], tf.get(n, "val"))
            state = tf.update(state, "levels", lambda k: k + 1)
        state = self._visit(tf.get(n, "right"), depth + 1, state)
        return self._visit(tf.get(n, "left"), depth + 1, state)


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
    assert tf.get(t, tf.at().key("left").key("right").key("val")) == 5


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
