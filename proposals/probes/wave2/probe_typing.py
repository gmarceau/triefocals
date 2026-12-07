"""Wave-2 findings re-check (triefocals-4az.42): static half.

Run: uv run mypy --strict proposals/probes/wave2/probe_typing.py
Lines marked `# E:` are expected mypy errors; unmarked lines are expected
to pass. The proposal quotes mypy's output (marked "measured").
"""

from __future__ import annotations

from typing import reveal_type

from immutables import Map

import triefocals as tf
from triefocals import at

type Tweets = tuple[int, ...]
type State = Map[int, Tweets]

s: State = Map({1: (10,)})
grid: tuple[tuple[int, ...], ...] = ((1, 2), (3, 4))

# cluster 1: combine is Callable[[Any, Any], Any] -> a list-returning combine passes.
a1 = tf.merge_with(s, Map({1: (11,)}), combine=lambda x, y: [*x, *y])
# cluster 1: tf.merge sources are `object` -> a dict source passes.
a2 = tf.merge(s, {2: [1, 2]})
# cluster 1: Focus.merge sources are typed A -> a dict source is rejected.
a3 = at(s).merge({2: (1,)})  # E: arg-type
# cluster 1: raw-path set_ value is Any -> passes.
a4 = tf.set_(s, [1], "oops")
# cluster 1: typed Focus write rejects the wrong value.
a5 = (at(s) / 1).set("oops")  # E: arg-type
# cluster 7: at[alias] is untyped.
reveal_type(tf.at[State])
# cluster 5: typed / into a tuple focus.
reveal_type(at(grid) / 1)
reveal_type(at(grid) / 1 / 0)
# cluster 7: Focus get(default) on a missing prefix is typed int | D.
reveal_type((at(Map({0: Map({3: 7})})) / 5 / 3).get(0))
