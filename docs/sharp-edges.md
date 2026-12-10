# Sharp edges

This page collects what triefocals refuses, which is a great deal. At each of
these places it would otherwise have to guess, and a wrong guess gives you a
write to the wrong place with no error, or a value that no longer matches its
type. Each refusal comes with its reason and with what to write instead. After
them come the surprises: things that work, and may not work the way you
expect. Every entry links to the guide section that has the full rule.

A few words used below:

- A *raw path* is a pydash path: a string such as `"a.b[0].c"`, or a list of
  keys such as `["a", "b", 0, "c"]`.
- A *lens* is a path stored as a typeful value: it can read one spot inside a bigger
  value, and build a new value with that spot changed. The spot is its
  *focus*. `at[T]` starts a *typed* lens, one where mypy knows the type of the
  focus.
- A `Focus` is a lens with its value already attached: `at(v)` starts one.
- A *record* is a value with named fields: a dataclass, a namedtuple, a
  pydantic model.
- A *declared type* is a type triefocals can see at runtime: the `T` of
  `at[T]`, or the annotation of a record's field.
- A *missing level* is a container on the way to the focus that is not there
  yet, such as `cart["lucia"]` when you write `cart["lucia"]["concert"]` into an
  empty cart.

## What triefocals refuses

### A tuple as a path

triefocals doesn't accept a tuple as a path, because `("A", "B")` could mean
the path `A.B` or the single key `("A", "B")`, and a wrong guess would write
to the wrong place without an error. Write `["A", "B"]` for the path, or
`at / ("A", "B")` for the key.

```python
from immutables import Map

from triefocals import at, get

m = Map({("A", "B"): 1, "A": Map(B=2)})
assert get(m, ["A", "B"]) == 2  # the path A.B
assert get(m, at / ("A", "B")) == 1  # the one key ("A", "B")

# get(m, ("A", "B"))
# mypy: No overload variant of "get" matches argument types
#       "Map[Sequence[str], object]", "tuple[str, str]"
```

