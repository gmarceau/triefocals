"""Static close gate for triefocals-4az.86.11 (sound-creation.md Q4): untyped writes
return Any / object. Runtime half: examples/leetcode/dlist.py keeps passing the LC tests
with its two cast(_State[K, V], ...) and `uv run task check` stays green."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, NamedTuple, assert_type

from immutables import Map

import triefocals as tf
from triefocals import Lens, at
from triefocals._focus import Focus

MM = Map[str, Map[str, int]]
mm: MM = Map()


class User(NamedTuple):
    tweets: tuple[int, ...] = ()


users: Map[int, User] = Map()

# // drops S
assert_type(at[MM] // "b.y", Lens[Any, Any])
assert_type(at(mm) // "b.y", Focus[Any, Any])
assert_type((at(mm) // "b.y").set("str"), Any)
assert_type(tf.set_(mm, at[MM] // "b.y", "str"), Any)
# PathLike writes return Any; unset keeps S
assert_type(tf.set_(mm, "b.y", "str"), Any)
assert_type(tf.update(mm, "b.y", lambda v: v), Any)
assert_type(tf.pop(mm, "b.y")[1], Any)
assert_type(tf.unset(mm, "b.y"), MM)
# typed paths keep S
assert_type(tf.set_(mm, at[MM] / "b" / "y", 1), MM)
# merge / merge_with: typed overload -> S, untyped -> object
assert_type(tf.merge(mm, Map(a=Map(b=2))), MM)
assert_type(tf.merge_with(mm, Map(a=Map(b=2)), combine=lambda d, s: s), MM)
ok: Map[int, User] = tf.merge(users, Map({2: User((11,))}))
bad: Map[int, User] = tf.merge(users, Map({2: Map(tweets=(11,))}))  # type: ignore  # object: not assignable
bad2: Map[int, User] = tf.merge_with(users, Map({2: Map(tweets=(11,))}), combine=lambda d, s: s)  # type: ignore
# a dict source of another type: the honest join (no context)
assert_type(tf.merge(mm, {"b": {"y": "str"}}), Mapping[str, Mapping[str, object]])
