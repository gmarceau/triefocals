"""S7: ``merge`` deep-merges a mapping *into a record* field by field. Under the typed
overload ``merge[S](obj: S, *sources: S)`` that happens only when ``S`` (or the type
at a key) is a union of a record and a mapping, and then a field receives the
mapping's value type: ``Rec(x=5)`` with ``x: str``. ``merge_with`` then also calls
``combine`` with a field value and a mapping value of different static types.
Reachable from fully typed code; low (needs such a union at one position).
"""

from dataclasses import dataclass
from typing import assert_type

from immutables import Map

from _hole import done, hole
from triefocals import merge, merge_with


@dataclass(frozen=True)
class Rec:
    x: str = ""


U = Rec | Map[str, int]
u: U = Rec("s")
src: U = Map(x=5)


def sound(r: object) -> bool:
    return not isinstance(r, Rec) or isinstance(r.x, str)


assert_type(merge(u, src), U)
hole("merge(u, src)", lambda: merge(u, src), "Rec | Map[str, int]", sound)
seen: list[tuple[object, object]] = []


def spy(d: object, s: object) -> object:
    seen.append((d, s))
    return s


hole(
    "merge_with(u, src, combine=...)",
    lambda: merge_with(u, src, combine=spy),
    "Rec | Map[str, int]",
    sound,
)
print("  combine saw:", seen, "(a str field value and an int)")

MU = Map[str, U]
mu: MU = Map(k=Rec("s"))
hole(
    "merge(mu, Map(k=src))  (at a key)",
    lambda: merge(mu, Map(k=src)),
    "Map[str, Rec | Map[str, int]]",
    lambda r: isinstance(r, Map) and sound(r["k"]),
)

done()