mypy does the refusing here. At runtime a bare tuple still reads as one key,
as it does in pydash, so the refusal happens only when you run mypy. See
[Raw paths and data keys](guide/02-paths.md#raw-paths-and-data-keys).

### A missing path, without a default

If a path that isn't there gave back `None`, then `None` would mean both
"missing" and "present, and `None`", and every typed read would widen from
`int` to `int | None`. `get`, `pop`, and `update` raise `KeyError` instead. Pass `default=` when a missing path is expected; an
explicit `default=None` is a real default.

```python
import pytest
from immutables import Map

from triefocals import get, update

cart = Map(concert=2)
with pytest.raises(KeyError):
    get(cart, "tapas")
assert get(cart, "tapas", default=0) == 0

with pytest.raises(KeyError):
    update(cart, "tapas", lambda n: n + 1)
assert update(cart, "tapas", lambda n: n + 1, default=0) == Map(concert=2, tapas=1)
```

The function you give `update` receives the default, so it always sees a real
value. See [Paths](guide/02-paths.md#reading-writing-and-removing-at-a-path), and
[section 8 of the differences from pydash](differences-from-pydash.md#8-missing-values-raise-unless-you-pass-a-default).

### Removing an entry that cannot vanish

`unset`, `pop`, and `omit` raise `TypeError` rather than remove an entry from
a `dict` or a `tuple` with no declared type, from a fixed tuple such as
`tuple[int, str]`, or from a record. They raise even when the key is absent.
The result of a removal has to be a value its type still admits, and here it
would not be: a plain `dict` may be a `TypedDict` that requires the key, a
`tuple[int, str]` with one slot gone is no longer a `tuple[int, str]`, and a
dataclass cannot lose a field.

What to do instead depends on what you have:

- A `Map` or a `list` always allows removal.
- For a `dict` or a `tuple`, say what it is: `at[dict[str, int]] // "a"`, or
  `at[tuple[int, ...]]` for a tuple of any length.
- For a record field or a fixed tuple slot, declare it `int | None`. `unset`
  then writes `None` there and keeps the shape. A field typed `Any` or
  `object` admits `None` too, and `unset` writes `None` there as well.

```python
from dataclasses import dataclass

import pytest

from triefocals import at, unset

prices = {"ferry": 24.00, "bikes": 12.00}
with pytest.raises(TypeError):
    unset(prices, "bikes")  # a plain dict may be a TypedDict
assert unset(prices, at[dict[str, float]] // "bikes") == {"ferry": 24.00}


@dataclass(frozen=True)
class Item:
    name: str
    discount: float | None


assert unset(Item("spa day", 0.1), "discount") == Item("spa day", None)
with pytest.raises(TypeError):
    unset(Item("spa day", 0.1), "name")  # a str field has no way to be absent
```

See [Paths, "Removing"](guide/02-paths.md#removing-unset-and-pop), and
[section 6 of the differences from pydash](differences-from-pydash.md#6-unset-returns-the-new-object).

### `.index(0)` on a fixed tuple

`.index(i)`, `/ i`, and `.getitem(i)` are not allowed into a fixed tuple such
as `tuple[int, str]`. Those steps give every slot the same type, so a write
through one could put a `str` where the tuple declares an `int`. Step in with `.field(lambda t: t[0])`, which gives each slot its own
type.

```python
import pytest

from triefocals import at

pair = at[tuple[int, str]]
count = pair.field(lambda t: t[0])  # Lens[tuple[int, str], int]
assert count.set((1, "karaoke"), 2) == (2, "karaoke")

# pair.index(0).set((1, "karaoke"), 2)
# mypy: "UseFieldForAFixedTuple" has no attribute "set"
with pytest.raises(TypeError):
    pair.index(0).set((1, "karaoke"), 2)  # type: ignore[attr-defined]
```

mypy catches it on tuples of two to eight slots, and a write raises
`TypeError` wherever the tuple's declared type is known. See
[Typed lenses](guide/03-lenses.md#typed-lenses).

### A `.field` function that does more than read

The function given to `.field` may only read attributes and subscripts. A
call, a computation, or a comparison raises `FieldRecordError` as soon as the
lens is built. The function runs once, at that moment, on a stand-in object,
a *proxy*, that notes where the focus is, so what it returns has to be a spot
a write can go to. `i.name.upper()` is a new string, not a spot inside the `Item`. Do the
computing in the function you give `update`, as the end of the example does.

```python
from dataclasses import dataclass

import pytest

from triefocals import FieldRecordError, at


@dataclass(frozen=True)
class Item:
    name: str


with pytest.raises(FieldRecordError):
    at[Item].field(lambda i: i.name.upper())

name = at[Item].field(lambda i: i.name)
assert name.update(Item("tapas"), str.upper) == Item("TAPAS")
```

For a focus that attribute access and subscripts cannot reach, write a
[custom lens](guide/08-custom-lenses.md). See
[Paths, "What `.field` refuses"](guide/02-paths.md#what-field-refuses).

### `/ 0` through a missing level of unknown type

When `k` is an `int` and nothing declares the level's type, `/ k` doesn't
create a missing level. The level could be a `Map` with `int` keys or a tuple,
and triefocals would have to pick one without knowing; the wrong pick builds
the wrong container. The write raises `KeyError`. Say which one you mean: `.key(0)` creates a `Map`,
and `.index(0)` creates a tuple. Or start from `at[T]`, and the declared type
decides.

```python
import pytest
from immutables import Map

from triefocals import at

seats: Map[str, Map[int, str]] = Map()
with pytest.raises(KeyError):
    (at(seats) / "theatre" / 0).set("aisle")  # a Map or a tuple?
assert (at(seats) / "theatre").key(0).set("aisle") == Map(theatre=Map({0: "aisle"}))
assert (at[Map[str, Map[int, str]]] / "theatre" / 0).set(seats, "aisle") == Map(
    theatre=Map({0: "aisle"})
)
```

Reads, and writes where the level exists, are the same under every spelling.
See [Inline paths](guide/03-lenses.md#inline-paths--and-), and
[Updating a value where it lives](guide/04-focus.md) for why `at(seats)` does not
know the full type.

### A missing level that has no empty value

Some types have no empty value: a record with a required field, a fixed
`tuple[int, str]`, an `int`. triefocals doesn't create a missing level of such
a type. To create one it would have to invent the fields you did not write, and the result
would hold values nobody chose. The write raises `KeyError`. Write the whole
level in one `set`, or pass it as the `default=` of an `update`. A record
whose fields all have defaults is created without help.

```python
from dataclasses import dataclass

import pytest
from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Item:
    name: str
    price: float


items = at[Map[str, Item]]
price = (items / "pottery").field(lambda i: i.price)
with pytest.raises(KeyError):
    price.set(Map(), 55.00)  # an Item needs a name too
assert (items / "pottery").set(Map(), Item("pottery", 55.00)) == Map(pottery=Item("pottery", 55.00))
```

See [Typed lenses](guide/03-lenses.md#typed-lenses).

### `at(v)` on a `str`, an `int`, or a `list`

`at(v)` doesn't take a `str`, an `int`, or a `list` as its value. The reason is
that `at("grid")` is an easy slip for `at // "grid"`, and the slip would give
you a `Focus` on the string `"grid"` instead of a lens. The call raises
`TypeError`, at runtime only: mypy accepts it. Little is
lost, since a `str` or an `int` has nothing inside to focus.

- For a path, write `at // "grid"`; for one exact key, `at / "grid"`.
- For a sequence you own, keep it a `tuple`: `at(v)` takes a tuple.
- For a `list` you cannot convert, call the functions on raw paths. They
  return a new list and leave yours alone.

```python
import pytest

from triefocals import at, set_

with pytest.raises(TypeError):
    at("grid")

prices = [38.00, 24.00]
with pytest.raises(TypeError):
    at(prices)
assert at(tuple(prices)).index(0).set(30.00) == (30.00, 24.00)
assert set_(prices, 0, 30.00) == [30.00, 24.00]
assert prices == [38.00, 24.00]  # unchanged
```

See [Updating a value where it lives](guide/04-focus.md).

### Creating or removing through a custom lens

For a lens made with `Lens.of`, all triefocals has is your getter and your
setter. It cannot tell what an empty source looks like, or what the source is
without its focus, and a made-up answer would hand your setter a value it was
never written for. So it doesn't create a missing source for such a lens, and
doesn't unset its focus: a write through a missing source raises `KeyError`,
and `unset` on a present focus raises `TypeError`.

Set the source first, then write through the lens. To remove, either compose
the custom lens with a step that knows how, as `usd` does below, or `set` the
value that means "nothing" in your data.

```python
import pytest
from immutables import Map

from triefocals import Lens, at


class Account:  # a plain class: .field can read it, and cannot write it
    def __init__(self, balances: Map[str, int]) -> None:
        self.balances = balances


balances = Lens[Account, Map[str, int]].of(lambda a: a.balances, lambda a, b: Account(b))

with pytest.raises(KeyError):
    (at[Map[str, Account]] / "fatima").then(balances).set(Map(), Map(usd=1))
with pytest.raises(TypeError):
    balances.unset(Account(Map(usd=1)))

usd = balances / "usd"  # the Map step knows how to remove a key
assert usd.unset(Account(Map(usd=1))).balances == Map()
```

See [Custom lenses and the lens laws](guide/08-custom-lenses.md).

## Surprises

### A key from your data, inside a raw path

A *data key* is a key that comes from your data rather than from your source
code, such as a user name. A raw path reads some keys as syntax, even in list
form: `"[0]"` is an index, and backslashes are escapes. The write goes to a
second branch, and the read comes back the same way: nothing fails and a
round-trip test passes. A data key never goes into a raw path. Use `at / k`,
which takes any key exactly as it is.

```python
from immutables import Map

from triefocals import at, get, set_

stock = Map({"[0]": 3})  # "[0]" is a product code

bad = set_(stock, ["[0]"], 99)
assert bad == Map({0: 99, "[0]": 3})  # a second entry, under the int 0
assert get(bad, ["[0]"]) == 99  # and the read agrees with the write

assert set_(stock, at / "[0]", 99) == Map({"[0]": 99})
```

See [Raw paths and data keys](guide/02-paths.md#raw-paths-and-data-keys).

### `"a.0"` can mean the int key `0`

A string segment that is not a key is tried again as an `int`, as in pydash.
That is how `"a.0"` reads and writes an existing int key `0`, and makes a string key
`"0"` only when there is no int key to find. When you mean the int key, write
`at / "a" / 0`. To turn the fallback off, call `set_int_key_fallback(False)`
for the whole process, or use `with int_key_fallback(False):` for a block.

```python
from immutables import Map

from triefocals import at, int_key_fallback, set_

by_id = Map(a=Map({0: "train"}))
assert set_(by_id, "a.0", "ferry") == Map(a=Map({0: "ferry"}))  # the int key
assert set_(Map(a=Map()), "a.0", "ferry") == Map(a=Map({"0": "ferry"}))  # a str key

with int_key_fallback(False):
    assert set_(by_id, "a.0", "ferry") == Map(a=Map({0: "train", "0": "ferry"}))
assert set_(by_id, at / "a" / 0, "ferry") == Map(a=Map({0: "ferry"}))  # no guessing
```

See [Raw paths and data keys](guide/02-paths.md#raw-paths-and-data-keys).

### A default covers the whole path

On `get`, the default comes back when any part of the path is missing, not
only the last key. A misspelled first segment raises no error: you get the
default. When only the leaf may be absent, get the prefix first, so that a missing
prefix still raises.

```python
import pytest
from immutables import Map

from triefocals import get

cart = Map(lucia=Map(concert=2))
assert get(cart, "lucia.ferry", default=0) == 0  # no ferry
assert get(cart, "lucai.ferry", default=0) == 0  # no lucai either, and no error

with pytest.raises(KeyError):
    get(get(cart, "lucai"), "ferry", default=0)
```

See [Paths](guide/02-paths.md#reading-writing-and-removing-at-a-path).

### A write through a raw path returns `Any`

mypy cannot check what a raw path writes, so `set_` and `update` with a raw
path, `//`, `.path(p)`, or a lens composed with one return `Any` and do not
claim the type of their input. Nothing fails; mypy stops checking what you do
with the result. For a typed result, build the path from typed steps: `/`,
`.key`, `.index`, `.field`. `unset` keeps the input's type either way. A
write through `.attr(name)` raises `TypeError` instead.

```python
from immutables import Map

from triefocals import at, set_

cart: Map[str, int] = Map(museum=2)
loose = set_(cart, "museum", 3)  # Any
exact = set_(cart, at[Map[str, int]] / "museum", 3)  # Map[str, int]
bound = (at(cart) / "museum").set(3)  # Map[str, int]
assert loose == exact == bound == Map(museum=3)
```

See [Write semantics](guide/02-paths.md#write-semantics).

### A `Focus` keeps the value it was built from

`at(v)` holds on to `v`. A write returns the new value and leaves the `Focus`
pointing at the old one. A second write through the same `Focus` starts
again from the old value and drops the first. After a write, build a new
`Focus` from the new value. For a path you use again and again, keep a lens
and pass it each value. A program that keeps an old `Focus` around makes the
mistake of a travel site that books the hotel you were looking at in the
other window, a bug told in
[*Programming Languages: Application and Interpretation*, chapter 15](https://cs.brown.edu/people/sk/Publications/Books/ProgLangs/PDF/plai-2006-01-15.pdf).

```python
from immutables import Map

from triefocals import at

booking = Map(hotel="by the station", guests=4)
hotel = at(booking) / "hotel"
booking2 = hotel.set("with a pool")
assert hotel.get() == "by the station"  # still looking at the old booking
assert (at(booking2) / "hotel").get() == "with a pool"
```

See [Updating a value where it lives](guide/04-focus.md).

### `merge_with` combines only collisions

`merge_with` calls `combine` where both sides have a key and the two values
would not merge key by key. A key that only the source has is placed as it
is, and `combine` never sees it. So a rule meant for every incoming value,
such as a conversion, has to be applied to the source before the merge.

```python
from immutables import Map

from triefocals import merge_with

cart = Map(concert=1)
more = Map(concert=2, dinner="6")  # the dinner count arrived as text
merged = merge_with(cart, more, combine=lambda have, new: have + int(new))
assert merged == Map(concert=3, dinner="6")  # combine was not called for dinner
```

See [Merge and omit](guide/05-merge-omit.md).

### A `dict` source leaves plain `dict`s inside a `Map`

`merge` and `merge_with` convert nothing. Where both sides have a key, the
destination's container stays. A key that only the source has is placed as it
is, with everything inside it. This is why a source written as a `dict` literal leaves
plain `dict`s inside a tree of `Map`s: the result no longer matches a type
such as `Map[str, Map[str, int]]`, and it is not equal to the all-`Map` value
you expected, since a `Map` and a `dict` never compare equal. Spell the
source with `Map` at every level.

```python
from immutables import Map

from triefocals import merge

carts = Map(jamal=Map(ferry=2))
merged = merge(carts, {"mei": {"zoo": 3}})  # mei is a new key
assert merged == Map(jamal=Map(ferry=2), mei={"zoo": 3})  # a plain dict inside
assert merged != Map(jamal=Map(ferry=2), mei=Map(zoo=3))

assert merge(carts, Map(mei=Map(zoo=3))) == Map(jamal=Map(ferry=2), mei=Map(zoo=3))
assert merge(carts, {"jamal": {"zoo": 3}}) == Map(jamal=Map(ferry=2, zoo=3))  # jamal exists: a Map
```

See [Merge and omit](guide/05-merge-omit.md#merge).

### `omit` on a top-level `list` or `tuple` returns a `Map`

`omit(xs, 0)` on a sequence gives a `Map` of the remaining indexes to their
values, where pydash gives a `dict`. To remove an element and keep a
sequence, use `unset`, which shifts the rest down.

```python
from immutables import Map

from triefocals import omit, unset

assert omit(["concert", "ferry", "pottery"], 0) == Map({1: "ferry", 2: "pottery"})
assert unset(["concert", "ferry", "pottery"], 0) == ["ferry", "pottery"]
```

See [Merge and omit](guide/05-merge-omit.md).

### `triefocals.patch` and the pydantic schema apply to the whole process

Both change the `immutables.Map` type itself. After `import triefocals.patch`,
every `Map` in the program has `set_path` and its siblings. After
`import triefocals`, every `Map` field of every pydantic model is validated,
in modules that never import triefocals too. Both work on CPython only;
elsewhere the import raises `ImportError`. mypy cannot see the patched
methods, so typed code calls the functions (`set_(m, ...)`) or uses lenses.
See [Integrations](guide/07-integrations.md).
