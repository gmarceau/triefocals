# Merge and omit

`merge` and `omit` are the pydash functions that change many places in one
call: `merge` folds nested values into another, and `omit` removes several
paths. Here both are *persistent* (functional-style): each returns a new
value, and the one you passed in stays as it was. Beyond the two plain calls,
you can decide what happens where both sides hold a value, merge at one spot
inside a value, and remove entries by a test instead of by path. The page assumes
[Paths](02-paths.md), and
[Updating a value where it lives](04-focus.md) for the section on `Focus.merge`.

## `merge`

`merge(obj, *sources)` deep-merges the sources into `obj`, left to right, as
pydash's `merge` does, but returns a new value.

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import merge


@dataclass(frozen=True)
class Point:
    x: int
    y: int


m = Map(a=Map(b=1), xs=(1, 2, 3), p=Point(1, 2))
assert merge(m, {"a": {"c": 2}}, Map(xs=(9,), p=Map(y=5))) == Map(
    a=Map(b=1, c=2), xs=(9, 2, 3), p=Point(1, 5)
)
assert merge(m, Map(a=Map(b=1))) is m  # nothing changed
```

- Mappings merge key by key, `Map` with `dict` in any mix.
- Sequences merge index by index, `tuple` with `list`.
- A mapping merges field by field into a namedtuple or dataclass.
- Where both sides have the key, the destination's container type wins. A key
  only the source has is placed as it is.
- A merge that changes nothing returns `obj` itself.
- A source that cannot be merged into `obj` as a whole raises `TypeError`.

A placed value is not converted, so a `dict` source can leave plain `dict`s
inside a `Map`. When `obj` is a tree of `Map`s, write the sources with `Map`
too; see
[A `dict` source leaves plain `dict`s inside a `Map`](../sharp-edges.md#a-dict-source-leaves-plain-dicts-inside-a-map).

## `merge_with`: say what a collision does

When both sides hold a plain value at the same place, such as two numbers,
`merge` takes the source value. To add them up instead, or keep the larger,
use `merge_with(obj, *sources, combine=f)`: it resolves collisions with
`f(dest_value, src_value)` instead of taking the source value.

```python
from immutables import Map

from triefocals import merge_with

counts = Map(n=1, seen=("a",), sub=Map(k=1))
more = Map(n=2, seen=("b",), sub=Map(k=10, j=5))
assert merge_with(counts, more, combine=lambda d, s: d + s) == Map(
    n=3, seen=("a", "b"), sub=Map(k=11, j=5)
)
```

A collision is a key both sides have that wouldn't deep-merge: two sequences,
two scalars, mismatched types. Two sequences are a collision here, where
`merge` would go index by index. Mappings still merge key by key, and a key
only the source has is placed as is. See
[`merge_with` combines only collisions](../sharp-edges.md#merge_with-combines-only-collisions)
for what that means for a rule you meant for every incoming value.

## Merging at a focus

`at(v)` starts a `Focus`, which is a lens that already holds the value `v`.
Its *focus* is the spot it points at in `v`. A `Focus` merges at its focus,
without wrapping the source in a `Map` for every level above it:
`(at(v) / "a" / "b").merge(src)` is `merge(v, Map(a=Map(b=src)))`. The sources
are typed as the focus.

```python
from immutables import Map

from triefocals import at

state = Map(users=Map(ravi=Map(follows=Map(chen=True))))
state2 = (at(state) / "users" / "ravi" / "follows").merge(Map(omar=True))
assert state2 == Map(users=Map(ravi=Map(follows=Map(chen=True, omar=True))))
```

## `omit` and `omit_by`

`omit(obj, *paths)` removes several paths in one call. `omit_by(obj, pred)`
removes the top-level entries where `pred(value)` or `pred(value, key)` is
truthy. Both follow pydash's `omit` and `omit_by`.

```python
from immutables import Map

from triefocals import omit, omit_by

m = Map(a=Map(b=1, c=2), d=3, xs=[1, 2, 3, 4])
assert omit(m, "a.b", "d") == Map(a=Map(c=2), xs=[1, 2, 3, 4])
assert omit(m, "xs[0]", "xs[2]") == Map(a=Map(b=1, c=2), d=3, xs=[2, 3])  # [2] after the shift
assert omit(m, "zzz") is m
assert omit([1, 2, 3, 4], 0, 3) == Map({1: 2, 2: 3})
assert omit_by(Map(a=1, b="2", c=3), lambda v: isinstance(v, int)) == Map(b="2")
```

- A list argument is several paths, as in pydash: `omit(m, ["a", "c"])`.
- Like pydash, `omit` is one `unset` per path in argument order: indexes
  into one sequence apply each after the previous shift.
- Nothing removed returns `obj` itself.
- Each path follows the removal rule of `unset`, given in
  [Paths, "Removing"](02-paths.md#removing-unset-and-pop): where `unset`
  refuses or writes `None`, so does `omit`.
- A top-level `list` or `tuple` with one-token paths becomes an
  `immutables.Map` of the remaining indexes, where pydash gives a `dict`.

Next: [Debugging](06-debugging.md).
