# Paths

This page covers the functions that take a path: `get`, `has`, `set_`,
`update`, `unset`, and `pop`. After it you can read, write, and remove a value
deep inside nested data in one call, and you know what each call returns and
when it raises. It assumes [Persistent data](01-persistent-data.md), and that
you have met pydash's `get` and `set_`.

Two terms first. A *raw path* is a pydash path: a string such as
`"items[0].price"`, or a list of keys such as `["items", 0, "price"]`. And
every write here is *persistent* (functional-style): the value is never
changed in place, a write gives you a new value, and the old one is still
there, unchanged.

```python
from triefocals import get, has, pop, set_, unset, update

cart = {
    "customer": "ann",
    "items": [{"name": "shoes", "price": 12.50}, {"name": "hat", "price": 20.00}],
}

assert get(cart, "items[1].name") == "hat"
assert has(cart, "items[0].price")
assert not has(cart, "coupon")

on_sale = set_(cart, "items[0].price", 10.00)
assert on_sale["items"][0] == {"name": "shoes", "price": 10.00}
assert cart["items"][0] == {"name": "shoes", "price": 12.50}  # unchanged

doubled = update(cart, ["items", 1, "price"], lambda price: price * 2)
assert doubled["items"][1] == {"name": "hat", "price": 40.00}

hat, rest = pop(cart, "items[1]")
assert hat == {"name": "hat", "price": 20.00}
assert rest["items"] == [{"name": "shoes", "price": 12.50}]
assert unset(cart, "items[1]") == rest
```

## Usage

Each function takes the value first and the path second. The sections below
go from the function you will call most to the one you will call least.

### Reading: `get`, `has`, and `has_all`

`get` reads the value at a path. When any segment is missing it raises
`KeyError`, or returns the default you pass. In pydash the default is always
there; here it is opt-in, and an explicit `None` is a real default. That keeps
typed reads exact instead of widening them to `T | None`. `has` and `has_all`
test whether the path exists, and a `None` value counts as present:

```python
import pytest
from immutables import Map

from triefocals import get, has, has_all

m = Map(a=Map(b=None), xs=(10, 20))
assert get(m, "xs[1]") == 20
with pytest.raises(KeyError):
    get(m, "a.c")
assert get(m, "a.c", default="none here") == "none here"
assert get(m, "a.c", default=None) is None
assert get(m, "a.b", default="default") is None  # present, and None
assert has(m, "a.b")
assert not has(m, "a.c.d")
assert has_all(m, ["xs", 0])
```

The default covers the whole path, not only the leaf: a missing prefix
returns it too, as in pydash. For a default on the leaf only, get the prefix
first, so that a missing prefix still raises. The second half of this block
does the same with `at(m)`, which
[Updating a value where it lives](04-focus.md) introduces.

```python
import pytest
from immutables import Map

from triefocals import at, get

m = Map({0: Map({3: 7})})
assert get(m, [5, 3], default=0) == 0  # prefix 5 is missing: the default
assert get(get(m, [0]), [9], default=0) == 0  # leaf 9 is missing: the default
with pytest.raises(KeyError):
    get(get(m, [5]), [3], default=0)  # prefix 5 is missing: KeyError

# on a focus, .get() the prefix first in the same way
assert (at(m) / 5 / 3).get(default=0) == 0
assert (at((at(m) / 0).get()) / 9).get(default=0) == 0
with pytest.raises(KeyError):
    (at((at(m) / 5).get()) / 3).get(default=0)
```

### Writing: `set_`

`set_` writes at a path and returns the new value. The value you passed in is
unchanged.

```python
from immutables import Map

from triefocals import set_

m = Map(a=Map(b=(Map(c=0),)))
m2 = set_(m, "a.b[0].c", 1)
assert m2 == Map(a=Map(b=(Map(c=1),)))
assert m == Map(a=Map(b=(Map(c=0),)))  # unchanged

assert set_(Map(), "x.y[1]", "hi") == Map(x=Map(y=(None, "hi")))
assert set_(Map(), ["a.b"], 1) == Map({"a.b": 1})  # list paths take keys literally
```

