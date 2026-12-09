# triefocals

Deep persistent updates for `immutables.Map`, with the API you already know
from pydash. `get`, `has`, `set_`, `update` and `unset` take the same string or
list paths as pydash (`"a.b[0].c"`, `["a", "b", 0, "c"]`), but they never
mutate: every write returns a new object and shares the untouched parts with
the old one. They work on nested `immutables.Map`, `tuple`, `dict`, `list` and
dataclass values in any mix. Requires Python 3.13+.

On top of the raw-path functions, triefocals adds typed lenses (`at[T]`,
reusable paths that mypy checks), a value-bound `at(v)` for one-off updates in
place, pydash's `merge` and `omit` made persistent, and `Map` as a pydantic
field type.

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
assert get(m, "a.c", default="none here") == "none here"
assert get(m, "a.c", default=None) is None
assert get(m, "a.b", default="default") is None  # present, and None
assert has(m, "a.b")
assert not has(m, "a.c.d")
assert has_all(m, ["xs", 0])
```

The default covers the whole path, not only the leaf: a missing prefix
returns it too, as in pydash. For a default on the leaf only, get the prefix
first, so that a missing prefix still raises:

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

`update` calls a function on the current value. On a missing path it raises
`KeyError`, unless you pass `default=`, which the function then receives; so
the function always sees a real value, never `None` for "missing". To write a
constant, use `set_`:

```python
from immutables import Map

from triefocals import update

counts: Map[str, int] = update(Map(), "count", lambda n: n + 1, default=0)
assert counts == Map(count=1)
assert update(counts, "count", lambda n: n + 1) == Map(count=2)
```

`unset` returns the new object (pydash returns a `bool`). A missing path returns
the original object unchanged. `pop` is `get` and `unset` in one walk: it
returns `(value, new_obj)`, and raises `KeyError` on a missing path unless you
pass a default.

A removal only deletes where an entry may vanish: from a `Map` or a `list`, or
from a container declared a variadic sequence or a non-`TypedDict` mapping
(`at[dict[str, int]]`, `at[tuple[int, ...]]`). A `dict` or `tuple` with no
declared type (it may be a `TypedDict` or a fixed tuple), a `TypedDict`, a fixed
tuple, a record field and a scalar raise `TypeError`, even when the key is
absent ([differences from pydash](docs/differences-from-pydash.md), section 6).
The one exception: a fixed tuple slot or a record field whose declared type
admits `None` (`int | None`, `Any`, `object`) gets `None` instead, so
`unset(Box(w=3), "w") == Box(w=None)` for a dataclass with `w: int | None`.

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

### Write semantics

- Nothing is ever mutated. `dict` and `list` are copied on write; `Map` and
  `tuple` are rebuilt, and so are records: a namedtuple via `_replace`, a
  dataclass (frozen or not) or anything else with `__replace__` via
  `copy.replace`. A name that isn't a field of the record raises `TypeError`.
- Writing the value that is already there returns the same object (`is`).
- Every typed write keeps the static type of its input under `mypy --strict`.
  An untyped write (a raw path, `//`, `.path(p)`, `.attr(name)`, or a lens
  composed with an untyped one) returns `Any`, and `merge`
  with sources of another type returns `object`: mypy can't vouch for what a
  raw path writes, so the result doesn't claim the input's type. `unset` keeps it.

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

### Typed lenses

A raw path is a string, so mypy can't know what it points to: `get(m, "a.b")`
is `Any`. A *lens* is a reusable, statically typed path. `Lens[S, A]` focuses
exactly one value of type `A` inside an `S`. Start one with `at[T]`, which is
`Lens[T, T]`, and narrow the focus with builder methods. Each builder returns a
new lens; lenses are immutable, hashable, and equal when their steps are.

- `.field(lambda x: ...)` focuses what the function reads: attribute access
  and subscripts, recorded once when the lens is built. The focus type is the
  function's return type.
- `.key(k)` focuses a key of a `Map[K, V]` focus (any hashable `k`, including
  an `int`), and `.index(i)` an element of a `tuple[T, ...]` focus. Each is
  typed on its own family only. `.getitem(k)` (and `/ k`, below) takes either.
  `.index(i)`, `/ i` and `.getitem(i)` need a variadic tuple (or a one-element
  `tuple[T]`): its elements share one type. A fixed tuple such as
  `tuple[int, str]` types each slot on its own, so spell its slots
  `.field(lambda t: t[i])`. On a fixed tuple of length 2 to 8 those steps
  return `UseFieldForAFixedTuple`, which has no methods, so mypy flags the
  `.get`/`.set` after them. On a longer one mypy can't tell, and a write through
  them raises `TypeError` whenever the tuple's declared type is known (`at[T]`,
  a record field). The one case neither catches is `at(t)` on a fixed tuple
  longer than 8, since `at(v)` only knows the bare class `tuple`.
