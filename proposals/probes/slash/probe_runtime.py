"""Runtime claims of slash-on-tuples-records-traversals.md, against the real library.

Run: ``uv run python proposals/probes/slash/probe_runtime.py`` (silent on success).
Each block is numbered like the proposal's claims (R1...).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

from immutables import Map

from triefocals import Lens, at
from triefocals._steps import Prop


def raises(exc: type[BaseException], f: Any) -> str:
    try:
        f()
    except exc as e:
        return f"{type(e).__name__}: {e}"
    raise AssertionError(f"expected {exc.__name__}")


# -- R1: / k builds a key step; .index(i) an index step. They are different optics.
key0: Lens[Any, Any] = at() / 0
idx0: Lens[Any, Any] = at().index(0)
assert key0.steps == (Prop(0),) and idx0.steps == (Prop(0, seq=True),)
assert key0 != idx0

# -- R2: on an EXISTING tuple the two steps read and write identically: the engine
#    dispatches on the container, seq is never consulted.
t = (10, 20, 30)
for lens in (key0, idx0):
    assert lens.get(t) == 10
    assert lens.set(t, 9) == (9, 20, 30)
    assert lens.update(t, lambda v: v + 1) == (11, 20, 30)
    assert lens.unset(t) == (20, 30)
# past the end: both pad with None (store dispatches on the tuple)
assert (at() / 4).set((1,), 9) == (1, None, None, None, 9)
assert at().index(4).set((1,), 9) == (1, None, None, None, 9)
# negative: both read from the end, both IndexError past the start on writes
assert (at() / -1).get(t) == 30 and at().index(-1).get(t) == 30
assert (at() / -1).set(t, 0) == (10, 20, 0) == at().index(-1).set(t, 0)
assert "IndexError" in raises(IndexError, lambda: (at() / -9).set(t, 0))
assert "IndexError" in raises(IndexError, lambda: at().index(-9).set(t, 0))

# -- R3: they differ ONLY when the tuple itself is missing (or None) and a write
#    must create it. The step AFTER the missing child decides what it becomes.
s: Map[str, Any] = Map()
assert (at() / "xs" / 0).set(s, "a") == Map(xs=Map({0: "a"}))  # Map, not a tuple
assert (at() / "xs").index(0).set(s, "a") == Map(xs=("a",))
assert (at() / "xs" / 2).set(s, "a") == Map(xs=Map({2: "a"}))
assert (at() / "xs").index(2).set(s, "a") == Map(xs=(None, None, "a"))
assert (at() / "xs" / 0).set(Map(xs=None), "a") == Map(xs=Map({0: "a"}))
# negative on a missing tuple: the key step plants key -1, the index step raises
assert (at() / "xs" / -1).set(s, "a") == Map(xs=Map({-1: "a"}))
assert "IndexError" in raises(IndexError, lambda: (at() / "xs").index(-1).set(s, "a"))
# update with default= creates too
assert (at() / "xs" / 0).update(s, lambda v: v, default="d") == Map(xs=Map({0: "d"}))

# -- R4: the reverse hazard: an INDEX step on a Map[int, V] focus. Existing Map: fine
#    (key lookup); missing Map: created as a tuple, None-padded.
m: Map[int, str] = Map({3: "c"})
assert at().index(3).get(m) == "c" and at().index(3).set(m, "z") == Map({3: "z"})
assert (at() / "slots").index(3).set(s, "z") == Map(slots=(None, None, None, "z"))
# ...and the key step is the right one for Map[int, V] (LC 1396, LC 0432, LC 0146)
assert (at() / "slots" / 3).set(s, "z") == Map(slots=Map({3: "z"}))
# LC 0432's shape: an int key step creates the missing parent of the next step
assert (at() / "buckets" / 5 / "keys").set(s, 1) == Map(buckets=Map({5: Map(keys=1)}))

# -- R5: .field records an int subscript as an INDEX (documented caveat).
@dataclass(frozen=True)
class Box:
    xs: tuple[str, ...] = ()
    slots: Map[int, str] = Map()

assert at[Box].field(lambda b: b.xs[0]).steps[-1] == Prop(0, seq=True)
assert at[Box].field(lambda b: b.slots[0]).steps[-1] == Prop(0, seq=True)  # index step on a Map!

# -- R6: / "name" on a record focus: works at runtime (getattr / copy.replace).
@dataclass(frozen=True)
class Addr:
    city: str

class P(NamedTuple):
    x: int
    y: int

a = Addr("Paris")
city: Lens[Any, Any] = at() / "city"
assert city.get(a) == "Paris" and city.set(a, "Oslo") == Addr("Oslo")
assert "TypeError" in raises(TypeError, lambda: city.unset(a))
assert (at() / "x").set(P(1, 2), 5) == P(5, 2)
assert (at() / 1).set(P(1, 2), 5) == P(1, 5)  # int on a namedtuple: positional field
# a Map focus and a record focus take the same step: one Prop, dispatched at op time
assert (at() / "city").get(Map(city="Rome")) == "Rome"
# an unknown field: reads miss, writes raise the raw __init__/replace TypeError (G4)
assert (at() / "zip").get(a, None) is None
assert "TypeError" in raises(TypeError, lambda: (at() / "zip").set(a, "75"))
# .field is the typed spelling and builds the very same step
assert at[Addr].field(lambda x: x.city).steps == city.steps

# -- R7: the typed lens refuses a record at TYPE level only; runtime is identical.
assert (at[Addr] / "city").get(a) == "Paris"  # type: ignore[operator]

print("ok")
