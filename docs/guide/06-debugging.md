# Debugging: printing lenses and data

When a read raises or a write lands somewhere you did not expect, the first
thing you want is to see the path and the data. After this page you will be
able to read the printed form of a lens and of a `Focus`, tell from a
`KeyError` which path was missing, and print nested `Map` data in a layout you
can read. It assumes [Lenses](03-lenses.md).

## How a lens prints

A *lens* is a path stored as a typeful value: it can read one spot inside a bigger
value, and build a new value with that spot changed. A lens prints as the
builder chain that makes it, so what you see in a debugger or a log is code
you can paste back.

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

- `/` prints as `.key(...)`, or as `.getitem(...)` for an int key, which
  creates differently.
- `//` prints as `.path(...)`.
- A record attribute prints as `.attr(...)`.
- A key is printed as the one key it is, so a key with a dot in it is
  `.key('a.b')`, never escaped.

For lenses built from keys, paths, and attributes, `eval(repr(lens)) == lens`.
That only promises an equal lens, and equal lenses may write differently (see
[Lenses](03-lenses.md#typed-lenses)). A `.field` attribute step prints as
`.attr(...)`, so `eval(repr(lens))` above reads like `lens`, but its writes
raise `TypeError`.

## How a `Focus` prints, and what a `KeyError` says

A `Focus` is a lens with its value already attached: `at(v)` starts one. It
prints as `at(<value>)` followed by the chain, with the value on one line and
cut short with `...` when it is long. A `KeyError` from a lens carries the
chain, so the message says which path was missing:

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

## Printing nested data: `pformat` and `pprint`

Nested data has the opposite problem: the default repr of an `immutables.Map`
is one long line, with `immutables.Map(...)` at every level. `pformat` and
`pprint` print it the way the standard library's `pprint` prints `dict` and
`list` data: `Map({...})`, keys sorted, wrapped and indented to fit `width`
(80 by default), and cut off with `...` below `depth`. Nothing global changes:
`Map` keeps its own repr.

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

Next: [Integrations](07-integrations.md).
