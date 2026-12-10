# Paths

This page covers the functions that take a path: `get`, `has`, `set_`,
`update`, `unset`, and `pop`. Each one reads, writes, or removes a value deep
inside nested data in one call, and by the end of the page you can say what
each call returns and when it raises. Its last section,
[A path written as code](#a-path-written-as-code-field), shows `.field`,
which takes a path as a function so that mypy can check it. It assumes [Persistent data](01-persistent-data.md), and that
you have met pydash's `get` and `set_`.

A *raw path* is a pydash path: a string such as
`"items[0].price"`, or a list of keys such as `["items", 0, "price"]`. And
every write here is *persistent* (functional-style): `set_`, `update`,
`unset`, and `pop` leave the value you give them as it was, and return a new
one.

```python
from triefocals import get, has, pop, set_, unset, update

cart = {
    "customer": "jamal",
    "items": [
        {"name": "jazz club for two", "price": 38.00},
        {"name": "ferry to the island", "price": 24.00},
    ],
}

assert get(cart, "items[1].name") == "ferry to the island"
assert has(cart, "items[0].price")
assert not has(cart, "coupon")

on_sale = set_(cart, "items[0].price", 30.00)
assert on_sale["items"][0] == {"name": "jazz club for two", "price": 30.00}
assert cart["items"][0] == {"name": "jazz club for two", "price": 38.00}  # unchanged

doubled = update(cart, ["items", 1, "price"], lambda price: price * 2)
assert doubled["items"][1] == {"name": "ferry to the island", "price": 48.00}

ferry, rest = pop(cart, "items[1]")
assert ferry == {"name": "ferry to the island", "price": 24.00}
assert rest["items"] == [{"name": "jazz club for two", "price": 38.00}]
assert unset(cart, "items[1]") == rest
```

## Reading, writing, and removing at a path

Each function takes the value first and the path second.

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

On a raw path and on a lens, `has_all` gives the same answer as `has`. It is
there for traversals, which focus on many spots at once and are
[planned](../reference.md#planned): on a traversal, `has` will ask whether at
least one of the spots exists, and `has_all` whether every one does.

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

`unset` removes the entry at a path and returns the new value, where pydash
returns a `bool`. A missing path returns the value you passed in. `pop` is
`get` and `unset` in one walk: it returns the removed value and the new value,
as a pair, and raises `KeyError` on a missing path unless you pass a default.

```python
from immutables import Map

from triefocals import pop, unset

cart = Map(coupon="SPRING", items=["cooking class", "karaoke room"])
assert unset(cart, "coupon") == Map(items=["cooking class", "karaoke room"])
assert unset(cart, "items[0]") == Map(coupon="SPRING", items=["karaoke room"])
assert unset(cart, "gift") is cart

value, rest = pop(cart, "coupon")
assert (value, rest) == ("SPRING", Map(items=["cooking class", "karaoke room"]))
assert pop(cart, "gift", default=None) == (None, cart)
```

In a `Map` or a `list`, that is all there is to know. The rest of this section
is about removing from anything else: a `dict`, a `tuple`, or a *record*, which
is a value with named fields (a dataclass, a namedtuple, a pydantic model).
There, triefocals sometimes refuses, and sometimes writes `None` instead. The
same rule governs `unset`, `pop`, [`omit`](05-merge-omit.md#omit-and-omit_by),
and the `unset` and `pop` methods of a lens.

#### Why a removal can be refused

triefocals removes an entry only where it can guarantee that the removal is
*sound*: the result is still a value its type admits, so the static type never
disagrees with the value. Three removals that would break that:

- a `TypedDict` that loses a required key;
- a `tuple[int, str]` left with one slot;
- a dataclass that loses a field.

After any of them, mypy still believes the old type. The code that reads the
entry then fails at runtime, far from the removal, in a program mypy passed.
That is why, where triefocals cannot guarantee a sound result, it raises
`TypeError`, at the removal.

It decides by type, before it looks at the data. A container that refuses
raises even when the key is absent, and so does `pop` with a default. You find
out the first time the line runs, not the first time the key happens to be
there.

A removal has three possible outcomes, and the type of the container that
holds the entry picks one:

| The entry is in | A removal |
| --- | --- |
| a `Map` or a `list` | deletes it |
| a container declared as a mapping that is not a `TypedDict`: `dict[K, V]`, `Mapping[K, V]`, `Map[K, V]` | deletes it |
| a container declared as a sequence of any length with one element type: `tuple[T, ...]`, `Sequence[T]`, `list[T]` | deletes it |
| a record field or a fixed tuple slot whose declared type admits `None` | writes `None` there |
| any other record field or fixed tuple slot | raises `TypeError` |
| a `TypedDict`, whatever the key | raises `TypeError` |
| a `dict` or a `tuple` with no declared type | raises `TypeError` |
| a value with no entries, such as an `int` or a `str` | raises `TypeError` |

A *fixed tuple* is one such as `tuple[int, str]`: a set length, and a type for
each slot.

#### Where the type comes from

The table speaks of declared types. triefocals looks for one in three places.

1. **The container's own class.** A `Map` or a `list` allows removal, whatever
   type is declared for it. triefocals checks the class of the value in hand,
   so there is nothing for you to declare.
2. **A declared type, walked down the path.** `at[T]` declares the type of the
   whole value, and [Lenses](03-lenses.md) introduces it. triefocals walks `T`
   down the steps of the path, and what it arrives at is the declared type of
   the container that holds the entry. Under
   `at[Map[str, dict[str, int]]] // "mei.apples"`, the container that holds
   `apples` is declared `dict[str, int]`, so the removal deletes. The `//`
   there appends a raw path to a lens, and
   [Lenses, "Inline paths"](03-lenses.md#inline-paths--and-) teaches it. The
   walk goes through a record by its field annotations.
3. **A record's own field annotations.** A dataclass, a namedtuple, or a
   pydantic model carries the type of each field on its class. Because
   triefocals reads them from the class of the record in hand, a field is
   judged the same way under every kind of path, a raw path included.

A raw path declares nothing. Neither does `at(v)`, which attaches a path to
the value `v` ([Focus](04-focus.md) has the details): it knows `type(v)` and
no more. When `v` is a `dict`, `type(v)` is `dict`, which says nothing about
the entries. When `v` is a record, `type(v)` is the record's class, and its
annotations are a declared type from which the walk of the second place can
start.

That leaves the case with no usable type: a `dict` or a `tuple` that nothing
declares. It may be a `TypedDict` or a fixed tuple, triefocals cannot tell, and
so it refuses. A raw path never removes from a `dict` or a `tuple`.

```python
from dataclasses import dataclass

import pytest
from immutables import Map

from triefocals import at, unset


@dataclass(frozen=True)
class Order:
    prices: dict[str, float]


order = Order(prices={"ferry": 24.00, "kayaks": 30.00})
without_kayaks = Order(prices={"ferry": 24.00})

with pytest.raises(TypeError):
    unset(order, "prices.kayaks")  # a raw path: nothing declares the dict
assert unset(order, at[Order] // "prices.kayaks") == without_kayaks  # Order.prices is dict[str, float]
assert (at(order) // "prices.kayaks").unset() == without_kayaks  # type(order) is Order

orders = Map(saturday=order)
with pytest.raises(TypeError):
    (at(orders) // "saturday.prices.kayaks").unset()  # type(orders) is a bare Map
assert unset(orders, at[Map[str, Order]] // "saturday.prices.kayaks") == Map(saturday=without_kayaks)
```

When a level on the way is missing, there is nothing to remove, and you get
back the value you passed in. The one exception is a missing level whose
declared type refuses: that still raises, since the decision is made by type.

#### `None` where an entry cannot vanish

A record and a fixed tuple have a fixed shape: a field or a slot is always
there. It can still be empty, when its type says so. For a record field or a
fixed tuple slot whose declared type admits `None`, a removal writes `None`
there and keeps the shape.

A declared type *admits `None`* when it is `Any`, `object`, `None`, or a union
holding one of them, such as `int | None`. triefocals looks through type
aliases, `Annotated`, and `NewType` to find out.

Note the first two. A field typed `Any` or `object` admits `None`, because
`None` is a value of both types. On such a field `unset` writes `None`; it
does not refuse. If you want the refusal, give the field a narrower type.

These types do not admit `None`, and refuse: a `TypeVar`, a string
annotation that cannot be resolved, and a `Literal` that does not list `None`.

```python
from dataclasses import dataclass
from typing import Any

import pytest

from triefocals import at, pop, unset


@dataclass(frozen=True)
class Item:
    name: str
    discount: float | None = None
    note: Any = ""
    source: object = "web"


concert = Item("concert", discount=0.1, note="for Mei")

assert unset(concert, "discount") == Item("concert", None, "for Mei")
assert unset(concert, "note") == Item("concert", 0.1, None)  # Any admits None
assert unset(concert, "source") == Item("concert", 0.1, "for Mei", None)  # so does object
with pytest.raises(TypeError):
    unset(concert, "name")  # str does not admit None

assert pop(concert, "discount") == (0.1, Item("concert", None, "for Mei"))
assert unset(Item("concert"), "discount") == Item("concert")  # already None

slot = at[tuple[str, float | None]].field(lambda t: t[1])
assert slot.unset(("concert", 0.1)) == ("concert", None)
```

The details:

- A record field is judged by the annotations of its class, so this works
  under a raw path and `at(v)` too. A fixed tuple slot is judged by its
  declared type, and needs one, as in `at[tuple[str, float | None]]`.
- `pop` returns the old value, and the new value with `None` in its place.
- A field or slot that already holds `None` gives you back the value you
  passed in.
- The field's default is not restored: `note` above becomes `None`, not `""`.
- A name the record does not have still raises `TypeError`.
- A `TypedDict` key raises even when it is `NotRequired`. For entries that
  come and go, use a `Map`.

#### Two refusals you are likely to meet

**A key of a plain `dict`.** This is the one a pydash user meets first.
`pydash.unset(d, "a")` deletes the key. triefocals raises, since nothing says
whether `d` is a `dict[str, float]` that may lose a key or a `TypedDict` that
may not. There are two fixes. Say what the `dict` is, with `at[T] // path` in
place of the raw path. Or keep the data in a `Map`, which always allows
removal, and is where persistent data is at its best.

```python
import pytest
from immutables import Map

from triefocals import at, unset

prices = {"theatre": 32.00, "dinner": 85.00}

with pytest.raises(TypeError):
    unset(prices, "dinner")  # pydash: deletes "dinner"
with pytest.raises(TypeError):
    unset(prices, "zoo")  # the same, though "zoo" is absent

assert unset(prices, at[dict[str, float]] // "dinner") == {"theatre": 32.00}  # say what it is
assert unset(Map(prices), "dinner") == Map(theatre=32.00)  # or use a Map
assert prices == {"theatre": 32.00, "dinner": 85.00}  # unchanged
```

**A record field that is not optional.** `unset` on a field typed
`Address | None` writes `None`. The same call on a field typed `Address`
raises, and so it does for a `str` or an `int` field. The record is not at
fault and neither is the path: the annotation says a `Customer` always has a
shipping address, and triefocals will not build one without it. If the field
may be empty, say so in its type.

```python
from dataclasses import dataclass

import pytest

from triefocals import unset


@dataclass(frozen=True)
class Address:
    city: str


@dataclass(frozen=True)
class Customer:
    name: str
    shipping: Address
    billing: Address | None = None


ines = Customer("ines", shipping=Address("Porto"), billing=Address("Lisbon"))

assert unset(ines, "billing") == Customer("ines", shipping=Address("Porto"))
with pytest.raises(TypeError) as exc:
    unset(ines, "shipping")  # pydash: returns False, and ines keeps the field
assert "declare it Address | None" in str(exc.value)  # the message names the fix
```

Section 6 of [Differences from pydash](../differences-from-pydash.md#6-unset-returns-the-new-object)
sets each of these beside what pydash does.

## Write semantics

Every write follows these rules.

- Nothing is ever mutated. `dict` and `list` are copied on write. `Map` and
  `tuple` are rebuilt, and so are records: a namedtuple via `_replace`, and a
  dataclass (frozen or not) or anything else with `__replace__` via
  `copy.replace`. A name that isn't a field of the record raises `TypeError`.
- Writing the value that is already there returns the same object (`is`).
- Every typed write keeps the static type of its input under `mypy --strict`.
  A *typed write* is a write through a lens whose types mypy knows, such as
  the one `.field` builds in
  [A path written as code](#a-path-written-as-code-field). Typed writes are
  the subject of the next page, [Lenses](03-lenses.md), and so are the three
  lens spellings in the rules below.
- A raw-path write returns `Any`, and `merge` with sources of another type
  returns `object`. mypy checks a written value against a declared type, and
  a raw path is a string that declares none, so the result doesn't claim the
  input's type. A raw-path write is a write through a raw path, through `//`
  or `.path(p)`, which both append a raw path to a lens, or through a lens
  composed with one, which means joined to it end to end. `unset` keeps the
  type.
- A write through `.attr(name)` raises `TypeError`. `.attr(name)` is the lens
  step into an attribute by name.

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

Give it to a lens instead. A *lens* is a path held as a typeful value, where a
raw path is a string or a list. [The next page](03-lenses.md) is about
lenses; here you need only two spellings. `at / k` steps into the key `k`, and `.key(k)` is the same step as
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
attribute (writes through it raise `TypeError`).
[Lenses, "The builders"](03-lenses.md#the-builders) teaches these steps.
The full token grammar of a raw path is in the [API reference](../api.md),
under `PathLike`.

### A tuple is not a path

The functions on raw paths have to guess what their argument means: a `str` is
parsed into segments, and a `list` is a path of one token per element. A tuple
could mean either thing: `("A", "B")` reads as the path `A.B` just as well as
the single key `("A", "B")`. It is too ambiguous to accept, so `PathLike`
(`str | int | list`) leaves tuples out and mypy rejects
`set_(m, ("A", "B"), 1)`.

Write `["A", "B"]` for the path, and `at / ("A", "B")` for the
key. A list path holding the tuple, `[("A", "B")]`, is the key too. `/`
doesn't have to guess, because it always takes exactly one key, never a path:
a tuple there is a key. `//` takes only raw paths, so it raises `TypeError`
on a tuple. At runtime a bare tuple still reads as one key, for pydash parity,
but typed code cannot rely on that.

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

## A path written as code: `.field`

A raw path reaches into a dataclass as well as it reaches into a `dict`. But
mypy cannot check a string, and a misspelled field name waits
until the program runs. `.field` takes the path as a function instead:
`lambda c: c.items[0].price` is the path `items[0].price`, written as the
Python that reads it. mypy and your editor read that code, so a misspelled
field is an error before the program runs, and the result has a type.

A *record* is a value with named fields, such as the two frozen
dataclasses below. A lens is what
[Raw paths and data keys](#raw-paths-and-data-keys) introduced: a path that is
a value and carries types. And `at[T]` starts a lens on a value of type `T`:
`at[Cart].field(...)` is a path into a `Cart`.

```python
from dataclasses import dataclass

from triefocals import at, get, set_, update


@dataclass(frozen=True)
class Item:
    name: str
    price: float


@dataclass(frozen=True)
class Cart:
    customer: str
    items: tuple[Item, ...]


cart = Cart("tariq", (Item("climbing day pass", 22.00), Item("museum tour", 18.00)))
first_price = at[Cart].field(lambda c: c.items[0].price)  # Lens[Cart, float]

assert get(cart, first_price) == 22.00  # float, where a raw path gives Any
on_sale = set_(cart, first_price, 20.00)  # Cart
assert on_sale.items[0] == Item("climbing day pass", 20.00)
assert cart.items[0] == Item("climbing day pass", 22.00)  # unchanged
assert update(cart, first_price, lambda p: p * 2).items[0] == Item("climbing day pass", 44.00)

# at[Cart].field(lambda c: c.itmes[0].price)
# mypy: "Cart" has no attribute "itmes"; maybe "items"?
```

Every function on this page takes the lens where it takes a raw path. A lens
has methods of its own too, and [Lenses](03-lenses.md) covers them.

### Proxy recording

`.field` does something unusual with your function: it doesn't keep the
function to call it on your data later. It calls the function once, right
away, when the lens is built, and it passes in a stand-in object, a *proxy*,
where the function expects a `Cart`.

The proxy holds no data. Reading an attribute or a subscript from it gives
back another proxy, which remembers one more step. The proxy that the
function returns remembers the whole chain: `.items`, then `[0]`, then
`.price`. That chain of steps is the lens. The technique is called *proxy
recording*, and the steps are said to be *recorded*.

After that the function is dropped. It never sees your data, and a read or a
write through the lens doesn't call it again.

```python
from dataclasses import dataclass

from triefocals import at, get, set_


@dataclass(frozen=True)
class Item:
    name: str
    price: float


@dataclass(frozen=True)
class Cart:
    customer: str
    items: tuple[Item, ...]


calls = {"count": 0}
received: dict[str, object] = {}


def read_first_price(c: Cart) -> float:
    calls["count"] += 1
    received["c"] = c
    return c.items[0].price


first_price = at[Cart].field(read_first_price)
assert calls["count"] == 1  # called once, when the lens was built
assert not isinstance(received["c"], Cart)  # on a proxy, not on a cart

cart = Cart("tariq", (Item("climbing day pass", 22.00),))
assert get(cart, first_price) == 22.00
assert set_(cart, first_price, 20.00) == Cart("tariq", (Item("climbing day pass", 20.00),))
assert calls["count"] == 1  # and never again

# The recorded steps are the lens: the same one, built a step at a time.
by_steps = at[Cart].field(lambda c: c.items).index(0).field(lambda i: i.price)
assert first_price == by_steps
assert repr(first_price) == "at[Cart].attr('items').index(0).attr('price')"
```

### What is recorded

The proxy understands attribute access and subscripts, and each one becomes
a step of the lens:

- `x.name` is an attribute step. A write through it uses `copy.replace`, so
  it works on frozen dataclasses, namedtuples, pydantic models, and anything
  else with `__replace__`.
- `x[k]` with an `int` is an index step, the one `.index(k)` makes. A `bool`
  doesn't count as an `int` here.
- `x[k]` with any other hashable `k` is a key step, the one `.key(k)` makes.

The subscript is an ordinary Python value, read while the function runs: a
variable there is read once, when the lens is built, and changing it later
doesn't move the lens.

A function that returns its argument, `lambda c: c`, records no steps, and
`.field` gives back the same lens.

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Cart:
    items: tuple[str, ...]
    notes: Map[str, str]


items = at[Cart].field(lambda c: c.items)
notes = at[Cart].field(lambda c: c.notes)
assert at[Cart].field(lambda c: c.items[0]) == items.index(0)
assert at[Cart].field(lambda c: c.notes["gift"]) == notes.key("gift")
assert at[Map[bool, str]].field(lambda m: m[True]) == at[Map[bool, str]].key(True)

i = 0
chosen = at[Cart].field(lambda c: c.items[i])
i = 1
assert chosen == items.index(0)  # i was read when the lens was built

assert items.field(lambda i: i) is items  # no step: the same lens
```

### What `.field` refuses

triefocals doesn't allow the function to do anything but read attributes and
subscripts and return what it reached, because only that names a place in the
data. `c.items[0].price` is a place. `c.customer.upper()` is not, and a lens
over it would have nowhere to write. Everything else raises
`FieldRecordError`, which is a `TypeError`, as soon as the lens is built:

- a call, an operator, or a comparison;
- anything that asks whether the proxy is true: `not a`, `a or b`,
  `x if c else y`. The proxy cannot know what your data will hold, so the lens
  would silently follow one branch for every value;
- `len`, a loop or any other iteration, `in`, and `hash`;
- a conversion: `int`, `float`, `str`, an f-string;
- assigning or deleting an attribute or an item;
- a slice, or a key that isn't hashable;
- returning something that isn't an access, as in `lambda c: 3`.

Keep the function to attribute access and subscripts, and put the computation
in the function you pass to `update`.

```python
from dataclasses import dataclass
from typing import Any

import pytest
from immutables import Map

from triefocals import FieldRecordError, at


@dataclass(frozen=True)
class Cart:
    customer: str
    items: tuple[str, ...]
    notes: Map[Any, str]


def assign(c: Any) -> Any:
    c.customer = "hana"
    return c.customer


refused: list[Any] = [
    lambda c: c.customer.upper(),  # a call
    lambda c: c.items[0] + "!",  # an operator
    lambda c: c.customer == "rosa",  # a comparison
    lambda c: not c.customer,  # is it true?
    lambda c: c.customer or c.items,
    lambda c: c.items if c.customer else c.notes,
    lambda c: len(c.items),
    lambda c: [item for item in c.items],  # iteration
    lambda c: "gift" in c.notes,
    lambda c: {c.customer: 1},  # hash
    lambda c: str(c.customer),  # a conversion
    lambda c: f"{c.customer}",
    assign,
    lambda c: c.items[0:1],  # a slice
    lambda c: c.notes[["gift"]],  # a key that isn't hashable
    lambda c: 3,  # not an access
]
for f in refused:
    with pytest.raises(FieldRecordError):
        at[Cart].field(f)

assert issubclass(FieldRecordError, TypeError)
```

### A function that calls something gives a read-only lens

A call to `getattr` is not refused when the lens is built.
The proxy cannot tell `getattr(q, name)` from the plain access `q.x`: both
reach it the same way. But mypy types `getattr` as `Any`, so the lens would
be a `Lens[Rec, Any]`, and mypy would accept any value in a write through it.

For that reason `.field` also looks through the function's compiled code, once, when the
lens is built. If the function calls anything, or reads a dunder attribute,
the lens reads, and a write through it raises `TypeError`, as a write through
`.attr` does. The same goes for a function with no Python code to look
through, such as `operator.attrgetter("x")`. Spell the access `q.x` or `q[k]`
to write.

A dunder read from the proxy itself, as in `q.__dict__["x"]`, doesn't get
that far: the proxy has no such attribute, and the lens fails to build with
`AttributeError`.

```python
import operator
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
    at[Rec].field(operator.attrgetter("x")).set(Rec(), 1)
with pytest.raises(TypeError):
    at[Rec].attr("x").set(Rec(), 1)  # write with .field(lambda q: q.x)
assert at[Rec].field(lambda q: q.x).set(Rec(), 1) == Rec(1)

with pytest.raises(AttributeError):
    at[Rec].field(lambda q: q.__dict__["x"])
```

### Limits

- A side effect in the function happens once, against the proxy, when the
  lens is built. The function `read_first_price`, in the example under
  [Proxy recording](#proxy-recording), has two: `calls["count"] += 1` counts
  the calls, and `received["c"] = c` keeps the argument. Both are written
  without calling anything, such as `list.append`, since a call would make
  the lens read-only.
- A variable in a subscript is read once, as shown above.
- An attribute named `_tf_steps` cannot be recorded, because the proxy keeps
  its own notes under that name.
- A write through `.field` creates a missing level only when a declared type
  says what the level is. [Lenses, "What a write creates"](03-lenses.md#what-a-write-creates)
  has that rule.

Next: [Lenses](03-lenses.md).
