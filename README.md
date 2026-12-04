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

### Methods on Map

If you prefer method calls, `import triefocals.patch` once, anywhere in your
program. It is imported for its side effect: it adds `get_path`, `has_path`,
`set_path`, `update_path` and `unset_path` to the `immutables.Map` type itself,
so every `Map` has them, including ones created before the import. Each method
behaves exactly like the function it names (`m.set_path(p, v)` is
`set_(m, p, v)`). Importing it again does nothing.

```python
import triefocals.patch  # noqa: F401  (installs the methods)
from immutables import Map

m = Map(a=Map(b=1))
assert m.get_path("a.b") == 1  # type: ignore[attr-defined]
assert m.get_path("a.c", "none here") == "none here"  # type: ignore[attr-defined]
assert m.has_path("a.b")  # type: ignore[attr-defined]
assert m.set_path("a.b", 2) == Map(a=Map(b=2))  # type: ignore[attr-defined]
assert m.set_path("x.y[1]", "hi") == Map(a=Map(b=1), x=Map(y=(None, "hi")))  # type: ignore[attr-defined]
assert m.update_path("a.b", lambda n: n + 1) == Map(a=Map(b=2))  # type: ignore[attr-defined]
assert m.update_path("n", lambda n: n + 1, default=0) == Map(a=Map(b=1), n=1)  # type: ignore[attr-defined]
assert m.unset_path("a.b") == Map(a=Map())  # type: ignore[attr-defined]
assert m == Map(a=Map(b=1))  # unchanged

import importlib

importlib.reload(triefocals.patch)  # importing again is harmless
assert m.get_path("a.b") == 1  # type: ignore[attr-defined]
```

Two caveats:

- It works only on CPython, because it writes into the dict of a C type;
  elsewhere the import raises `ImportError`.
- mypy can't see methods added this way, so `m.set_path(...)` is an
  `attr-defined` error under type checking (hence the `# type: ignore`s
  above). Typed code should call the functions (`set_(m, ...)`) or use lenses.

There is no `has_all_path`: on a single path, `has_all` is the same as `has`.

### Map in pydantic models

Once triefocals is imported, `Map[K, V]` works as a pydantic field type, the
same way `dict[K, V]` does. Keys and values are validated, nested types
(`Map[str, Map[str, int]]`, `Map[str, int] | None`) are validated all the way
down, and errors report where the bad item is. `model_dump` turns a `Map` into
a plain `dict`.

```python
import pytest
from immutables import Map
from pydantic import BaseModel, ValidationError

import triefocals  # noqa: F401  (installs the pydantic schema on Map)


class Inventory(BaseModel):
    counts: Map[str, int]
    bins: Map[str, Map[str, int]] = Map()


inv = Inventory(counts=Map(apples=3), bins=Map(a1=Map(apples=2)))
assert inv.counts == Map(apples=3)
assert inv.model_dump() == {"counts": {"apples": 3}, "bins": {"a1": {"apples": 2}}}

with pytest.raises(ValidationError) as exc:
    Inventory(counts=Map(apples=3), bins=Map(a1=Map(apples="many")))
assert exc.value.errors()[0]["loc"] == ("bins", "a1", "apples")
```

In the default (lax) mode a `dict` is accepted too, including a JSON object,
and becomes a `Map`. Values are coerced as they would be for `dict[K, V]`. In
strict mode the input must already be a `Map`, and its contents are not
coerced. JSON has no `Map`, so a JSON object is still accepted in strict mode.

```python
import pytest
from immutables import Map
from pydantic import BaseModel, ValidationError

import triefocals  # noqa: F401


class Inventory(BaseModel):
    counts: Map[str, int]


inv = Inventory.model_validate({"counts": {"apples": "3"}})
assert isinstance(inv.counts, Map)
assert inv.counts == Map(apples=3)
assert Inventory.model_validate_json('{"counts": {"pears": 1}}').counts == Map(pears=1)
assert Inventory.model_validate_json(inv.model_dump_json()) == inv

assert Inventory.model_validate({"counts": Map(apples=3)}, strict=True).counts == Map(apples=3)
with pytest.raises(ValidationError):
    Inventory.model_validate({"counts": {"apples": 3}}, strict=True)  # a dict, not a Map
with pytest.raises(ValidationError):
    Inventory.model_validate({"counts": Map(apples="3")}, strict=True)  # no coercion
```

Two caveats, as for `triefocals.patch`:

- `import triefocals` installs this schema on the `immutables.Map` type
  itself, for the whole process. Without it, pydantic refuses `Map` as a field
  type; with it, every `Map` field anywhere in the program is validated, even
  in modules that never import triefocals.
- It works only on CPython (it writes into the dict of a C type); elsewhere
  `import triefocals` raises `ImportError`.

### Differences from pydash

Paths parse exactly as in pydash (pydash's own parser is used). What a call
*does* differs in a few small, deliberate ways:

1. Nothing is mutated; writes return a new object that shares untouched parts.
2. Missing intermediates are created as `Map()` and `tuple`, not `dict` and `list`.
3. `tuple`, namedtuple and frozen dataclasses on the path are written through.
4. An existing `None` intermediate is replaced, like a missing one.
5. Writes go to the slot the read hit (`"a.0"` on an int key `0` writes key `0`).
6. `unset` returns the new object, not a `bool`.
7. `set_(obj, [], v)` returns `v`.
8. `get` and `update` raise `KeyError` on a missing path unless you pass a default; updaters must be callable.
9. `[3]` is always an index; spell an int `Map` key with `at().key(3)`.
10. `import triefocals.patch` adds `*_path` methods to `Map`.

See [Differences from pydash](docs/differences-from-pydash.md) for each one,
with the reason and a tested example.

## License

GPL-3.0-or-later.
