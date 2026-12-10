# Updating a value where it lives: `at(v)`

A lens is a typeful path to keep and reuse. Many updates need less than that: one
change, right where a value lives, such as an attribute of `self`. After this
page you will be able to write that update in one line with `at(v)`, give it a
full type when it needs one, and know what `at(v)` refuses and why. It assumes
[Lenses](03-lenses.md).

## Start from the value

A *lens* is a path stored as a typeful value: it can read one spot inside a bigger
value, and build a new value with that spot changed. The spot it points at is
its *focus*.

To update one value right where it is, bind the value instead: `at(v)` is a
`Focus` on `v`, which is a lens with its value already attached. You narrow it
with the same `/`, `//`, and builders as a lens. Its reads return the focus,
and **its writes return the new `v`**, so a write is an assignment back to
where `v` came from. The types come from `v`'s declared type, so `/` checks
keys as on `at[T]`.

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

Each method names the place once, `at(self.legs) / start / end`, and then says
what to do there.

## Reads, writes, and the old value

`get`, `has`, `set`, `update`, `unset`, and `pop` are the lens methods with the
value filled in: `f.get()` is `f.lens.get(f.obj)`, and `f.pop()` returns
`(value, new_v)`.

These writes are *persistent* (functional-style): a value is never changed in
place, a write gives you a new value, and the old one is still there,
unchanged. A `Focus` keeps the value it was built from, so after a write build
a new one from the new value.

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

## Giving the full type: `at[T](v)`

A write through a missing level, a container on the way to the focus that is
not there yet, has to create it. `at(v)` creates missing levels from
`type(v)`. For a *record*, a value with named fields such as a dataclass, that
is its full declaration. For a `Map` or a `tuple` it is only the kind of
container, so an `int` step below it can't tell a `Map[int, V]` from a tuple.

To give the full type, call a lens on the value: `at[T](v)` is a `Focus` on
`v` whose type is `T`, and mypy checks that `v` is a `T`. Any lens binds the
same way, so a reusable lens can also be used this way:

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

At runtime `at[T](v)` checks only what is cheap. `v` must be an instance of
the class `T` stands for: `at[Rows]({})` raises `TypeError`, because a `dict`
is not a `Map`. What `v` holds inside is not validated.

## What `at(v)` refuses

`at(v)` takes a value. It never takes a type, which is spelled `at[T]`, or a
path, which is spelled `at // p`. Both raise `TypeError`. Likewise `at[...]`
refuses a value (spell that `at(v)`) and a tuple of types (spell that
`at[tuple[int, str]]`).

`at(v)` also refuses a `str`, an `int`, or a `list` as the value. Because
`at("grid")` is such an easy slip for `at // "grid"`, an argument of one of
these types is read as a misspelled path and refused, even when you meant it
as the value. This happens at runtime only: mypy accepts the call.

That costs little. A `str` or an `int` has nothing inside to focus, and for a
sequence there are three ways forward:

- Keep it a `tuple`, as persistent data should be. `at(v)` takes a tuple, and
  `.index(i)` steps into it with its element type.
- For a `list` you can't convert, call the functions on raw paths. A *raw
  path* is a pydash path: a string such as `"[0].count"`, or a list of keys.
  `set_(xs, 0, v)` or `update(xs, "[0].count", f)` return a new list, and
  `xs` is left alone.
- A list *inside* the value is fine: `at(m) // "xs[0]"` reaches into it. Like
  any raw path, it is untyped.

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

Next: [Merge and omit](05-merge-omit.md).
