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

- An existing `None` intermediate is written through: `set_(Map(a=None),
  "a.b", 1)` replaces the `None` with `Map(b=1)`.
- Integer `Map` keys can't be spelled in a path: `[3]` (or `3` in a list
  path) is always a sequence index, so a missing parent becomes a tuple. A
  path step for integer keys is planned.

```python
from immutables import Map

from triefocals import set_

assert set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))
assert set_(Map(), "a[3]", 1) == Map(a=(None, None, None, 1))
```

## License

GPL-3.0-or-later.
