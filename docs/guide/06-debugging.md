# Debugging: printing lenses and data

When a read raises or a write lands somewhere you did not expect, the first
thing you want is to see the path and the data. This
page shows what helps: the printed form of a lens and of a `Focus`, the `KeyError`
that says which path was missing, and a printer that lays out nested `Map`
data so that you can read it. Read [Lenses](03-lenses.md) first.

## How a lens prints

A *lens* is a path stored as a typeful value, and it prints like one: as the
builder chain that makes it. What you see in a debugger or a log is code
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

A `Focus`, which `at(v)` starts, is a lens together with the value `v` it
reads. It prints as `at(<value>)` followed by the chain, with the value on one line and
cut short with `...` when it is long. A `KeyError` from a lens carries the
chain as its message, which says which path was missing:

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

The default repr of an `immutables.Map` is hard to read once the data is
nested: it is one long line, with `immutables.Map(...)` at every level.
`pformat` and `pprint` print it the way the standard library's `pprint` prints
`dict` and `list` data: `Map({...})`, keys sorted, wrapped and indented to fit
`width` (80 by default), and cut off with `...` below `depth`. Nothing global
changes: `Map` keeps its own repr.

```python
from immutables import Map

from triefocals import pformat, set_

m = set_(Map(), "users[0].name", "sofia")
m = set_(m, "users[0].tags", ("admin", "ops"))
m = set_(m, "users[1].name", "kwame")
m = set_(m, "settings.theme", "dark")

assert repr(m).startswith("immutables.Map({")  # one line, unchanged
assert pformat(m) == """\
Map({'settings': Map({'theme': 'dark'}),
     'users': (Map({'name': 'sofia', 'tags': ('admin', 'ops')}),
               Map({'name': 'kwame'}))})"""
assert pformat(m, depth=2) == (
    "Map({'settings': Map({'theme': 'dark'}), 'users': (Map({...}), Map({...}))})"
)
```

Next: [Integrations](07-integrations.md).
