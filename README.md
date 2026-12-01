# triefocals

A tiny lens library for `immutables.Map` and frozen dataclasses, typed under
`mypy --strict` with no `Any`. A `Lens[S, A]` is a frozen dataclass holding a
`get` and a `set`, with `modify` and composition (`.then`). You build lenses
from explicit lambdas, so mypy sees every type; there is no `__getattr__`
magic and no monads. The one constructor, `key(k)`, focuses on a key of an
`immutables.Map`. Requires Python 3.13+.

## Install

```sh
uv add git+https://github.com/gmarceau/triefocals
```

## Usage

A dataclass field, with explicit lambdas and `copy.replace`:

```python
from copy import replace
from dataclasses import dataclass

from triefocals import Lens


@dataclass(frozen=True)
class User:
    name: str
    age: int


age = Lens[User, int](lambda u: u.age, lambda u, a: replace(u, age=a))

bob = User("bob", 41)
assert age.get(bob) == 41
assert age.set(bob, 42) == User("bob", 42)
assert age.modify(bob, lambda a: a + 1) == User("bob", 42)
```

A key of an `immutables.Map`. A standalone `key(...)` needs a variable
annotation, since mypy cannot infer the Map's types from the key alone.
`get` on a missing key raises `KeyError`; `set` on a missing key inserts it.

```python
from immutables import Map

from triefocals import Lens, key

a: Lens[Map[str, int], int] = key("a")

m = Map(a=1, b=2)
assert a.get(m) == 1
assert a.set(m, 10) == Map(a=10, b=2)
assert a.modify(m, lambda v: v + 1) == Map(a=2, b=2)
assert m == Map(a=1, b=2)  # unchanged
```

Composition with `.then`. Inside `.then`, `key(...)` needs no annotation:

```python
from copy import replace
from dataclasses import dataclass

from immutables import Map

from triefocals import Lens, key


@dataclass(frozen=True)
class Inventory:
    owner: str
    counts: Map[str, int]


counts = Lens[Inventory, Map[str, int]](
    lambda i: i.counts, lambda i, c: replace(i, counts=c)
)
apples = counts.then(key("apples"))  # Lens[Inventory, int]

inv = Inventory("alice", Map(apples=3))
assert apples.modify(inv, lambda n: n + 1) == Inventory("alice", Map(apples=4))
```

For a Map of Maps, annotate the outer key lens, then call `.then` on it.
`key("a").then(key("b"))` does not type-check: mypy solves the outer lens's
value type without context and gets `Never`.

```python
from immutables import Map

from triefocals import Lens, key

outer: Lens[Map[str, Map[str, int]], Map[str, int]] = key("a")
ab = outer.then(key("b"))  # Lens[Map[str, Map[str, int]], int]

mm = Map(a=Map(b=1))
assert ab.set(mm, 2) == Map(a=Map(b=2))
```

## Checking the lens laws

`triefocals.testing.check_laws(lens, s, a1, a2)` asserts the three lens laws
(get-set, set-get, set-set) on a sample value `s` and two focus values. Use it
in your tests to check hand-written lenses:

```python
from copy import replace
from dataclasses import dataclass

from triefocals import Lens
from triefocals.testing import check_laws


@dataclass(frozen=True)
class User:
    name: str
    age: int


age = Lens[User, int](lambda u: u.age, lambda u, a: replace(u, age=a))
check_laws(age, User("bob", 41), 1, 2)
```

## License

GPL-3.0-or-later.
