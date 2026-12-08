"""S5: updaters are called by arity, and pydash's ``getargcount`` counts optional
positional parameters. A fully annotated ``def scale(v: int, factor: int = 2) -> int``
matches the 1-argument overload ``Callable[[int], int]``, but triefocals calls
``scale(v, key)``: ``1 * "a"`` is ``"a"``, written into an ``int`` slot of a result
typed ``S``. The callback agrees with its own types; triefocals passes it a value
of the wrong type (the soundness rule's "keep its own side").
"""

from typing import assert_type

from immutables import Map

from _hole import done, hole
from triefocals import at

M = Map[str, int]
m: M = Map(a=1)


def scale(v: int, factor: int = 2) -> int:
    return v * factor


def ints(r: object) -> bool:
    return isinstance(r, Map) and all(isinstance(v, int) for v in r.values())


assert_type((at(m) / "a").update(scale), M)
hole(
    "(at(m) / 'a').update(scale)",
    lambda: (at(m) / "a").update(scale),
    "Map[str, int]",
    ints,
)
hole(
    "(at[M] / 'a').update(m, scale)",
    lambda: (at[M] / "a").update(m, scale),
    "Map[str, int]",
    ints,
)

done()
