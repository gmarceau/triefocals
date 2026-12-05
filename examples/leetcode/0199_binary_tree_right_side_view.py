"""LeetCode 199. Binary Tree Right Side View, solved with triefocals.

Trees are nested immutable nodes: Map(val=int, left=node | None, right=node | None).

## Friction notes

- No traversal (each/filter) yet, so the DFS is hand-rolled recursion that
  threads the state Map in and out of every call. It reads fine: each step is
  one `tf.get`/`tf.set_`, and threading an immutable state is natural here.
- Recording "first value at depth d" is two writes (view + level counter).
  `set_with`/`update_with` would not help; a `setdefault`-style op ("set only if
  missing") would make it a single call. Spelled as `tf.has` + `tf.set_`.
- Raw-path int tokens address int Map keys (`['views', d]`), so no Lens `.key`
  needed - pleasant. Mixing str and int tokens in one list path reads well.
- Reading through a None child with a default works (`tf.get(node, ['left',
  'val'], None)` -> None), but the solver never needs it: it checks `node is
  None` itself. `tf.get(node, 'left')` on a node whose child is None returns
  None, which is exactly the LC idiom.
- Building the tree from LC array form was the nicest part: `tf.set_(root,
  ['right', 'left'], node)` replaces a None slot directly; no rebuilding of the
  spine by hand. Paths are lists of 'left'/'right' kept alongside the queue.
- Collecting the result needs a range over the counter and a list
  comprehension of `tf.get`s - no "values of a Map in key order" op; fine.
- Now type-checked: task check runs mypy over examples/ since triefocals-4az.25.
  The node type is just `Map[str, Any] | None` (recursive node type not
  expressible without a TypedDict-like Map schema). The only friction found was
  one narrowing gap: mypy can't narrow the subscript `values[i]` through
  `is not None`, so build() binds it to a local first.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from immutables import Map

import triefocals as tf

Node = Map[str, Any] | None


def node(val: int) -> Map[str, Any]:
    return Map(val=val, left=None, right=None)


def build(values: list[int | None]) -> Node:
    """Build a tree from LeetCode's level-order array form.

    The root Map is rebuilt with `tf.set_` at each child's path. The queue of
    paths (a deque of lists) is auxiliary: level order needs a FIFO, and it
    remembers where each still-open node sits in the persistent tree.
    """
    if not values or values[0] is None:
        return None
    root = node(values[0])
    open_paths: deque[list[str]] = deque([[]])
    i = 1
    while open_paths and i < len(values):
        parent = open_paths.popleft()
        for side in ("left", "right"):
            # Bind a local first: mypy narrows a name through `is not None`,
            # not the subscript values[i] (it can't rule out list mutation).
            v = values[i] if i < len(values) else None
            if v is not None:
                child_path = [*parent, side]
                root = tf.set_(root, child_path, node(v))
                open_paths.append(child_path)
            i += 1
    return root


class Solution:
    def rightSideView(self, root: Node) -> list[int]:
        # State: 'views' maps int depth -> rightmost value at that depth;
        # 'levels' counts the depths recorded so far.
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


if __name__ == "__main__":
    # Official examples.
    assert right_side_view([1, 2, 3, None, 5, None, 4]) == [1, 3, 4]
    assert right_side_view([1, None, 3]) == [1, 3]
    assert right_side_view([]) == []

    # Builder sanity: deep reads through path chains.
    t = build([1, 2, 3, None, 5, None, 4])
    assert tf.get(t, ["right", "right", "val"]) == 4
    assert tf.get(t, ["left", "right", "val"]) == 5
    assert tf.get(t, ["left", "left"]) is None
    assert tf.get(t, tf.at().key("left").key("right").key("val")) == 5

    # Single node.
    assert right_side_view([7]) == [7]
    # Left-only spine: the left nodes are visible from the right.
    assert right_side_view([1, 2, None, 3, None, 4]) == [1, 2, 3, 4]
    # Deeper left subtree shows through below a shallow right side.
    assert right_side_view([1, 2, 3, 4]) == [1, 3, 4]
    assert right_side_view([1, 2, 3, None, 5, None, None, 6]) == [1, 3, 5, 6]
    # Negative and zero values; full tree.
    assert right_side_view([0, -1, -2, -3, -4, -5, -6]) == [0, -2, -6]
    # 100-node complete tree: depth 7, rightmost of each level.
    big = build(list(range(1, 101)))
    assert Solution().rightSideView(big) == [1, 3, 7, 15, 31, 63, 100]
    # Inputs are untouched (persistence).
    before = build([1, 2, 3])
    Solution().rightSideView(before)
    assert before == build([1, 2, 3])

    print("ok")