- `.attr(name)` and `.path(p)` take an attribute name or a raw pydash path.
  They are untyped: the focus becomes `Any`, and the source too
  (`Lens[Any, Any]`), since nothing checks what a write through them stores.
  Composing an untyped lens (`/ path(p)`, `.then(at // p)`) drops the source
  the same way.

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
assert loose != city  # they differ on writes through a missing parent (below)
```

The two read and write alike, except through a missing (or `None`) parent,
so the two lenses aren't equal. `at[T]` keeps `T`, and a typed step (`/`,
`.key`, `.index`, `.field`, `.attr`) creates a missing level as the empty value
of its declared type: `Map()` for a `Map`, `()` for a `tuple[T, ...]`, `Rec()`
for a record whose fields all have defaults. A level with no empty value (a
record with a required field, a fixed `tuple[int, str]`, an `int`) refuses
with `KeyError`, and so does a union the next step can't pick one member of
(`Rec | None` picks `Rec`). A raw path creates what pydash creates (a `Map` for
a key, a `tuple` for an index, padded with `None`), checked against the
declared type first: a disagreement is a `TypeError`. Without a declared type
(`at()`, below `Any`, after `Lens.of`), a key step creates a `Map()`, an index
step a `tuple`, and an attribute step or a `.field` subscript refuses with
`KeyError`.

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
    (at[Map[str, Stats]] // "bob.hits").set(Map(), Map())  # pydash's Map isn't a Stats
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

mypy checks every use: `apples.set(inv, "many")` is an error (`"str"`, expected
`"int"`), and so is `apples.update(inv, lambda n: str(n))`, or passing `apples`
something that isn't an `Inventory`.

`.field` writes attributes with `copy.replace`, so it works on frozen
dataclasses, namedtuples, pydantic models and anything else with
`__replace__`. An `int` subscript records an index, any other subscript a key.
Under `at[T]` a missing parent is created as declared, so `r.slots[0]` on a
`Map[int, str]` field creates a `Map`. Without a declared type (`at(v)`, which
keeps only `type(v)`, or below `Any`) a subscript, like an attribute, refuses to
create a missing parent with `KeyError`: `m["a"]` could be a `dict`, a `list` or
a fixed tuple as well as a `Map`. Spell the step `/ k`, `.key(k)` or `.index(i)`
to create a `Map` or a `tuple` there. The
function may only read: a call, an operator, a comparison, `len`, `bool`,
`str` and so on raise `FieldRecordError` as soon as the lens is built.

```python
import pytest

from triefocals import FieldRecordError, at

with pytest.raises(FieldRecordError):
    at[str].field(lambda s: s.upper())  # a call, not an access
with pytest.raises(FieldRecordError):
    at[tuple[int, ...]].field(lambda t: t[0] + 1)  # arithmetic
```

The operations behave like the functions on raw paths:

- `get(s)` raises `KeyError` when the focus is missing; `get(s, default=d)`
  returns the default instead. A `None` value is present. `default` is always
  passed by name, never by position, on `get`, `pop` and `update`.
- `set(s, v)` creates missing intermediates (`Map()` for a key, a `tuple` for
  an index), and returns `s` itself when `v` is already there.
- `update(s, f)` raises `KeyError` on a missing focus unless you pass
  `default=`, which `f` then receives. Like a pydash callback, `f` is called by
  arity: `f(value)`, `f(value, key)` or `f(value, key, parent)`.
- `has(s)` tests whether the focus exists; `unset(s)` removes it, and returns
  `s` itself when it is missing. The identity lens has nothing to remove:
  `unset` is a `TypeError` there, like for the raw empty path. `unset` and
  `pop` follow the removal rule above: the lens's declared type (`at[T]`)
  decides whether a `dict` or `tuple` may lose the entry.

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

`a.then(b)` (or `a / b`) composes a `Lens[S, A]` with a `Lens[A, B]` into a
`Lens[S, B]`. `at()` is an untyped identity lens (`Lens[Any, Any]`), and
`path(p)` is short for `at().path(p)`.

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
```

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

