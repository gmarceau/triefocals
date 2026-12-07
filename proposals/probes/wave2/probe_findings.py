"""Wave-2 findings re-check (triefocals-4az.42): runtime half.

Run: uv run python proposals/probes/wave2/probe_findings.py
Each block prints the observed behaviour on the current branch; the proposal
quotes the output (marked "measured").
"""

from __future__ import annotations

import operator
from dataclasses import dataclass, field
import timeit
from typing import Any

from immutables import Map

import triefocals as tf
from triefocals import at


def show(label: str, thunk: Any) -> None:
    try:
        out = thunk()
    except Exception as e:  # noqa: BLE001 - probe prints any failure
        out = f"{type(e).__name__}: {e}"
    print(f"{label:<58} -> {out!r}")


print("== cluster 1: typed state leaks")
tweets: Map[int, tuple[int, ...]] = Map({1: (10,)})
# combine is Callable[[Any, Any], Any]: a list-returning combine lands.
show("merge_with combine returning a list", lambda: tf.merge_with(tweets, Map({1: (11,)}), combine=lambda a, b: [*a, *b]))
# tf.merge sources are *sources: object: a dict lands verbatim under a Map tree.
show("tf.merge dict source for a missing key", lambda: type(tf.merge(Map(u=Map()), {"v": {"x": 1}})["v"]))
# Focus.merge sources are typed A (statically checked, see typing probe).
show("at(m).merge(Map) (typed sources)", lambda: (at(Map(a=1)).merge(Map(b=2))))
# raw-path set_ value is Any.
show("tf.set_ raw path, wrong value type", lambda: tf.set_(tweets, [1], "oops"))



@dataclass(frozen=True)
class User:
    tweets: tuple[int, ...] = ()
    following: Map[int, bool] = field(default_factory=Map)


users: Map[int, User] = Map({1: User((10,))})
# A frozen dataclass is the per-key-typed record (house style); merge into it works...
show("merge_with into an existing record", lambda: tf.merge_with(users, Map({1: Map(tweets=(11,))}), combine=operator.add)[1])
# ...but a missing record key gets the partial Map source placed verbatim (unsound).
show("merge_with, missing uid, partial Map source", lambda: type(tf.merge_with(users, Map({2: Map(tweets=(11,))}), combine=operator.add)[2]))
show("Focus update(default=User()) instead", lambda: (at(users) / 2).update(lambda u: tf.merge_with(u, Map(tweets=(11,)), combine=operator.add), default=User())[2])

print("== cluster 2: key/path-blind combine")
state = Map(count=Map(a=1), ptr=Map(a=5))
show("merge_with add sums counters AND pointers", lambda: tf.merge_with(state, Map(count=Map(a=1), ptr=Map(a=7)), combine=operator.add))
show("two calls: merge_with on one subtree, merge on the other",
     lambda: tf.merge(tf.merge_with(state, Map(count=Map(a=1)), combine=operator.add), Map(ptr=Map(a=7))))
show("Focus spelling of the same",
     lambda: at(tf.merge(state, Map(ptr=Map(a=7)))).merge_with(Map(count=Map(a=1)), combine=operator.add))

print("== cluster 3: batch edits")
m = Map(a=1, b=Map(c=2, d=3), e=4)
show("omit several paths in one call", lambda: tf.omit(m, "a", "b.c"))
show("pop -> (value, root)", lambda: tf.pop(m, "b.c"))
show("merge then unset (no delete marker)", lambda: tf.unset(tf.merge(m, Map(e=5)), "a"))

print("== cluster 5: sequence writes")
grid = Map(grid=((1, 2), (3, 4)))
show("set_ past the end pads with None", lambda: tf.set_(grid, ["grid", 3, 0], 9))
show("set_ at len appends", lambda: tf.set_(grid, ["grid", 2], (5, 6)))
show("negative index on a tuple", lambda: tf.get(grid, ["grid", -1, -1]))
show("negative index on int-keyed Map is key -1", lambda: tf.get(Map({-1: "k"}), [-1]))
show("merge index-wise: None at 0 replaces row 0", lambda: tf.merge(grid, Map(grid=(None,))))
show("merge index-wise: () at 0 keeps row 0", lambda: tf.merge(grid, Map(grid=((), (9,)))))
show("typed / index into a tuple focus", lambda: (at(((1, 2), (3, 4))) / 1).get())  # type: ignore[operator]

print("== cluster 7: smaller ergonomics")
snaps = Map({0: Map({3: 7})})
show("get default covers a missing PREFIX (snap 5)", lambda: tf.get(snaps, [5, 3], 0))
show("get on the prefix first, then default", lambda: tf.get(tf.get(snaps, [5]), [3], 0))
show("Focus get(default) on a missing prefix", lambda: (at(snaps) / 5 / 3).get(0))
show("one literal, coinciding keys: last write wins", lambda: tf.merge(Map({0: Map(a=1)}), Map({0: Map(n=1), **{0: Map(p=2)}})))
show("variadic sources keep both writes", lambda: tf.merge(Map({0: Map(a=1)}), Map({0: Map(n=1)}), Map({0: Map(p=2)})))
show("merge_with add on tuples concatenates", lambda: tf.merge_with(Map(c=(2, 0)), Map(c=(0, 1)), combine=operator.add))
show("merge on tuples is index-wise", lambda: tf.merge(Map(c=(2, 0)), Map(c=(0, 1))))
show("update(default=) for a single leaf", lambda: tf.update(Map(), ["h", 3], lambda t: (*t, 1), default=()))

print("== cluster 5 timing (1476 shape: 100x100 grid, one full-grid fill)")
N = 100
g0 = Map(grid=tuple(tuple(0 for _ in range(N)) for _ in range(N)))


def per_row(g: Any) -> Any:
    for r in range(N):
        g = tf.set_(g, ["grid", r], tuple(7 for _ in range(N)))
    return g


def one_merge(g: Any) -> Any:
    return tf.merge(g, Map(grid=tuple(tuple(7 for _ in range(N)) for _ in range(N))))


def per_cell(g: Any) -> Any:
    for r in range(N):
        for c in range(N):
            g = tf.set_(g, ["grid", r, c], 7)
    return g


assert per_row(g0) == one_merge(g0) == per_cell(g0)
for name, fn, reps in (("per-row set_", per_row, 50), ("one tf.merge", one_merge, 10), ("per-cell set_", per_cell, 2)):
    t = min(timeit.repeat(lambda: fn(g0), number=reps, repeat=3)) / reps
    print(f"{name:<20} {t * 1e3:8.2f} ms/fill")
