# Integrations

triefocals meets two neighbors where you already use them. It reads and
writes pydantic models, it lets pydantic validate a `Map` field the way it
validates a `dict`, and it can add its path functions to `immutables.Map` as
methods. After this page you will be able to use all three, and you will know
what each one changes for the whole program. It assumes
[Paths](02-paths.md).

## Reading and writing pydantic models

A pydantic model is a *record*, a value with named fields, so triefocals reads
and writes it as it does a frozen dataclass. A typed lens steps into it with
`.field`, and a raw path such as `"counts.apples"` reaches through the model
and the `Map` in one go. A write goes through `copy.replace`, so it returns a
new model and leaves the old one unchanged. [Lenses](03-lenses.md) has the
rest about typed lenses.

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

Four rules for writes:

- A write through a missing level creates a model when the declared type is
  a model whose fields all have defaults, as for any record; see
  [What a write creates](03-lenses.md#what-a-write-creates). Below a model,
  the declared type of each level comes from the model's field annotations,
  read the same way as a dataclass's: in the example below, `Stats()` is
  created because the `stats` field is annotated `Map[str, Stats]`.
- A write to a name that is not a field of the model is a `TypeError`, unless
  the model is configured with `extra="allow"`. Then the value becomes one of
  its extra fields.
- pydantic does not validate what a write stores. `copy.replace` builds the
  new model without validating it, even under `validate_assignment=True`, so a
  raw path can put a `dict` where `Map[str, Stats]` is declared. A typed lens
  lets mypy catch the wrong type before the program runs. To check when it
  runs, validate the result yourself.
- A removal follows the removal rule of every record, by the model's field
  annotations. `unset` on a field whose type admits `None`, such as
  `Address | None`, writes `None` there. On a field typed `Address` or `str` it
  raises `TypeError`, since the model would no longer be a value of its class.
  The second block below shows both, and
  [Removing](02-paths.md#removing-unset-and-pop) has the whole rule.

```python
import pytest
from immutables import Map
from pydantic import BaseModel, ConfigDict, ValidationError

from triefocals import at, set_


class Stats(BaseModel):
    hits: Map[str, int] = Map()


class Inventory(BaseModel):
    stats: Map[str, Stats] = Map()


home = (at[Inventory].field(lambda i: i.stats) / "bob").field(lambda s: s.hits) / "home"
assert home.set(Inventory(), 1) == Inventory(stats=Map(bob=Stats(hits=Map(home=1))))  # Stats() created

with pytest.raises(TypeError):
    set_(Inventory(), "stock", 1)  # Inventory has no field "stock"


class Notes(BaseModel):
    model_config = ConfigDict(extra="allow")


assert set_(Notes(), "todo", "restock").model_extra == {"todo": "restock"}

unchecked = set_(Inventory(), "stats", {"bob": "?"})  # stored as is
assert unchecked.stats == {"bob": "?"}
with pytest.raises(ValidationError):
    Inventory.model_validate(dict(unchecked))  # validate it yourself
```

A removal, on a model with one optional field and two that are not:

```python
import pytest
from immutables import Map
from pydantic import BaseModel

from triefocals import at, pop, unset


class Address(BaseModel):
    city: str


class Customer(BaseModel):
    name: str
    shipping: Address
    billing: Address | None = None
    tags: Map[str, bool] = Map()


bob = Customer(name="bob", shipping=Address(city="Paris"), billing=Address(city="Lyon"), tags=Map(vip=True))
no_billing = Customer(name="bob", shipping=Address(city="Paris"), tags=Map(vip=True))

assert unset(bob, "billing") == no_billing  # Address | None: None is written
assert at[Customer].field(lambda c: c.billing).unset(bob) == no_billing
assert pop(bob, "billing") == (Address(city="Lyon"), no_billing)

with pytest.raises(TypeError):
    unset(bob, "shipping")  # Address does not admit None
with pytest.raises(TypeError):
    unset(bob, "name")  # neither does str

assert unset(bob, "tags.vip").tags == Map()  # inside the Map, the entry is deleted
```

As with a write, pydantic does not validate the result. The field's default is
not restored either: a removal writes `None`, whatever the default is. An extra
field of an `extra="allow"` model has no annotation, so it refuses too.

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

Two caveats, as for [`triefocals.patch`](#methods-on-map):

- `import triefocals` installs this schema on the `immutables.Map` type
  itself, for the whole process. Without it, pydantic refuses `Map` as a field
  type; with it, every `Map` field anywhere in the program is validated, even
  in modules that never import triefocals.
- It works only on CPython (it writes into the dict of a C type); elsewhere
  `import triefocals` raises `ImportError`.

## Checks with pydantic on a lens: `.check(T)` (planned)

Today the `Map` schema above is the only validation triefocals does through
pydantic. `.check(T)` and `path(p, T)` will add more: each will narrow the
focus of a lens to `T`, and check it with pydantic when the program runs, so
that reading a value of the wrong type raises `pydantic.ValidationError`.
Both are spelled already, and raise `NotImplementedError` for now; see
[Planned](../reference.md#planned).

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

Next: [Custom lenses and the lens laws](08-custom-lenses.md).
