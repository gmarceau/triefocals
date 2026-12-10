# Lenses

A raw path is a string or a list, so mypy can't know what it points to:
`get(m, "a.b")` is `Any`. A *lens* is a path stored as a value: it can read
one spot inside a bigger value, and build a new value with that spot changed.
After this page you can build a lens that mypy checks, keep it and reuse it,
and spell one inline with `/` and `//`. It assumes [Paths](02-paths.md).

This is the longest page of the guide, because it holds every rule. On a
first reading, the example below, [The builders](#the-builders),
[Reading and writing](#reading-and-writing-get-set-update-has-and-unset), and
[Inline paths](#inline-paths--and-) are enough. The other sections are there
for the day a write surprises you.

```python
from dataclasses import dataclass

import pytest

from triefocals import at


@dataclass(frozen=True)
class Item:
    name: str
    price: float


@dataclass(frozen=True)
class Cart:
    customer: str
    items: tuple[Item, ...]


cart = Cart("ann", (Item("shoes", 12.50), Item("hat", 20.00)))

customer = at[Cart].field(lambda c: c.customer)  # Lens[Cart, str]
first_price = at[Cart].field(lambda c: c.items[0].price)  # Lens[Cart, float]

assert customer.get(cart) == "ann"
assert first_price.get(cart) == 12.50
on_sale = first_price.set(cart, 10.00)
assert on_sale.items[0] == Item("shoes", 10.00)
assert cart.items[0] == Item("shoes", 12.50)  # unchanged
assert first_price.update(cart, lambda p: p * 2).items[0] == Item("shoes", 25.00)

# first_price.set(cart, "free")
# mypy: Argument 2 to "set" of "Lens" has incompatible type "str"; expected "float"

with pytest.raises(KeyError):
    first_price.get(Cart("bob", ()))  # an empty cart has no first price
```

## Typed lenses

The *focus* of a lens is the spot it points at, and a *typed* lens is one
where mypy knows the type of the focus, so a wrong write is an error before
the program runs. `Lens[S, A]` focuses exactly one value of type `A` inside an
`S`, which is called its *source*. Start one with `at[T]`, which is
`Lens[T, T]`, and narrow the focus with builder methods. Each builder returns a new lens; lenses are immutable,
hashable, and equal when their steps are.

Equality, hashing and `repr` look at the steps only, not at how a step
writes, so two equal lenses may write differently. `path("x[2]")` equals
`at().key("x").index(2)`, but on a missing tuple the raw path pads with
`None` where `.index` raises `IndexError`; and `.attr("x")` equals
`.field(lambda r: r.x)`, but refuses writes.

### The builders

- `.field(lambda x: ...)` focuses what the function reads: attribute access
  and subscripts, recorded once when the lens is built. The focus type is the
  function's return type.
- `.key(k)` focuses a key of a `Map[K, V]` focus, for any hashable `k`, an
  `int` included. `.index(i)` focuses an element of a `tuple[T, ...]` focus.
  Each is typed on its own kind of container only. `.getitem(k)` takes
  either, and so does `/ k`, [below](#inline-paths--and-).
- `.path(p)` takes a raw pydash path. Paths can't be typed statically, so it
  is `Lens[Any, Any]`, and composing one (`/ path(p)`, `.then(at // p)`) gives
  an untyped lens too.
- `.attr(name)` takes an attribute name. It keeps the source type, so reads
  stay typed, but the focus is `Any`. Nothing could check what a write stores
  there, so a write through it raises `TypeError`: write with
  `.field(lambda r: r.x)`.

A *record*, in what follows, is a value with named fields: a dataclass, a
namedtuple, a pydantic model.

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Address:
    city: str
    zip: str


@dataclass(frozen=True)
class User:
    name: str
    addr: Address
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]
    users: Map[str, User] = Map()


bob = User("bob", Address("Paris", "75001"), ("admin",))
inv = Inventory(counts=Map(apples=3), users=Map(bob=bob))

apples = at[Inventory].field(lambda i: i.counts).key("apples")  # Lens[Inventory, int]
assert apples.get(inv) == 3
assert apples.set(inv, 4).counts == Map(apples=4)
assert apples.update(inv, lambda n: n + 1).counts == Map(apples=4)
assert inv.counts == Map(apples=3)  # unchanged

# one .field can record a whole chain of attributes, keys and indexes
city = at[Inventory].field(lambda i: i.users["bob"].addr.city)  # Lens[Inventory, str]
assert city.set(inv, "Lyon").users["bob"].addr == Address("Lyon", "75001")
first_tag = at[User].field(lambda u: u.tags).index(0)  # Lens[User, str]
assert first_tag.get(bob) == "admin"

loose = at[Inventory].path("users.bob.addr.city")  # Lens[Any, Any]: untyped
assert loose.get(inv) == "Paris"
assert loose != city  # they differ on writes through a missing level (below)
```

mypy checks every use: `apples.set(inv, "many")` is an error (`"str"`, expected
`"int"`), and so is `apples.update(inv, lambda n: str(n))`, or passing `apples`
something that isn't an `Inventory`.

### Reading and writing: `get`, `set`, `update`, `has`, and `unset`

The operations behave like the functions on raw paths:

- `get(s)` raises `KeyError` when the focus is missing; `get(s, default=d)`
  returns the default instead. A `None` value is present. `default` is always
  passed by name, never by position, on `get`, `pop`, and `update`.
- `set(s, v)` creates missing levels (`Map()` for a key, a `tuple` for an
  index), and returns `s` itself when `v` is already there.
- `update(s, f)` raises `KeyError` on a missing focus unless you pass
  `default=`, which `f` then receives. Like a pydash callback, `f` is called by
  arity: `f(value)`, `f(value, key)`, or `f(value, key, parent)`.
- `has(s)` tests whether the focus exists. `unset(s)` removes it, and returns
  `s` itself when it is missing. A lens with no steps, such as `at[T]`
  itself, focuses the whole value, and there is nothing to remove it from:
  `unset` is a `TypeError` there, as it is for the raw empty path. `unset` and
  `pop` follow the [removal rule](02-paths.md#removing-unset-and-pop): the
  lens's declared type, the `T` of `at[T]`, decides whether a `dict` or
  `tuple` may lose the entry.

```python
import pytest
from immutables import Map

from triefocals import at

counts = at[Map[str, int]]
pears = counts.key("pears")  # Lens[Map[str, int], int]
m = Map(apples=3)

with pytest.raises(KeyError):
    pears.get(m)
assert pears.get(m, default=0) == 0
assert not pears.has(m)
assert pears.update(m, lambda n: n + 1, default=0) == Map(apples=3, pears=1)
assert pears.update(Map(pears=1), lambda n, key: n + len(key)) == Map(pears=6)
assert pears.set(m, 2) == Map(apples=3, pears=2)
assert counts.key("apples").unset(m) == Map()
assert pears.unset(m) is m
```

### Composing lenses: `then`

A lens into a part can be written once and joined to any lens that reaches
that part. `a.then(b)` (or `a / b`) composes a `Lens[S, A]` with a
`Lens[A, B]` into a `Lens[S, B]`. `at()` is an untyped lens with no steps, a
`Lens[Any, Any]` that focuses the whole value, and `path(p)` is short for
`at().path(p)`.

```python
from dataclasses import dataclass

from triefocals import at, path


@dataclass(frozen=True)
class Address:
    city: str


@dataclass(frozen=True)
class User:
    addr: Address


addr = at[User].field(lambda u: u.addr)  # Lens[User, Address]
city = at[Address].field(lambda a: a.city)  # Lens[Address, str]
user_city = addr.then(city)  # Lens[User, str]
assert user_city.set(User(Address("Paris")), "Lyon") == User(Address("Lyon"))
assert addr / city == user_city
assert path("addr").then(path("city")) == path("addr.city")
assert path("addr.city").get(User(Address("Paris"))) == user_city.get(User(Address("Paris")))
assert at / user_city is user_city  # the identity changes nothing
```

`at / l` is `l` itself, with its types and its declared root. So a chain
folded from `at`, as in `acc = at; acc = acc / l` or
`reduce(truediv, lenses, at)`, is the chain written by hand. `at() / l` is
also `l` at runtime, but mypy types it `Lens[Any, B]`, since `at()` is
`Lens[Any, Any]`.

### A lens where a raw path goes

Every function on raw paths also takes a lens, and agrees with the lens's
method: `get(s, lens)` is `lens.get(s)`, `set_(s, lens, v)` is
`lens.set(s, v)`, and so on, with the same types.

```python
from immutables import Map

from triefocals import at, get, has, set_, unset, update

apples = at[Map[str, int]].key("apples")
m = Map(apples=3)
assert get(m, apples) == 3  # int
assert set_(m, apples, 4) == Map(apples=4)  # Map[str, int]
assert update(m, apples, lambda n: n + 1) == Map(apples=4)
assert has(m, apples)
assert unset(m, apples) == Map()
```

Untyped writes return `Any`. A raw path, as in `set_(m, "a.b", 1)`, can write
anything, and so can `path(...)`, `at[T].path(...)`, and `at[T] // ...`, which
are each a `Lens[Any, Any]`. So the result doesn't claim `m`'s type. `unset`
with a raw path keeps it. For a typed result, spell the path with typed steps:
`/`, `.key`, `.field`, and the like.

### What `.field` may record

`.field` writes attributes with `copy.replace`, so it works on frozen
dataclasses, namedtuples, pydantic models, and anything else with
`__replace__`. An `int` subscript records an index, any other subscript a key.
The function may only read: a call, an operator, a comparison, `len`, `bool`,
`str`, and so on raise `FieldRecordError` as soon as the lens is built.

```python
import pytest

from triefocals import FieldRecordError, at

with pytest.raises(FieldRecordError):
    at[str].field(lambda s: s.upper())  # a call, not an access
with pytest.raises(FieldRecordError):
    at[tuple[int, ...]].field(lambda t: t[0] + 1)  # arithmetic
```

`getattr(q, name)` and `q.__dict__["x"]` do reach the lens as the access
`q.x`, but mypy types them `Any`, so the lens can't vouch for what a write
stores. When the function calls something or touches a dunder, the lens
reads, and a write through it raises `TypeError`, as through `.attr`. Spell
the access `q.x` or `q[k]` to write.

```python
from dataclasses import dataclass

import pytest

from triefocals import at


@dataclass(frozen=True)
class Rec:
    x: int = 0


name = "x"
by_name = at[Rec].field(lambda q: getattr(q, name))  # Lens[Rec, Any]
assert by_name.get(Rec(2)) == 2
with pytest.raises(TypeError):
    by_name.set(Rec(), 1)
with pytest.raises(TypeError):
    at[Rec].attr("x").set(Rec(), 1)  # write with .field(lambda q: q.x)
assert at[Rec].field(lambda q: q.x).set(Rec(), 1) == Rec(1)
```

A write through `.field` may have to create a missing level, a container on
the way to the focus that is not there yet. Under `at[T]` the level is created
as declared, so `r.slots[0]` on a `Map[int, str]` field creates a `Map`.
Without a declared type, a subscript refuses to create the level and raises
`KeyError`, as an attribute does: `m["a"]` could be a `dict`, a `list`, or a
fixed tuple as well as a `Map`. That is the case under `at(v)`, which keeps
only `type(v)`, and below `Any`. To create a `Map` or a `tuple` there, spell
the step `/ k`, `.key(k)`, or `.index(i)`. The next section has the whole
rule.

### What a write creates

A *missing level* is a container on the way to the focus that is not there
yet. What a write creates in its place depends on what the lens knows. In the
example under [The builders](#the-builders), `loose` and `city` read and
write alike, except through a level that is missing or `None`, so the two
lenses aren't equal.

Under `at[T]`, the declared type decides. `at[T]` keeps `T`, and a step
spelled `/`, `.key`, `.index`, or `.field` creates a missing level as
the empty value of its declared type:

- `Map()` for a `Map`;
- `()` for a `tuple[T, ...]`;
- `Rec()` for a record whose fields all have defaults.

A level with no empty value refuses with `KeyError`: a record with a required
field, a fixed `tuple[int, str]`, an `int`. So does a union the next step
can't pick one member of; `Rec | None` picks `Rec`.

A raw path creates what pydash creates: a `Map` for a key, and a `tuple` for
an index, padded with `None`. That is checked against the declared type
first, and a disagreement is a `TypeError`.

Without a declared type, a key step creates a `Map()`, an index step a
`tuple`, and an attribute step or a `.field` subscript refuses with
`KeyError`. That is the case after `at()`, below `Any`, and after
[`Lens.of`](08-custom-lenses.md).

```python
from dataclasses import dataclass, field
from typing import NamedTuple

import pytest
from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Stats:
    hits: Map[str, int] = field(default_factory=Map)


class Point(NamedTuple):
    x: int
    y: int


hits = (at[Map[str, Stats]] / "bob").field(lambda s: s.hits) / "home"
assert hits.set(Map(), 1) == Map(bob=Stats(Map(home=1)))  # Stats() created
x = (at[Map[str, Point]] / "p").field(lambda p: p.x)
with pytest.raises(KeyError):
    x.set(Map(), 1)  # Point has no defaults: nothing to create
with pytest.raises(TypeError):
    (at[Map[str, Stats]] // "bob.hits").set(Map(), Map())  # the raw path creates a Map, not a Stats
```

A typed index never pads with `None`: `.index(i)` replaces at `i < len`,
appends at `i == len`, and raises `IndexError` further. Raw paths pad, as
pydash does.

```python
import pytest
from immutables import Map

from triefocals import at, set_

xs = at[Map[str, tuple[int, ...]]] / "xs"
assert xs.index(0).set(Map(), 7) == Map(xs=(7,))
with pytest.raises(IndexError):
    xs.index(2).set(Map(xs=(7,)), 9)
assert set_(Map(xs=(7,)), "xs[2]", 9) == Map(xs=(7, None, 9))
```

### Stepping into a fixed tuple

For a fixed tuple such as `tuple[int, str]`, step in with
`.field(lambda t: t[i])`, which types each slot on its own. `.index(i)`,
`/ i`, and `.getitem(i)` need a `tuple[T, ...]`, of any length and one
element type, or a one-element `tuple[T]`: its elements share one type.

What happens when you use one of those three on a fixed tuple depends on its
length. On a fixed tuple of length 2 to 8 those steps return
`UseFieldForAFixedTuple`, which has no methods, so mypy flags the
`.get`/`.set` after them. On a longer one mypy can't tell, and a write through
them raises `TypeError` whenever the tuple's declared type is known (`at[T]`,
a record field). The one case neither catches is `at(t)` on a fixed tuple
longer than 8, since `at(v)` only knows the bare class `tuple`.

## Inline paths: `/` and `//`

Two operators spell paths inline.

`/` is the typed one. With a lens on the right it composes: `a / b` is
`a.then(b)`. With anything else it steps into one exact item: `a / k` is
`a.getitem(k)`. That key is never parsed, so `a / "x.y"`, `a / "[0]"`, and
`a / 3` are each a single literal key. mypy checks the key against the focus:
a `K` for a `Map[K, V]` focus, an `int` for a `tuple[E, ...]` focus.

`//` is the untyped one: `a // "x.y[0]"` is `a.path("x.y[0]")`, a raw pydash
path. The result is a `Lens[Any, Any]`, so writes through it return `Any`.

A key that is itself a lens isn't supported, because a lens after `/` always
composes. And `//` takes only a raw path (`str`, `int`, or `list`), so a tuple
is a `TypeError`.

`at` takes both operators as shorthand for `at()`: `at / k` is `at().getitem(k)`
and `at // p` is `at().path(p)`. `at[T]` is the typed root to start a chain
from, and `at()` is the untyped one. `at(v)` binds a value instead; see
[Updating a value where it lives](04-focus.md).

```python
import pytest
from immutables import Map

from triefocals import at, path

m = Map({"a.b": 1, "a": Map(b=2)})
assert (at / "a.b").get(m) == 1  # one literal key
assert (at // "a.b").get(m) == 2  # a raw path
assert at / "a" / "b" == at // "a.b" == path("a.b")

slots = at[Map[str, Map[int, str]]]  # the typed root
slot = slots / "bob" / 3  # Lens[Map[str, Map[int, str]], str]
assert slot.set(Map(), "x") == Map(bob=Map({3: "x"}))  # 3 is a Map key
assert (at / "bob" // "[0]").set(Map(), "x") == Map(bob=("x",))  # [0] is an index

with pytest.raises(TypeError):
    (slots / "bob" // "[0]").set(Map(), "x")  # a tuple where Map[int, str] is declared
with pytest.raises(TypeError):
    at // ("a", "b")  # type: ignore[operator]
```

mypy rejects `slots / 3` (the root's keys are `str`). After `//` the focus is
`Any`, so `/` there takes any key.

### When to write `.key(k)` instead of `/ k`

`.key(k)` and `/ k` read the same. They differ only on a write through a
missing level when no declared type says what that level is: `at(v)` on a
`Map`, `at()`, below `Any`. There, the name is the creation hint. `.key(k)`
says "a `Map`" and creates `Map()`; `.index(i)` says "a tuple" and creates
`()`. `/ k` and `.getitem(k)` don't say, so they create `Map()` for a
non-`int` key and raise `KeyError` for an `int` key, which could be either.
Pick the name to say what to create, as `.field` and a raw path do for
records. Under `at[T]` the declared type always decides, whatever the name.

```python
import pytest
from immutables import Map

from triefocals import at

m: Map[str, Map[int, str]] = Map()
t: Map[str, tuple[str, ...]] = Map()
assert (at(m) / "a").key(0).set("x") == Map(a=Map({0: "x"}))
assert (at(t) / "a").index(0).set("x") == Map(a=("x",))
with pytest.raises(KeyError):
    (at(m) / "a" / 0).set("x")  # a Map[int, str] or a tuple? use .key or .index
assert (at[Map[str, Map[int, str]]] / "a" / 0).set(m, "x") == Map(a=Map({0: "x"}))
```

### Stepping into a record

The typed spelling for a record is `.field(lambda u: u.addr)`. `/` takes a
lens or one item key, never an attribute name or a lambda, so on a record
focus `at[User] / "addr"` is a mypy error. There are two reasons. Python
typing has no `keyof`, so mypy can't check a string against a class's
attributes. And a lambda after `/` would make a callable `Map` key
(`at[Map[type, str]] / int`) look like a field function.

At runtime an untyped `at() / "addr"` (or `at // "addr"`) still reads and
writes the attribute, since one step serves both keys and attributes. Through
a missing record level, `.field` creates the record from its
declared type or raise `KeyError`, as in
[What a write creates](#what-a-write-creates).

```python
from dataclasses import dataclass

from triefocals import at


@dataclass(frozen=True)
class User:
    name: str


name = at[User].field(lambda u: u.name)  # Lens[User, str]; at[User] / "name" won't type
assert (at / "name").get(User("bob")) == name.get(User("bob")) == "bob"
assert (at / "name").set(User("bob"), "al") == name.set(User("bob"), "al") == User("al")
```

Next: [Updating a value where it lives](04-focus.md).
