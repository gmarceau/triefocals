"""S6: ``Combine = Callable[[Any, Any], Any]``. ``merge_with``'s typed overload (and
``Focus.merge_with``) returns ``S`` whatever ``combine`` returns; an unannotated
lambda's result type is inferred from ``Any`` arguments, so ``lambda d, s: str(d)``
type-checks and a ``str`` lands in an ``int`` slot. Decided in Q4 / 4az.69 as
"trusted"; pinned here because the user wrote no ``Any``.
"""

from typing import assert_type

from immutables import Map

from _hole import done, hole
from triefocals import at, merge_with

M = Map[str, int]
m: M = Map(a=1)


def ints(r: object) -> bool:
    return isinstance(r, Map) and all(isinstance(v, int) for v in r.values())


assert_type(merge_with(m, m, combine=lambda d, s: str(d)), M)
hole(
    "merge_with(m, m, combine=lambda d, s: str(d))",
    lambda: merge_with(m, m, combine=lambda d, s: str(d)),
    "Map[str, int]",
    ints,
)
MM = Map[str, Map[str, int]]
mm: MM = Map(a=Map(x=1))
assert_type((at(mm) / "a").merge_with(Map(x=2), combine=lambda d, s: [d, s]), MM)
hole(
    "(at(mm) / 'a').merge_with(Map(x=2), combine=lambda d, s: [d, s])",
    lambda: (at(mm) / "a").merge_with(Map(x=2), combine=lambda d, s: [d, s]),
    "Map[str, Map[str, int]]",
    lambda r: isinstance(r, Map) and ints(r["a"]),
)

done()