Untyped writes are `Any`: a raw path (`set_(m, "a.b", 1)`), `path(...)`, and
`at[T].path(...)` or `at[T] // ...` (a `Lens[Any, Any]`) can write anything, so
the result doesn't claim `m`'s type. `unset` with a raw path keeps it. For a typed
result, spell the path with typed steps (`/`, `.key`, `.field`...).

### Inline paths: `/` and `//`

Two operators spell paths inline. `/` is the typed one: with an optic on the
right it composes (`a / b` is `a.then(b)`), and with anything else it steps into
one exact item (`a / k` is `a.getitem(k)`). That key is never parsed, so
`a / "x.y"`, `a / "[0]"` and `a / 3` are each a single literal key, and mypy
checks it against a `Map[K, V]` focus (a `K`) or a `tuple[E, ...]` focus (an
`int`). `//` is the untyped one: `a // "x.y[0]"`
is `a.path("x.y[0]")`, a raw pydash path, untyped: `Lens[Any, Any]`, so
writes through it return `Any`. A key that is
itself a lens isn't supported, because an optic after `/` always composes, and
`//` takes only a raw path (`str`, `int` or `list`), so a tuple is a
`TypeError`.

`at` takes both operators as shorthand for `at()`: `at / k` is `at().getitem(k)`
and `at // p` is `at().path(p)`. `at[T]` is the typed
root to start a chain from (`at(v)` binds a value instead, see
[Updating a value in place](#updating-a-value-in-place-atv); `at()` is untyped).

```python
import pytest
from immutables import Map

from triefocals import at, path

m = Map({"a.b": 1, "a": Map(b=2)})
assert (at / "a.b").get(m) == 1  # one literal key
assert (at // "a.b").get(m) == 2  # a raw path
assert at / "a" / "b" == at // "a.b" == path("a.b")

slots = at[Map[str, Map[int, str]]]  # at[Map[str, Map[int, str]]]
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

**`.key` vs `/`: the name is the creation hint.** `.key(k)` and `/ k` read the
same; they differ only on a write through a missing level when no type form
says what that level is (`at(v)` on a `Map`, `at()`, below `Any`). `.key(k)`
says "a `Map`" and creates `Map()`; `.index(i)` says "a tuple" and creates `()`.
`/ k` and `.getitem(k)` don't say, so they create `Map()` for a non-`int` key
and raise `KeyError` for an `int` key, which could be either. Pick the name to
say what to create, as `.field` and a raw path do for records. Under `at[T]`
the form always decides, whatever the name.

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

`/` takes an optic or one item key, never an attribute name or a lambda, so on
a record focus `at[User] / "addr"` is a mypy error. Python typing has no
`keyof`, so mypy can't check a string against a class's attributes. A lambda
after `/` would make a callable `Map` key (`at[Map[type, str]] / int`) look like
a field function. The typed record spelling is `.field(lambda u: u.addr)`. At
runtime an untyped `at() / "addr"` (or `at // "addr"`) still reads and writes
the attribute, since one step serves both keys and attributes. Through a
missing record parent, `.field` and `.attr` create the record from its declared
type or raise `KeyError`, as above.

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

### Custom lenses and the lens laws

`Lens.of(get, set)` builds a lens from a getter and a setter, for a focus the
builders can't reach. The getter signals a missing focus by raising
`KeyError`. Spell out the type, since mypy can't infer it from lambdas. A
custom lens composes like any other, but it can't create a missing source and
can't unset a present focus (`TypeError`; an absent one gives back `s`, like
any missing path).

`triefocals.testing.check_laws(lens, s, a, b)` asserts the lens laws on sample
values, which catches a getter and setter that disagree: get-set (setting what
you got gives back `s` itself), set-get (you get what you set) and set-set (the
second set wins). Pick `a` and `b` distinct from each other and from the current
focus.

```python
import pytest
from immutables import Map

from triefocals import Lens, at
from triefocals.testing import check_laws


class Account:  # a plain class: no __replace__, so .field can't write it
    def __init__(self, balances: Map[str, int]) -> None:
        self.balances = balances

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Account) and other.balances == self.balances


balances = Lens[Account, Map[str, int]].of(lambda a: a.balances, lambda a, b: Account(b))
usd = balances.then(at[Map[str, int]].key("usd"))  # Lens[Account, int]
acct = Account(Map(usd=10))
assert usd.update(acct, lambda n: n * 2) == Account(Map(usd=20))
check_laws(usd, acct, 1, 2)

# a setter that doesn't store what it is given breaks set-get
clamped = Lens[Account, int].of(
    lambda a: a.balances["usd"], lambda a, n: Account(a.balances.set("usd", max(n, 0)))
)
with pytest.raises(AssertionError, match="set-get"):
    check_laws(clamped, acct, -1, 5)
```

### Raw paths and data keys

Raw paths use pydash's grammar, and it reinterprets some keys. Even list paths
do this: a list element that is exactly a bracketed integer, like `"[0]"`, is
read as an index, and backslash escapes are removed. So a key that comes from
your data, such as a user name or a station ID, must never go into a raw path.
Build the lens with `.key(k)` (or `at / k`) instead. Those take any hashable key
literally:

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

A tuple is not a path. The functions on raw paths have to guess what their
argument means: a `str` is parsed into segments, and a `list` is a path of one
token per element. A tuple could mean either thing: `("A", "B")` reads as the
path `A.B` just as well as the single key `("A", "B")`. It is too ambiguous to
accept, so `PathLike` (`str | int | list`) leaves tuples out and mypy rejects
`set_(m, ("A", "B"), 1)`. Say what you mean: `["A", "B"]` for the path, and
`at / ("A", "B")` (or a list path holding the tuple, `[("A", "B")]`) for the
key. `/` doesn't have to guess, because it always takes exactly one key, never
a path, so a tuple there is simply a key. `//` takes only raw paths, so it
raises `TypeError` on a tuple. (At runtime a bare tuple still reads as one key,
for pydash parity, but typed code can't rely on that.)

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

`.index(i)` spells a sequence index and `.attr(name)` a record attribute. The
full token grammar is in the `PathLike` docstring.

Raw paths also keep pydash's `int(key)` fallback: a string segment that isn't a
key is retried as an `int`, so `"a.0"` reads an existing int key `0` (and writes
go to the same slot). `set_int_key_fallback(False)` turns it off for the whole
process, and `with int_key_fallback(False):` inside a block. Lenses and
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

### Updating a value in place: `at(v)`

A lens is a path you can reuse. To update one value right where it is, bind the
value instead: `at(v)` is a `Focus` on `v`, narrowed with the same `/`, `//`
and builders as a lens. Its reads return the focus, and **its writes return the
new `v`**, so a write is an assignment back to where `v` came from. The types
come from `v`'s declared type, so `/` checks keys as on `at[T]`.

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Totals:
    trips: int
    minutes: int


class Journeys:
    def __init__(self) -> None:
        self.legs: Map[str, Map[str, Totals]] = Map()

    def add(self, start: str, end: str, minutes: int) -> None:
        self.legs = (at(self.legs) / start / end).update(
            lambda t: Totals(t.trips + 1, t.minutes + minutes), default=Totals(0, 0)
        )

    def average(self, start: str, end: str) -> float:
        t = (at(self.legs) / start / end).get()
        return t.minutes / t.trips


j = Journeys()
j.add("Leyton", "Waterloo", 20)
j.add("Leyton", "Waterloo", 10)
assert j.average("Leyton", "Waterloo") == 15
assert j.legs == Map(Leyton=Map(Waterloo=Totals(2, 30)))
```

`get`, `has`, `set`, `update`, `unset` and `pop` are the lens methods with the
value filled in (`f.get()` is `f.lens.get(f.obj)`, and `f.pop()` returns
`(value, new_v)`). A `Focus` keeps the value it was built from, so after a write
build a new one from the new value.

`at(v)` creates missing levels from `type(v)`. For a record that is its full
declaration, but for a `Map` or `tuple` it is the bare family, so an `int` step
below it can't tell a `Map[int, V]` from a tuple. To give the full type, call a
lens on the value: `at[T](v)` is a `Focus` on `v` whose type is `T` (mypy
checks that `v` is a `T`). Any lens binds the same way, so a reusable lens can
also be used in place:

```python
from immutables import Map

from triefocals import at

type Rows = Map[str, Map[int, str]]
rows: Rows = Map()

rows = (at[Rows](rows) / "a" / 0).set("x")  # creates the Map[int, str] level
assert rows == Map(a=Map({0: "x"}))

cell = at[Rows] / "a" / 1
rows = cell(rows).set("y")  # same as cell.set(rows, "y")
assert rows == Map(a=Map({0: "x", 1: "y"}))
```

At runtime a bound lens checks only what is cheap: `v` must be an instance of
the class `T` stands for (`at[Rows]({})` raises `TypeError`: a `dict` is not
a `Map`), and what `v` holds inside is not validated. Likewise `at[...]`
refuses a value (spell that `at(v)`) and a tuple of types (spell that
`at[tuple[int, str]]`).

`at(v)` takes a value, never a type (spell that `at[T]`) or a path (spell that
`at // p`). Both raise `TypeError`. Because `at("grid")` is such an easy slip
for `at // "grid"`, a `str`, `int` or `list` argument is read as a misspelled
path and refused too, even when you meant it as the value (at runtime only:
mypy accepts it). That costs little: a `str` or an `int` has nothing inside to
focus, and for a sequence:

- Keep it a `tuple`, as persistent data should be. `at(v)` takes a tuple, and
  `.index(i)` steps into it with its element type.
- For a `list` you can't convert, call the functions on raw paths:
  `set_(xs, 0, v)` or `update(xs, "[0].count", f)` return a new list, and
  `xs` is left alone.
- A list *inside* the value is fine: `at(m) // "xs[0]"` reaches into it
  (untyped, like any raw path).

```python
from immutables import Map

from triefocals import at

legs = Map(Leyton=Map(Waterloo=3))
leg = at(legs) / "Leyton" / "Waterloo"
legs2 = leg.set(4)
assert legs2 == Map(Leyton=Map(Waterloo=4))
assert leg.get() == 3  # still the old value
assert (at(legs2) / "Leyton").pop() == (Map(Waterloo=4), Map())
```

```python
import pytest
from immutables import Map

from triefocals import at, set_, update

scores: tuple[int, ...] = (10, 20)
assert at(scores).index(1).update(lambda n: n + 1) == (10, 21)

xs = [Map(count=1), Map(count=2)]
assert update(xs, "[0].count", lambda n: n + 1) == [Map(count=2), Map(count=2)]
assert set_(xs, 1, Map(count=0)) == [Map(count=1), Map(count=0)]
assert xs == [Map(count=1), Map(count=2)]  # unchanged

m = Map(xs=[1, 2])
assert (at(m) // "xs[0]").set(9) == Map(xs=[9, 2])
with pytest.raises(TypeError):
    at(xs)  # refused at runtime; mypy doesn't catch this one
```

### Merge and omit

`merge(obj, *sources)` deep-merges the sources into `obj`, left to right, as
pydash's `merge` does, but returns a new object. Mappings merge key by key
(`Map` with `dict` in any mix), sequences index by index (`tuple` with `list`),
and a mapping merges field by field into a namedtuple or dataclass. The
destination's container type wins, a merge that changes nothing returns `obj`
itself, and a source that can't be merged into `obj` as a whole raises
`TypeError`.

`merge_with(obj, *sources, combine=f)` resolves collisions with
`f(dest_value, src_value)` instead of taking the source value. A collision is a
key both sides have that wouldn't deep-merge: two sequences, two scalars,
mismatched types. Mappings still merge key by key, and a key only the source
has is placed as is.

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import merge, merge_with


@dataclass(frozen=True)
class Point:
    x: int
    y: int


m = Map(a=Map(b=1), xs=(1, 2, 3), p=Point(1, 2))
assert merge(m, {"a": {"c": 2}}, Map(xs=(9,), p=Map(y=5))) == Map(
    a=Map(b=1, c=2), xs=(9, 2, 3), p=Point(1, 5)
)
assert merge(m, Map(a=Map(b=1))) is m  # nothing changed

counts = Map(n=1, seen=("a",), sub=Map(k=1))
more = Map(n=2, seen=("b",), sub=Map(k=10, j=5))
assert merge_with(counts, more, combine=lambda d, s: d + s) == Map(
    n=3, seen=("a", "b"), sub=Map(k=11, j=5)
)
```

A `Focus` merges at its location, without wrapping the source in a `Map` for
every level above it: `(at(v) / "a" / "b").merge(src)` is
`merge(v, Map(a=Map(b=src)))`. The sources are typed as the focus.

```python
from immutables import Map

from triefocals import at

state = Map(users=Map(bob=Map(follows=Map(al=True))))
state2 = (at(state) / "users" / "bob" / "follows").merge(Map(cy=True))
assert state2 == Map(users=Map(bob=Map(follows=Map(al=True, cy=True))))
```

`omit(obj, *paths)` removes several paths in one call, and `omit_by(obj, pred)`
removes the top-level entries where `pred(value)` or `pred(value, key)` is
truthy, as pydash's `omit`/`omit_by`. A list argument is several paths, as in
pydash (`omit(m, ["a", "c"])`). Like pydash, `omit` is one `unset` per path in
argument order, so indexes into one sequence apply each after the previous
shift, and nothing removed returns `obj` itself; each path follows the removal
rule. A top-level `list`/`tuple`
with one-token paths becomes an `immutables.Map` of the remaining indices,
where pydash gives a `dict`.

```python
from immutables import Map

from triefocals import omit, omit_by

m = Map(a=Map(b=1, c=2), d=3, xs=[1, 2, 3, 4])
assert omit(m, "a.b", "d") == Map(a=Map(c=2), xs=[1, 2, 3, 4])
assert omit(m, "xs[0]", "xs[2]") == Map(a=Map(b=1, c=2), d=3, xs=[2, 3])  # [2] after the shift
assert omit(m, "zzz") is m
assert omit([1, 2, 3, 4], 0, 3) == Map({1: 2, 2: 3})
assert omit_by(Map(a=1, b="2", c=3), lambda v: isinstance(v, int)) == Map(b="2")
```

### Debugging: printing optics and data

An optic prints as the builder chain that makes it, so what you see in a
debugger or a log is code you can paste back. `/` prints as `.key(...)` (as
`.getitem(...)` for an int key, which creates differently), `//` as
`.path(...)`, and a record attribute as `.attr(...)`. A key is printed as
the one key it is, so a key with a dot in it is `.key('a.b')`, never escaped.
For optics built from keys, paths and attributes, `eval(repr(lens)) == lens`:

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]


assert repr(at / "a" / 3) == "at().key('a').getitem(3)"
assert repr(at // "a.b[0].c") == "at().path('a.b[0].c')"
assert repr(at / "a.b") == "at().key('a.b')"

lens = at[Inventory].field(lambda i: i.counts) / "apples"
assert repr(lens) == "at[Inventory].attr('counts').key('apples')"
assert eval(repr(lens)) == lens
```

A `Focus` prints as `at(<value>)` followed by the chain, with the value on
one line and cut short with `...` when it is long. A `KeyError` from an
optic carries the chain, so the message says which path was missing:

```python
import pytest
from immutables import Map

from triefocals import at

assert repr(at(Map(a=Map(b=1))) / "a") == "at(Map({'a': Map({'b': 1})})).key('a')"
assert repr(at(Map(x=tuple(range(100)))) / "x") == "at(Map({'x': (...)})).key('x')"

with pytest.raises(KeyError) as exc:
    (at // "a.b").get(Map(a=Map()))
assert str(exc.value) == "at().path('a.b')"
```

Nested data has the opposite problem: the default repr of an `immutables.Map`
is one long line, with `immutables.Map(...)` at every level. `pformat` and
`pprint` print it the way the stdlib's `pprint` prints `dict` and `list` data:
`Map({...})`, keys sorted, wrapped and indented to fit `width` (80 by
default), and cut off with `...` below `depth`. Nothing global changes: `Map`
keeps its own repr.

```python
from immutables import Map

from triefocals import pformat, set_

m = set_(Map(), "users[0].name", "ann")
m = set_(m, "users[0].tags", ("admin", "ops"))
m = set_(m, "users[1].name", "bob")
m = set_(m, "settings.theme", "dark")

assert repr(m).startswith("immutables.Map({")  # one line, unchanged
assert pformat(m) == """\
Map({'settings': Map({'theme': 'dark'}),
     'users': (Map({'name': 'ann', 'tags': ('admin', 'ops')}),
               Map({'name': 'bob'}))})"""
assert pformat(m, depth=2) == (
    "Map({'settings': Map({'theme': 'dark'}), 'users': (Map({...}), Map({...}))})"
)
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

### Differences from pydash

Paths parse exactly as in pydash (pydash's own parser is used). What a call
*does* differs in a few small, deliberate ways, most of them shown above:
nothing is mutated, created intermediates are `Map()` and `tuple`, `get` and
`update` raise `KeyError` unless you pass a default, and `unset` returns the
new object. [Differences from pydash](docs/differences-from-pydash.md) lists
every one, with the reason and a tested example.

## License

GPL-3.0-or-later.