The last two lines write where there was nothing. A *missing level* is a
container on the way to the end of the path that is not there yet, such as
`x` and `x.y` in an empty `Map`. `set_` creates each missing level: a `Map()`
for a key, and a `tuple` for an index, padded with `None`.

### Updating: `update`

`update` calls a function on the current value. On a missing path it raises
`KeyError`, unless you pass `default=`, which the function then receives. So
the function always sees a real value, never `None` for "missing". To write a
constant, use `set_`.

```python
from immutables import Map

from triefocals import update

counts: Map[str, int] = update(Map(), "count", lambda n: n + 1, default=0)
assert counts == Map(count=1)
assert update(counts, "count", lambda n: n + 1) == Map(count=2)
```

### Removing: `unset` and `pop`

`unset` returns the new value, where pydash returns a `bool`. A missing path
returns the value you passed in. `pop` is `get` and `unset` in one walk: it
returns the removed value and the new value, as a pair, and raises `KeyError`
on a missing path unless you pass a default.

```python
import pytest
from immutables import Map

from triefocals import at, pop, unset

m = Map(a=Map(b=1, c=2))
assert unset(m, "a.b") == Map(a=Map(c=2))
assert unset(m, "a.zzz") is m

value, rest = pop(m, "a.b")
assert (value, rest) == (1, Map(a=Map(c=2)))
assert pop(m, "a.zzz", default=None) == (None, m)

d = {"a": 1, "b": 2}
with pytest.raises(TypeError):
    unset(d, "a")  # a plain dict may be a TypedDict
assert unset(d, at[dict[str, int]] // "a") == {"b": 2}
```

The last lines show the removal rule, which a pydash user meets the first time
they `unset` a key of a plain `dict`. The result of a removal has to be a
value its type still admits, so a removal only deletes where an entry may
vanish. That is the case in a `Map` or a `list`. It is also the case in a
container whose declared type says so: a mapping that is not a `TypedDict`,
as in `at[dict[str, int]]`, or a sequence of any length with one element
type, as in `at[tuple[int, ...]]`. `at[T]` is how you declare a type, and
[Lenses](03-lenses.md) introduces it.

Everything else raises `TypeError`, even when the key is absent. A *fixed
tuple*, in this list, is one such as `tuple[int, str]`: a set length, and a
type for each slot.

- a `dict` or `tuple` with no declared type, since it may be a `TypedDict` or
  a fixed tuple;
- a `TypedDict`;
- a fixed tuple;
- a field of a *record*, which is a value with named fields: a dataclass, a
  namedtuple, a pydantic model;
- a scalar.

There is one exception. A fixed tuple slot or a record field whose declared
type admits `None` (`int | None`, `Any`, `object`) gets `None` instead, so
`unset(Box(w=3), "w") == Box(w=None)` for a dataclass with `w: int | None`.
Section 6 of [Differences from pydash](../differences-from-pydash.md) has the
whole rule.

## Write semantics

Three rules hold for every write.

- Nothing is ever mutated. `dict` and `list` are copied on write. `Map` and
  `tuple` are rebuilt, and so are records: a namedtuple via `_replace`, and a
  dataclass (frozen or not) or anything else with `__replace__` via
  `copy.replace`. A name that isn't a field of the record raises `TypeError`.
- Writing the value that is already there returns the same object (`is`).
- Every typed write keeps the static type of its input under `mypy --strict`.
  A raw-path write (a raw path, `//`, `.path(p)`, or a lens composed with
  one) returns `Any`, and `merge` with sources of another type returns
  `object`: mypy can't vouch for what a raw path writes, so the result
  doesn't claim the input's type. A write through `.attr(name)` raises
  `TypeError`. `unset` keeps the type. Typed writes, and the lens spellings
  in this list, are the subject of [Lenses](03-lenses.md).

Here one write goes through a `dict`, a `list`, a dataclass, and a `tuple`:

```python
from dataclasses import dataclass

from triefocals import set_


@dataclass(frozen=True)
class Post:
    title: str
    tags: tuple[str, ...]


d = {"posts": [Post("hello", ("a",))]}
d2 = set_(d, "posts[0].tags[0]", "b")
assert d2 == {"posts": [Post("hello", ("b",))]}
assert d == {"posts": [Post("hello", ("a",))]}  # the dict and list were copied
assert set_(d2, "posts[0].title", "hello") is d2
```

