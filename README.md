# triefocals

Deep persistent updates for `immutables.Map`, with the API you already know
from pydash. `get`, `has`, `set_`, `update` and `unset` take the same string or
list paths as pydash (`"a.b[0].c"`, `["a", "b", 0, "c"]`), but they never
mutate: every write returns a new object and shares the untouched parts with
the old one. They work on nested `immutables.Map`, `tuple`, `dict`, `list` and
dataclass values in any mix. Requires Python 3.13+.

## Install

```sh
uv add git+https://github.com/gmarceau/triefocals
```

## Usage

`set_` writes at a path and returns the new object. Missing intermediates are
created: a `Map()` for a key, a `tuple` for an index (padded with `None`).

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

`get` raises `KeyError` when any segment is missing, or returns the default
you pass. Unlike in pydash the default is opt-in (an explicit `None` is a real
default), which keeps typed reads exact instead of widening them to `T | None`.
`has` and `has_all` test whether the path exists (a `None` value counts as
present):

```python
import pytest
from immutables import Map

from triefocals import get, has, has_all

m = Map(a=Map(b=None), xs=(10, 20))
assert get(m, "xs[1]") == 20
with pytest.raises(KeyError):
    get(m, "a.c")
assert get(m, "a.c", "none here") == "none here"
assert get(m, "a.c", None) is None
assert get(m, "a.b", "default") is None  # present, and None
assert has(m, "a.b")
assert not has(m, "a.c.d")
assert has_all(m, ["xs", 0])
```

`update` calls a function on the current value. On a missing path it raises
`KeyError`, unless you pass `default=`, which the function then receives; so
the function always sees a real value, never `None` for "missing". To write a
constant, use `set_`:

```python
from immutables import Map

from triefocals import update

counts = update(Map(), "count", lambda n: n + 1, default=0)
assert counts == Map(count=1)
assert update(counts, "count", lambda n: n + 1) == Map(count=2)
```

`unset` returns the new object (pydash returns a `bool`). A missing path returns
the original object unchanged.

```python
from immutables import Map

from triefocals import unset

m = Map(a=Map(b=1, c=2))
assert unset(m, "a.b") == Map(a=Map(c=2))
assert unset(m, "a.zzz") is m
```

### Write semantics

- Nothing is ever mutated. `dict` and `list` are copied on write; `Map`,
  `tuple` and frozen dataclasses are rebuilt (dataclasses via
  `copy.replace`).
- Writing the value that is already there returns the same object (`is`).
- Every write keeps the static type of its input under `mypy --strict`.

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

### Differences from pydash

