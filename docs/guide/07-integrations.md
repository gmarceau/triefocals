# Integrations

triefocals meets two neighbors where you already use them. It can add its path
functions to `immutables.Map` as methods, and it lets pydantic validate a
`Map` field the way it validates a `dict`. After this page you will be able to
use both, and you will know what each one changes for the whole program. It
assumes [Paths](02-paths.md).

## Methods on `Map`

If you prefer method calls, `import triefocals.patch` once, anywhere in your
program. It is imported for its side effect: it adds `get_path`, `has_path`,
`set_path`, `update_path`, and `unset_path` to the `immutables.Map` type itself,
so every `Map` has them, including ones created before the import. Each method
behaves exactly like the function it names (`m.set_path(p, v)` is
`set_(m, p, v)`). Importing it again does nothing.

```python
import triefocals.patch  # noqa: F401  (installs the methods)
from immutables import Map

m = Map(a=Map(b=1))
assert m.get_path("a.b") == 1  # type: ignore[attr-defined]
assert m.get_path("a.c", default="none here") == "none here"  # type: ignore[attr-defined]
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

## `Map` in pydantic models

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
    Inventory(counts=Map(apples=3), bins=Map(a1=Map(apples="many")))  # type: ignore[arg-type]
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

Next: [Custom lenses and the lens laws](08-custom-lenses.md).