## Raw paths and data keys

A *data key* is a key that comes from your data rather than from your source
code, such as a user name or a station ID. Raw paths use pydash's grammar, and
it reinterprets some keys. Even list paths do this: a list element that is
exactly a bracketed integer, like `"[0]"`, is read as an index, and backslash
escapes are removed. So a data key must never go into a raw path.

Give it to a lens instead. A *lens* is a path stored as a value, and
[the next page](03-lenses.md) is about them; here you need only two
spellings. `at / k` steps into the key `k`, and `.key(k)` is the same step as
a method. Both take any hashable key literally.

```python
from immutables import Map

from triefocals import at, get, set_

stations = Map({"[0]": Map(checkins=3)})

# Wrong: "[0]" becomes the index 0, which writes a second branch at the int key 0
# and reads it back the same way, so a round-trip test won't catch it.
bad = set_(stations, ["[0]", "checkins"], 99)
assert bad == Map({0: Map(checkins=99), "[0]": Map(checkins=3)})
assert get(bad, ["[0]", "checkins"]) == 99

# Right: an exact-key lens.
checkins = at / "[0]" / "checkins"
assert checkins.set(stations, 99) == Map({"[0]": Map(checkins=99)})
assert set_(stations, at().key("[0]").key("checkins"), 99) == checkins.set(stations, 99)

# A key with a backslash in it, a-backslash-dot-b. In a list element, one or two
# backslashes land on the key "a.b"; only four reach the literal key.
BS = "\\"  # one backslash
data = Map({f"a{BS}.b": "backslash", "a.b": "dot"})
assert get(data, [f"a{BS}.b"]) == "dot"
assert get(data, [f"a{BS * 2}.b"]) == "dot"
assert get(data, [f"a{BS * 4}.b"]) == "backslash"
assert get(data, at / f"a{BS}.b") == "backslash"  # exact, no counting
```

`.index(i)` spells a sequence index, and `.attr(name)` reads a record
attribute (writes through it raise `TypeError`). The full token grammar is in the `PathLike` docstring.

### A tuple is not a path

The functions on raw paths have to guess what their argument means: a `str` is
parsed into segments, and a `list` is a path of one token per element. A tuple
could mean either thing: `("A", "B")` reads as the path `A.B` just as well as
the single key `("A", "B")`. It is too ambiguous to accept, so `PathLike`
(`str | int | list`) leaves tuples out and mypy rejects
`set_(m, ("A", "B"), 1)`.

Say what you mean: `["A", "B"]` for the path, and `at / ("A", "B")` for the
key. A list path holding the tuple, `[("A", "B")]`, is the key too. `/`
doesn't have to guess, because it always takes exactly one key, never a path,
so a tuple there is a key. `//` takes only raw paths, so it raises `TypeError`
on a tuple. At runtime a bare tuple still reads as one key, for pydash parity,
but typed code can't rely on that.

```python
import pytest
from immutables import Map

from triefocals import at, get

m = Map({("A", "B"): 1, "A": Map(B=2)})
assert get(m, at / ("A", "B")) == 1  # the tuple key
assert get(m, [("A", "B")]) == 1  # a tuple element of a list path is one key
assert get(m, ["A", "B"]) == 2  # the path A.B
with pytest.raises(TypeError):
    at // ("A", "B")  # type: ignore[operator]
```

### A string segment that falls back to an int key

Raw paths also keep pydash's `int(key)` fallback: a string segment that isn't a
key is retried as an `int`, so `"a.0"` reads an existing int key `0`, and
writes go to the same slot. `set_int_key_fallback(False)` turns it off for the
whole process, and `with int_key_fallback(False):` inside a block. Lenses and
`merge` don't depend on it: `at / 0` is the int key, and merge keys match
exactly.

```python
from immutables import Map

from triefocals import at, get, has, int_key_fallback

m = Map({0: "x"})
assert get(m, "0") == "x"  # no '0' key, so it falls back to the int key 0
with int_key_fallback(False):
    assert not has(m, "0")
    assert get(m, at / 0) == "x"
assert get(m, "0") == "x"  # restored on exit
```

Next: [Lenses](03-lenses.md).
