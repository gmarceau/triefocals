# Differences from pydash

triefocals parses paths exactly as pydash does (it uses pydash's own parser),
and `get`, `has`, `set_`, `update`, and `unset` take the same arguments. What a
call *does* is different. The thirteen numbered sections below say
what a call returns, what a write creates and where it lands, and when a call
raises: one page for a pydash user to read and know what to expect. The last
section collects five smaller differences. Every pydash behavior below
was checked against pydash 8.1.0, and every code block on this page runs as a
test (`tests/test_readme.py`).

The first difference is the reason for the library; most of the others follow
from it, or from keeping the functions precisely typed under `mypy --strict`.

## 1. Nothing is mutated

**pydash:** `set_`, `update`, and `unset` change `obj` in place and return it.

**triefocals:** they return a new object and leave `obj` alone. `dict` and
`list` are copied on write, `Map` and `tuple` are rebuilt, and the parts the
write didn't touch are shared with the original. A write that changes nothing
returns `obj` itself: test with `is` to learn whether anything happened.

```python
from immutables import Map

from triefocals import set_, unset, update

d = {"a": {"b": 1}, "xs": [1]}
d2 = set_(d, "a.b", 2)
assert d2 == {"a": {"b": 2}, "xs": [1]}
assert d == {"a": {"b": 1}, "xs": [1]}  # pydash would have changed d
assert d2["xs"] is d["xs"]  # untouched parts are shared
assert set_(d, "a.b", 1) is d  # nothing changed

m = Map(a=Map(b=1, c=2))
assert update(m, "a.b", lambda n: n + 1) == Map(a=Map(b=2, c=2))
assert unset(m, "a.b") == Map(a=Map(c=2))
assert m == Map(a=Map(b=1, c=2))
```

## 2. Created levels are persistent

**pydash:** a missing level is created as a `dict` for a key and a
`list` for an index `[i]`.

**triefocals:** it is created as a `Map()` for a key and a `tuple` for an
index, padded with `None` up to `i`. A persistent write shouldn't plant mutable
containers in the result.

```python
from immutables import Map

from triefocals import set_

assert set_(Map(), "x.y[1]", "hi") == Map(x=Map(y=(None, "hi")))
assert set_({}, "a[2]", 1) == {"a": (None, None, 1)}
```

That is the rule for raw paths, which have no declared type. A typed lens
(`at[T] / k`, `.index(i)`, `.field(...)`) creates a missing level as the empty
value of its declared type instead (a record with defaults included), and its
`.index(i)` never pads: it appends at `len` and raises `IndexError` further. A
raw path under `at[T]` still creates what pydash creates, but raises
`TypeError` when that disagrees with the declared type. See
[Lenses, "Typed lenses"](guide/03-lenses.md#typed-lenses).

## 3. Immutable containers on the path are writable

**pydash:** writing into a `tuple`, a namedtuple, or a frozen dataclass raises
`AttributeError` (`FrozenInstanceError` for the dataclass).

**triefocals:** they are written through like any other container. A `tuple`
is rebuilt, a namedtuple goes through `_replace`, and a frozen dataclass, or
anything else with `__replace__`, goes through `copy.replace`. `str` and
`bytes` are values, not containers, and raise `TypeError`.

```python
from collections import namedtuple
from dataclasses import dataclass

import pytest
from immutables import Map

from triefocals import set_

Point = namedtuple("Point", "x y")


@dataclass(frozen=True)
class Box:
    w: int


assert set_(Map(a=(1, 2)), "a.0", 9) == Map(a=(9, 2))
assert set_(Map(a=Point(1, 2)), "a.x", 9) == Map(a=Point(9, 2))
assert set_(Map(a=Box(1)), "a.w", 9) == Map(a=Box(9))
with pytest.raises(TypeError):
    set_(Map(a="xy"), "a.0", "z")
```

## 4. An existing `None` level is written through

**pydash:** if a level on the way exists and is `None`, `set_` and `update`
quietly do nothing.

**triefocals:** a `None` level is replaced, exactly as a missing one
would be. Reads already treat the two alike, and in typed code "absent" is
spelled as an `X | None` field, which mypy cannot tell apart from a missing
key; writes that created through one and silently dropped the other would be
a trap.

```python
from immutables import Map

from triefocals import set_, update

assert set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))
assert update(Map(a=None), "a.b", lambda n: n + 1, default=0) == Map(a=Map(b=1))
```

## 5. Writes go to the slot the read hit

**pydash:** with an existing int key `0`, `get(m, "a.0")` reads it, but
`set_(m, "a.0", v)` adds a second, string key `'0'`, and `unset(m, "a.0")` does
nothing.

**triefocals:** `set_`, `update`, and `unset` resolve each segment the same way
`get` does, so they change or remove key `0`.

```python
from immutables import Map

from triefocals import get, set_, unset

m = Map(a=Map({0: "x"}))
assert get(m, "a.0") == "x"
assert set_(m, "a.0", "y") == Map(a=Map({0: "y"}))
assert unset(m, "a.0") == Map(a=Map())
```

The read fallback goes one way, from the string `'45'` to the int `45`, and only
when `'45'` is absent. A missing slot is written as parsed. The same path can then
address two different keys, depending on the data:

```python
from immutables import Map

from triefocals import get, set_

m = Map({45: Map(t="x")})
assert get(m, "45.t") == "x"  # no '45' key, so it falls back to the int key 45
assert set_(m, "45.t", 1) == Map({45: Map(t=1)})  # writes the int key the read hit
assert set_(Map(), "45.t", 1) == Map({"45": Map(t=1)})  # nothing to hit: string key

both = Map({"45": Map(t="s"), 45: Map(t="i")})
assert get(both, "45.t") == "s"  # the string key wins when both exist
assert set_(both, "45.t", 1) == Map({"45": Map(t=1), 45: Map(t="i")})
```

To reach the int key no matter what the data holds, use `at().key(45)`. To turn
the fallback off, call `set_int_key_fallback(False)`, or use
`with int_key_fallback(False):` for one block. See
[Paths, "Raw paths and data keys"](guide/02-paths.md#raw-paths-and-data-keys).

## 6. `unset` returns the new object

**pydash:** `unset` returns a `bool` saying whether something was removed.

**triefocals:** since nothing is mutated, `unset` returns the new object. A
missing path returns `obj` itself. A field that cannot be removed, such as a
dataclass field typed `int`, raises `TypeError` (pydash returns `False`).

A removal (`unset`, `omit`, `pop`, and the lens and focus methods) must also
leave a value its static type admits, so it only deletes where an entry may
vanish. This section states the rule in full;
[Paths, "Removing"](guide/02-paths.md#removing-unset-and-pop) explains it step
by step, with the reason for each refusal and what to write instead.
The entry may vanish:

- from an `immutables.Map` or a `list`, whatever the declared type;
- from a container whose declared type is a sequence of any length with one
  element type (`tuple[T, ...]`, `Sequence[T]`, `list[T]`) or a mapping that is not a
  `TypedDict` (`dict[K, V]`, `Mapping[K, V]`, `Map[K, V]`). The declared type
  comes from `at[T]` or `at[T](v)` (walked down the steps) or from a record's
  field hints. `at(v)` doesn't count: it only knows `type(v)`, which says nothing
  about the entries.

Everything else raises `TypeError`: a `dict` or `tuple` with no declared type
(it may be a `TypedDict` or a fixed tuple), a `TypedDict` (any key), a fixed
tuple, a record field, and a value with no entries (an `int`, a `str`). Of
these, pydash deletes the `dict` and `TypedDict` keys; for the rest it returns
`False` and leaves the object alone. This means a raw path never removes from a `dict`
or a `tuple`; declare it, `unset(d, at[dict[str, int]] // "a")`. The decision is
made by type before
looking at the data: removing an absent key from a refused container raises
too, and so does `pop` with a default. A missing level gives `obj`
itself, unless its declared type refuses.

One exception writes `None` instead of refusing: a slot of a fixed-shape
container whose declared type admits `None`. That is a fixed tuple slot (by its
declared type, e.g. `at[tuple[int, str | None]]`) or a record field (a
dataclass, namedtuple, or pydantic model field, by the class's hints, which makes `at(v)`
and raw paths work too). The slot admits `None` when its type is `Any`,
`object`, `None`, or a union holding one of them (looking through aliases,
`Annotated`, and `NewType`); a `TypeVar`, an unresolved string annotation, and a
`Literal` without `None` don't. pydash `unset` leaves the tuple entry or the
field alone and returns `False`; triefocals keeps the shape and writes `None`,
and `pop` returns `(old value, obj with None there)`. A slot
already holding `None` gives `obj` itself. A field the record doesn't have still
raises, and so does a `TypedDict` `NotRequired` key; the field's default is not
restored.

```python
from dataclasses import dataclass

import pytest
from immutables import Map

from triefocals import at, unset

m = Map(a=Map(b=1, c=2))
assert unset(m, "a.b") == Map(a=Map(c=2))
assert unset(m, "a.zzz") is m


@dataclass(frozen=True)
class Box:
    w: int


@dataclass(frozen=True)
class OptBox:
    w: int | None


with pytest.raises(TypeError):
    unset(Map(a=Box(1)), "a.w")
assert unset(Map(a=OptBox(1)), "a.w") == Map(a=OptBox(None))  # pydash: False

d = {"a": 1, "b": 2}
with pytest.raises(TypeError):
    unset(d, "a")  # pydash: {"b": 2}
assert unset(d, at[dict[str, int]] // "a") == {"b": 2}
with pytest.raises(TypeError):
    unset(Map(xs=(1, 2)), "xs[0]")  # pydash: False
assert unset(Map(xs=[1, 2]), "xs[0]") == Map(xs=[2])
```

## 7. The empty path is the whole object

**pydash:** `set_(obj, [], v)` writes `v` under a `None` key, and `unset(obj, [])`
is a silent no-op.

**triefocals:** the empty path focuses on `obj` itself, so `set_` returns `v`.
`unset` removes a focus *from its parent*, and the root has no parent. That makes the
empty path a focus that is present but unremovable, like a dataclass field
(section 6): it raises `TypeError`. That is the same under every spelling, raw
`[]` as much as `path([])` or `at()`.

```python
import pytest
from immutables import Map

from triefocals import get, path, set_, unset

assert set_(Map(a=1), [], 2) == 2
assert get(Map(a=1), []) == Map(a=1)
with pytest.raises(TypeError):
    unset(Map(a=1), [])
with pytest.raises(TypeError):
    unset(Map(a=1), path([]))
```

## 8. Missing values raise, unless you pass a default

**pydash:** `get` returns `None` for a missing path; `update` calls the updater
with `None`; a non-callable updater is written as a constant.

**triefocals:** `get` raises `KeyError` unless you pass a default, and an
explicit `None` counts as a real default. `update` raises `KeyError` on a
missing leaf unless you pass `default=`, which the updater then receives. The
updater must be callable; use `set_` to write a constant. An opt-in default
keeps `get` typed as the focus type `A` instead of `A | None`, and lets an
updater rely on getting an `A`, never `None` for "missing".

The default is keyword-only everywhere: `get(m, p, default=d)`,
`pop(m, p, default=d)`, `m.get_path(p, default=d)`, and on lenses and focuses
(`lens.get(s, default=d)`, `focus.get(default=d)`, and the same for `pop`). pydash's
`get(obj, path, default)` takes it positionally; here a third positional
argument is a `TypeError` (and a mypy error), so a default always reads as one.

```python
import pytest
from immutables import Map

from triefocals import get, update

with pytest.raises(KeyError):
    get(Map(), "a")
assert get(Map(), "a", default=None) is None
assert get(Map(), "a", default=0) == 0
with pytest.raises(TypeError):
    get(Map(), "a", 0)  # type: ignore[call-overload]  # pydash: 0

with pytest.raises(KeyError):
    update(Map(), "n", lambda n: n + 1)
assert update(Map(), "n", lambda n: n + 1, default=0) == Map(n=1)
with pytest.raises(TypeError):
    update(Map(n=1), "n", 5)  # type: ignore[call-overload]
```

## 9. `[3]` is always an index

**pydash:** `[3]` on a missing level creates a `list`.

**triefocals:** `[3]` (or `3` in a list path) is always an index, so it creates
a `tuple` (see 2). A raw path cannot spell an integer `Map` key that doesn't
exist yet; use a lens, `at().key(3)` (or `/ 3` under a typed root `at[T]`), for
that. The lens operator `/` steps into one exact key and never parses it; `//`
appends a raw path and parses it like pydash. Without a declared type, `/ 3` through
a missing level raises `KeyError`, because `3` could be a `Map` key or a tuple
index: `.key(3)` and `.index(3)` say which.

```python
from immutables import Map

from triefocals import at, set_

assert set_(Map(), "a[3]", 1) == Map(a=(None, None, None, 1))
assert set_(Map(), ["a", 3], 1) == Map(a=(None, None, None, 1))
assert (at // "a[3]").set(Map(), 1) == Map(a=(None, None, None, 1))
assert (at / "a").key(3).set(Map(), 1) == Map(a=Map({3: 1}))
assert (at[Map[str, Map[int, int]]] / "a" / 3).set(Map(), 1) == Map(a=Map({3: 1}))
```

## 10. `Map` methods are named `*_path`

**pydash:** pydash has no methods; you call the free functions.

**triefocals:** besides the free functions, `import triefocals.patch` adds
`get_path`, `has_path`, `set_path`, `update_path`, and `unset_path` to `Map`.
mypy cannot see methods patched onto a C type, so `m.set_path(...)` is an
`attr-defined` error under type checking; typed code calls `set_(m, ...)`.
There is no `has_all_path`: on a raw path, `has_all` is the same as `has`.
See [Integrations](guide/07-integrations.md).

```python
import triefocals.patch  # noqa: F401  (installs the methods)
from immutables import Map

m = Map(a=Map(b=1))
assert m.get_path("a.b") == 1  # type: ignore[attr-defined]
assert m.has_path("a.b")  # type: ignore[attr-defined]
assert m.set_path("a.b", 2) == Map(a=Map(b=2))  # type: ignore[attr-defined]
assert m.update_path("a.b", lambda n: n + 1) == Map(a=Map(b=2))  # type: ignore[attr-defined]
assert m.unset_path("a.b") == Map(a=Map())  # type: ignore[attr-defined]
assert not hasattr(m, "has_all_path")
```

## 11. `merge` is pure, and strict at the top level

**pydash:** `merge(obj, *sources)` deep-merges into `obj` in place (nested
dicts and lists too) and returns it. Only `dict` and `list` merge; a `tuple` on
either side is replaced. At the top level it is lenient: a scalar source is
ignored, a trailing callable becomes a `merge_with` customizer, and a source of
the other kind of container is written into `obj` key by key
(`merge({"a": 1}, [9])` gives `{"a": 1, 0: 9}`). That customizer, in
`merge_with(obj, source, callback)`, is consulted at *every* source key with
five arguments (`src_value, obj_value, key, destination, source`), may return
`None`/undefined to fall back to the default rule, and sees the partially
mutated destination.

**triefocals:** `merge` returns a new object, sharing everything it didn't
change; a merge that changes nothing returns `obj` itself. `Map` merges with
`dict` and `tuple` with `list`, in any mix, and the destination's container
type wins. A mapping merges field by field into a namedtuple or dataclass.
A source that cannot be merged into `obj` as a whole raises `TypeError`. Keys
match exactly, so `'0'` and `0` stay separate keys. The rest is as in pydash:
lists merge index by index, a `None` source value overwrites, `merge(None, ...)`
is `None`, and `None` sources are skipped. Because merging is iterative, very deep
data doesn't hit the recursion limit.

`merge_with(obj, *sources, combine=f)` is `merge` with one rule left for you
to give. Where both sides have a key and the two values would not deep-merge,
the result takes `f(dest_value, src_value)` instead of the source value. That
covers two sequences, a source value that is a record, mismatched kinds of
container, scalars, and `str`/`None` values. For two sequences, `f` is called
and its result is used, where `merge` would go index by index; use `merge` if
index by index is what you want. Mapping-into-mapping and mapping-into-record
still deep-merge, and a source key the destination lacks still places the
source value, so `f` is a rule for *collisions* only. It is called nowhere
else: not at the top level, not for absent keys. The result of `f` is always
used: returning `None` puts `None` there and does not fall back to the default
rule, as it does in pydash. `f` takes two arguments, destination first, unlike
pydash's five-argument source-first customizer. See
[Merge and omit](guide/05-merge-omit.md).

```python
import dataclasses

import pytest
from immutables import Map

from triefocals import merge

d = {"a": {"b": 1}, "xs": [1, 2, 3]}
assert merge(d, {"a": {"c": 2}, "xs": [9]}) == {"a": {"b": 1, "c": 2}, "xs": [9, 2, 3]}
assert d == {"a": {"b": 1}, "xs": [1, 2, 3]}  # pydash would have changed d
assert merge(d, {"a": {"b": 1}}) is d  # nothing changed

m = Map(a=Map(b=1), xs=(1, 2, 3))
assert merge(m, {"a": {"c": 2}, "xs": [9]}) == Map(a=Map(b=1, c=2), xs=(9, 2, 3))


@dataclasses.dataclass(frozen=True)
class Point:
    x: int
    y: int


assert merge(Map(p=Point(1, 2)), Map(p=Map(y=5))) == Map(p=Point(1, 5))

with pytest.raises(TypeError):
    merge({"a": 1}, [9])


# merge_with: a leaf rule that keeps the three smallest suggestions
from triefocals import merge_with

t = Map(w=("mobile",))
for word in ("moneypot", "monitor", "mouse", "mousepad"):
    t = merge_with(t, Map(w=(word,)), combine=lambda d, s: tuple(sorted(set(d) | set(s)))[:3])
assert t == Map(w=("mobile", "moneypot", "monitor"))  # capped during construction
```

## 12. `omit` and `omit_by` keep persistent types

**pydash:** `omit(obj, *paths)` returns a `dict`, whatever `obj` is. With
one-token paths only it converts `obj` to a `dict` first (`to_dict`), so a
top-level `list` gives a `dict` of the remaining indexes
(`omit([1, 2, 3, 4], 0, 3) == {1: 2, 2: 3}`); with a deeper path it deep-copies
`obj` and unsets one path after another. `omit_by(obj, iteratee)` also takes
paths in place of the callable.

**triefocals:** the result keeps `obj`'s type (a `Map` stays a `Map`), shares
what wasn't removed, and is `obj` itself when nothing was. Where pydash gives a
`dict` of remaining indexes, triefocals gives the persistent analog, an
`immutables.Map` (for `omit_by` on a sequence too). The rest is pydash's:
the argument flattening (a list or tuple argument is several paths), sequence
shifts in argument order, and a parent removed with its child. Each path
follows `unset`'s rules, and with them the differences above, per path: writes go to
the slot the read hit (section 5), a record field cannot be removed (it gets
`None` when its type admits `None`) and the empty path raises (sections 6
and 7). `omit_by` takes only a callable
(`TypeError` otherwise): pass paths to `omit`. And `omit_by` takes only an
`immutables.Map`, a `list`, or a `tuple`: a `dict` or `TypedDict` raises
`TypeError` (statically too), where pydash returns a new `dict`.

A namedtuple is a record, not a sequence: where pydash gives a `dict` of its
indexes (`omit(NT(1, 2), "a") == {0: 1, 1: 2}`), `omit` follows `unset` (a
field raises `TypeError`, present or not: section 6) and `omit_by`
raises `TypeError`. `omit_by` also raises `TypeError` on any other value with no
entries to drop (a dataclass, `None`, a `str`), where pydash returns `{}`
(for a `str`, a `dict` of the remaining characters by index).

```python
from typing import NamedTuple

import pytest
from immutables import Map

from triefocals import omit, omit_by


class NT(NamedTuple):
    a: int
    b: int


assert omit([1, 2, 3, 4], 0, 3) == Map({1: 2, 2: 3})  # pydash: {1: 2, 2: 3}
assert omit([[1, 2], 3], "0.0") == [[2], 3]  # a deeper path keeps the list
assert omit(Map(a=[1, 2, 3, 4]), "a.3", "a.0") == Map(a=[2, 3])  # argument order
assert omit_by((1, "x", 3), lambda v: isinstance(v, int)) == Map({1: "x"})
m = Map(a=1)
assert omit(m, "b") is m  # pydash: a new dict
nt = NT(1, 2)
with pytest.raises(TypeError):
    omit(nt, "z")  # a record field never vanishes, absent or not; pydash: {0: 1, 1: 2}
with pytest.raises(TypeError):
    omit_by(nt, lambda v: v == 1)  # type: ignore[call-overload]  # pydash: {1: 2}
with pytest.raises(TypeError):
    omit_by(None, lambda v: v == 1)  # type: ignore[call-overload]  # pydash: {}
with pytest.raises(TypeError):
    omit_by({"a": 1}, lambda v: v == 1)  # type: ignore[call-overload]  # pydash: {}
```

## 13. Smaller differences at the edges

These follow from the sections above. With them, this page covers every
difference that the side-by-side pydash test
(`tests/properties/test_divergence.py`) finds.

- **`unset` steps through records the way `get` does** (section 5). pydash's
  `get` and `set_` step through a namedtuple or dataclass field by name, but its
  `unset` only subscripts, so it cannot get past a record and does nothing.
  In triefocals `unset` removes the key, because each segment of every
  operation is resolved the way `get` does it. One rule covers all the operations: if `get` can
  reach a value, `unset` can remove it.
- **The second `'0'` key turns up above the leaf as well** (section 5). pydash
  `set_` adds the string key `'0'` next to an existing int key `0` at a
  level above the leaf as well as at the leaf, and the write lands in the new branch.
  triefocals writes into the existing branch, because that is the branch `get`
  reads. Otherwise a `get` after the `set_` would still see the old value.
- **A name that isn't a field raises** (section 3). On a mutable dataclass,
  pydash `set_` uses `setattr` to add a new attribute. triefocals rebuilds
  records and doesn't mutate them, so a name that isn't a field raises
  `TypeError`. A record has a fixed shape: an attribute added outside its
  fields doesn't show up in `==`, `repr`, or `dataclasses.replace`, and a frozen
  or slotted record cannot take one at all. The same name is also missing for
  `get`, `has`, and `unset`, and `merge` refuses it.
- **`unset` of a character raises** (sections 3 and 6). A `str` is a value and
  you cannot delete from it, so `unset` of one of its characters raises
  `TypeError`. pydash returns `False`. This is the rule from sections 6 and 7:
  a path that isn't there returns `obj` itself, and a focus that is there but
  cannot be removed raises. `get` reads the character, which means it is there. An index
  past the end, or a name, isn't there, and `unset` returns `obj` for it, as it
  does for a missing dataclass field.
- **Exception types differ when both raise.** triefocals raises `KeyError`
  when a read finds nothing (`get` and `pop`, and `update` without `default=`,
  which reads before it writes; section 8). It raises `TypeError` when a write
  cannot go into what is there: a value such as an `int` or `str`, a record without
  that field, a field that cannot be removed. pydash raises `AttributeError`
  in most of these cases because it falls back to `setattr`. The exact type
  comes from the operation that failed underneath (`FrozenInstanceError` for a
  frozen dataclass, `TypeError` for an int token below `None`). For this
  reason triefocals has no exception that subclasses both `TypeError` and
  `AttributeError`: an `except AttributeError` written for pydash would also
  catch real attribute bugs. Catch the triefocals types.
  Two errors pass through from below, as they do in pydash: a non-int key on a
  `list` raises `ValueError` from `int()`, and a negative index before the start
  raises `IndexError`.

```python
import dataclasses
from collections import namedtuple

import pytest
from immutables import Map

from triefocals import get, has, set_, unset, update

NT = namedtuple("NT", "x y")
assert get({"a": NT({"x": 1}, 2)}, ["a", "x", "x"]) == 1  # pydash: 1 as well
assert unset(Map(a=NT(Map(x=1), 2)), ["a", "x", "x"]) == Map(a=NT(Map(), 2))  # pydash: no-op

assert set_({"a": {0: {"b": 1}}}, "a.0.b", 2) == {"a": {0: {"b": 2}}}
# pydash: {"a": {0: {"b": 1}, "0": {"b": 2}}}


@dataclasses.dataclass
class Mut:
    w: int


with pytest.raises(TypeError):
    set_({"a": Mut(1)}, "a.z", 2)  # pydash: setattr(a, "z", 2)
assert not has({"a": Mut(1)}, "a.z")

with pytest.raises(TypeError):
    unset({"a": "xy"}, "a.0")  # present but unremovable; pydash: False
with pytest.raises(TypeError):
    unset({"a": "xy"}, "a.5")  # absent too: decided by type (section 6)

with pytest.raises(TypeError):
    set_({"a": 1}, "a.b", 2)  # pydash: AttributeError
with pytest.raises(KeyError):
    update({"a": 1}, "a.b", lambda n: n)  # nothing to read; pydash: AttributeError
with pytest.raises(TypeError):
    update({"a": 1}, "a.b", lambda n: n, default=0)  # cannot write into an int
```
