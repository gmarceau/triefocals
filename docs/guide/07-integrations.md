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

You can get and set inside a model as well. A pydantic model is a *record*, a
value with named fields, so a typed lens steps into it with `.field`, and a
raw path such as `"counts.apples"` reaches through the model and the `Map` in
one go. A write goes through `copy.replace`, so it returns a new model and
leaves the old one unchanged. [Lenses](03-lenses.md) has the rest about typed
lenses.

```python
from immutables import Map
from pydantic import BaseModel

from triefocals import at, get, set_, update


class Inventory(BaseModel):
    counts: Map[str, int]


inv = Inventory(counts=Map(apples=3))

pears = at[Inventory].field(lambda i: i.counts).key("pears")  # Lens[Inventory, int]
assert pears.get(inv, default=0) == 0
stocked = pears.set(inv, 5)  # a new Inventory
assert stocked == Inventory(counts=Map(apples=3, pears=5))
assert inv == Inventory(counts=Map(apples=3))  # unchanged

assert get(stocked, "counts.pears") == 5
assert set_(inv, "counts.apples", 4) == Inventory(counts=Map(apples=4))
assert update(inv, "counts.apples", lambda n: n + 1).counts == Map(apples=4)
```

### pydantic's lax mode: what a `Map` field accepts by default

Lax and strict are pydantic's two validation modes, described in its
[strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/)
documentation. They are not settings of triefocals, which has no modes of its
own here: it only tells pydantic what a `Map` field means in each one. You
choose the mode through pydantic, as you would for any other field.

*Lax* mode is pydantic's default, and it is the forgiving one: when an input is not of the declared type but can be
converted to it without loss, pydantic converts it. That is why the string
`"3"` is accepted for an `int` field, and comes out as `3`.

A `Map[K, V]` field in pydantic's lax mode accepts two kinds of input:

- a `Map`, which is the declared type;
- a `dict`, which is converted to a `Map`.

Either way, each key is then validated as a `K` and each value as a `V`, in
lax mode too. So the values are converted exactly as they would be for a
`dict[K, V]` field: `"3"` becomes `3`, and `"many"` is an error.

```python
import pytest
from immutables import Map
from pydantic import BaseModel, ValidationError

import triefocals  # noqa: F401


class Inventory(BaseModel):
    counts: Map[str, int]


from_map = Inventory.model_validate({"counts": Map(apples=3)})
from_dict = Inventory.model_validate({"counts": {"apples": 3}})
assert isinstance(from_dict.counts, Map)  # the dict became a Map
assert from_dict == from_map

# The values are converted too, in a dict and in a Map alike.
assert Inventory.model_validate({"counts": {"apples": "3"}}).counts == Map(apples=3)
assert Inventory.model_validate({"counts": Map(apples="3")}).counts == Map(apples=3)

with pytest.raises(ValidationError):
    Inventory.model_validate({"counts": {"apples": "many"}})  # not an int at all
```

### pydantic's strict mode: the input must already be right

pydantic's *strict* mode converts nothing. An input must already be of the declared type,
or validation fails. You ask pydantic for it on one call, with `strict=True`,
or for a whole model, with `model_config = ConfigDict(strict=True)`. Both are
pydantic's own switches.

For a `Map[K, V]` field, strict mode means two things:

- The input must already be a `Map`. A `dict` is refused, although it holds
  the same entries.
- Its keys and values are validated in strict mode too. So `"3"` is refused
  for an `int` value, where lax mode would have converted it.

```python
import pytest
from immutables import Map
from pydantic import BaseModel, ConfigDict, ValidationError

import triefocals  # noqa: F401


class Inventory(BaseModel):
    counts: Map[str, int]


ok = Inventory.model_validate({"counts": Map(apples=3)}, strict=True)
assert ok.counts == Map(apples=3)

with pytest.raises(ValidationError):
    Inventory.model_validate({"counts": {"apples": 3}}, strict=True)  # a dict, not a Map
with pytest.raises(ValidationError):
    Inventory.model_validate({"counts": Map(apples="3")}, strict=True)  # "3" is not an int


class StrictInventory(BaseModel):  # strict on every validation
    model_config = ConfigDict(strict=True)
    counts: Map[str, int]


assert StrictInventory(counts=Map(apples=3)).counts == Map(apples=3)
with pytest.raises(ValidationError):
    StrictInventory(counts={"apples": 3})  # type: ignore[arg-type]
```

### JSON, in either pydantic mode

JSON is the one place where pydantic's strict mode can't insist on a `Map`. JSON has
objects, arrays, strings, numbers, booleans, and null, and nothing else: no
text can say "this is a `Map`". So a JSON object is the only way to write a
`Map` field in JSON, and it is accepted in both modes. pydantic does the same
for the other Python types that JSON lacks, such as `tuple` and `set`.

What strict mode still refuses in JSON is a value of the wrong JSON type. The
JSON string `"3"` is not a JSON number, so it is an error for an `int` value
in strict mode, and it is converted in lax mode.

```python
import pytest
from immutables import Map
from pydantic import BaseModel, ValidationError

import triefocals  # noqa: F401


class Inventory(BaseModel):
    counts: Map[str, int]


text = '{"counts": {"pears": 1}}'
assert Inventory.model_validate_json(text).counts == Map(pears=1)
assert Inventory.model_validate_json(text, strict=True).counts == Map(pears=1)

quoted = '{"counts": {"pears": "1"}}'  # a JSON string where a number goes
assert Inventory.model_validate_json(quoted).counts == Map(pears=1)  # lax: converted
with pytest.raises(ValidationError):
    Inventory.model_validate_json(quoted, strict=True)
```

### Dumping a model and reading it back

`model_dump` and `model_dump_json` write a `Map` as a plain `dict` and as a
JSON object. Reading either one back gives an equal model, with one exception
that follows from the rules above: the `dict` from `model_dump` is not a
`Map`, so strict mode refuses it. The JSON text comes back in both modes.

```python
import pytest
from immutables import Map
from pydantic import BaseModel, ValidationError

import triefocals  # noqa: F401


class Inventory(BaseModel):
    counts: Map[str, int]


inv = Inventory(counts=Map(apples=3))
assert inv.model_dump() == {"counts": {"apples": 3}}
assert inv.model_dump_json() == '{"counts":{"apples":3}}'

assert Inventory.model_validate(inv.model_dump()) == inv
assert Inventory.model_validate_json(inv.model_dump_json()) == inv
assert Inventory.model_validate_json(inv.model_dump_json(), strict=True) == inv
with pytest.raises(ValidationError):
    Inventory.model_validate(inv.model_dump(), strict=True)  # a dict, not a Map
```

In short:

| Input | pydantic's lax mode | pydantic's strict mode |
| --- | --- | --- |
| a `Map` | accepted, contents converted | accepted, contents must already fit |
| a `dict` | converted to a `Map`, contents converted | refused |
| a JSON object | becomes a `Map`, contents converted | becomes a `Map`, contents must already fit |

### What the import changes

Two caveats, as for `triefocals.patch`:

- `import triefocals` installs this schema on the `immutables.Map` type
  itself, for the whole process. Without it, pydantic refuses `Map` as a field
  type; with it, every `Map` field anywhere in the program is validated, even
  in modules that never import triefocals.
- It works only on CPython (it writes into the dict of a C type); elsewhere
  `import triefocals` raises `ImportError`.

Next: [Custom lenses and the lens laws](08-custom-lenses.md).
