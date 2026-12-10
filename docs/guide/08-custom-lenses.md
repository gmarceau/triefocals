# Custom lenses and the lens laws

The builders of the earlier pages reach into mappings, sequences, and
records. For a spot they cannot reach, `Lens.of` builds a lens from
two functions of your own, and `check_laws` tests that the two agree. Here you
write such a lens, then test it. Nothing else in the guide depends on this
page. The page itself depends on [Lenses](03-lenses.md).

## `Lens.of`: a lens from a getter and a setter

A *lens* is a typeful value that can do two things: read one spot inside a
bigger value, its *focus*, and build a new value with that spot changed.

`Lens.of(get, set)` builds a lens from exactly those two, a getter and a
setter, for a focus the builders cannot reach. Here that is an attribute of a plain class, which has no
`__replace__`, so `.field` cannot write it:

```python
from immutables import Map

from triefocals import Lens, at


class Account:  # a plain class: no __replace__, so .field cannot write it
    def __init__(self, balances: Map[str, int]) -> None:
        self.balances = balances

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Account) and other.balances == self.balances


balances = Lens[Account, Map[str, int]].of(lambda a: a.balances, lambda a, b: Account(b))
usd = balances.then(at[Map[str, int]].key("usd"))  # Lens[Account, int]
acct = Account(Map(usd=10))
assert usd.update(acct, lambda n: n * 2) == Account(Map(usd=20))
```

- The getter signals a missing focus by raising `KeyError`.
- Spell out the type, as in `Lens[Account, Map[str, int]]`, since mypy cannot
  infer it from lambdas.
- A custom lens composes like any other.
- The *source* of a lens is the value it reads from, the `Account` here. A
  custom lens cannot create a missing source, and it cannot unset a present
  focus, which raises `TypeError`. An absent focus gives back `s`, like any
  missing path. [Sharp edges](../sharp-edges.md#creating-or-removing-through-a-custom-lens)
  has the reason and what to do instead.

## The lens laws: `check_laws`

A getter and a setter written apart can disagree.
`triefocals.testing.check_laws(lens, s, a, b)` asserts the lens laws on sample
values, which catches that:

- get-set: setting what you got gives back `s` itself;
- set-get: you get what you set;
- set-set: the second set wins.

Pick `a` and `b` distinct from each other and from the current focus.

```python
import pytest
from immutables import Map

from triefocals import Lens, at
from triefocals.testing import check_laws


class Account:
    def __init__(self, balances: Map[str, int]) -> None:
        self.balances = balances

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Account) and other.balances == self.balances


balances = Lens[Account, Map[str, int]].of(lambda a: a.balances, lambda a, b: Account(b))
usd = balances.then(at[Map[str, int]].key("usd"))
acct = Account(Map(usd=10))
check_laws(usd, acct, 1, 2)

# a setter that doesn't store what it is given breaks set-get
clamped = Lens[Account, int].of(
    lambda a: a.balances["usd"], lambda a, n: Account(a.balances.set("usd", max(n, 0)))
)
with pytest.raises(AssertionError, match="set-get"):
    check_laws(clamped, acct, -1, 5)
```

This is the last page of the guide. Beside it,
[Differences from pydash](../differences-from-pydash.md) lists what changes
for a pydash user, and [Sharp edges](../sharp-edges.md) collects what
triefocals refuses and what may surprise you.