Paths parse exactly as in pydash (pydash's own parser is used). What a call
*does* differs in a few small, deliberate ways, checked against pydash 8.1.0:

| | pydash | triefocals |
|---|---|---|
| 1. Mutation | `set_`, `update`, `unset` mutate `obj` in place and return it | Return a new object; `dict`/`list` copied on write, `Map`/`tuple` rebuilt, untouched parts shared; a write that changes nothing returns `obj` itself |
| 2. Created intermediates | `dict` for a key, `list` for `[i]` | `Map()` for a key, `tuple` padded with `None` for `[i]` |
| 3. Immutable containers on the path | `tuple`, namedtuple, frozen dataclass raise `AttributeError` | Written through: `tuple` rebuilt, namedtuple `_replace`, `copy.replace` for dataclasses and anything with `__replace__`; `str`/`bytes` raise `TypeError` |
| 4. Existing `None` intermediate | `set_`/`update` silently do nothing | Replaced like a missing one |
| 5. `"a.0"` on an existing int key `0` | `set_` adds a second key `'0'`; `unset` does nothing | Writes and removes go to key `0`, the slot the read hit |
| 6. `unset` result | `bool` | The new object; `obj` itself if the path is missing; `TypeError` for a field that can't be removed |
| 7. `set_(obj, [], v)` | Writes `v` under a `None` key | Returns `v` |
| 8. Missing values | `get` returns `None`; `update` calls the updater with `None`; a non-callable updater is written as a constant | `get` raises `KeyError` unless you pass a default; `update` raises `KeyError` unless you pass `default=`; the updater must be callable (use `set_` for constants) |
| 9. Integer `Map` keys | `[3]` makes a `list` | `[3]` is always an index, so it makes a `tuple`; spell an int key with a lens, `at().key(3)` |
| 10. Method spelling | n/a | `import triefocals.patch` adds `get_path`, `has_path`, `set_path`, `update_path`, `unset_path` to `Map` |

Rows 4 and 8 are about typing. Reads already treat a `None` intermediate as
missing, and the typed way to say "absent" is an `X | None` field, which mypy
can't tell apart from a missing one; so writes treat them alike too, instead of
creating through one and silently dropping the other. An opt-in default keeps
`get` typed as the focus type `A` rather than `A | None`, and lets an updater
rely on getting an `A`, never `None` for "missing".

Row 10: mypy can't see methods patched onto a C type, so `m.set_path(...)` is an
`attr-defined` error under type checking; typed code calls `set_(m, ...)`.
There is no `has_all_path`, since on a raw path `has_all` equals `has`.

Rows 1–3: never mutate, persistent intermediates, immutable containers.

```python
from collections import namedtuple
from dataclasses import dataclass

import pytest
from immutables import Map

from triefocals import set_

d = {"a": {"b": 1}, "xs": [1]}
d2 = set_(d, "a.b", 2)
assert d == {"a": {"b": 1}, "xs": [1]}  # pydash would have changed d
assert d2["xs"] is d["xs"]  # untouched parts are shared
assert set_(d, "a.b", 1) is d  # nothing changed

assert set_(Map(), "x.y[1]", "hi") == Map(x=Map(y=(None, "hi")))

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

Rows 4–7: `None` intermediates, int-key slots, `unset`, the empty path.

```python
from dataclasses import dataclass

import pytest
from immutables import Map

from triefocals import set_, unset, update

assert set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))
assert update(Map(a=None), "a.b", lambda n: n + 1, default=0) == Map(a=Map(b=1))

m = Map(a=Map({0: "x"}))
assert set_(m, "a.0", "y") == Map(a=Map({0: "y"}))
assert unset(m, "a.0") == Map(a=Map())

m = Map(a=Map(b=1, c=2))
assert unset(m, "a.b") == Map(a=Map(c=2))
assert unset(m, "a.zzz") is m


@dataclass(frozen=True)
class Box:
    w: int


with pytest.raises(TypeError):
    unset(Map(a=Box(1)), "a.w")

assert set_(Map(a=1), [], 2) == 2
```

Rows 8–9: missing values and integer keys.

```python
import pytest
from immutables import Map

from triefocals import get, set_, update

with pytest.raises(KeyError):
    get(Map(), "a")
assert get(Map(), "a", None) is None

with pytest.raises(KeyError):
    update(Map(), "n", lambda n: n + 1)
assert update(Map(), "n", lambda n: n + 1, default=0) == Map(n=1)
with pytest.raises(TypeError):
    update(Map(n=1), "n", 5)

assert set_(Map(), "a[3]", 1) == Map(a=(None, None, None, 1))
assert set_(Map(), ["a", 3], 1) == Map(a=(None, None, None, 1))
```

Row 10: the `Map` methods.

```python
import triefocals.patch  # noqa: F401  (installs the methods)
from immutables import Map

m = Map(a=Map(b=1))
assert m.set_path("a.b", 2) == Map(a=Map(b=2))  # type: ignore[attr-defined]
assert m.unset_path("a.b") == Map(a=Map())  # type: ignore[attr-defined]
assert m.get_path("a.b") == 1  # type: ignore[attr-defined]
assert not hasattr(m, "has_all_path")
```

## License

GPL-3.0-or-later.
