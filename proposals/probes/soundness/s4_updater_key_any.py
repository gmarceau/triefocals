"""S4: the 2- and 3-argument updater overloads type ``key`` and ``parent`` as ``Any``
(``Callable[[A, Any], A]``, ``Callable[[A, Any, Any], A]``) on ``Lens``/``Focus``/
``Traversal.update`` and ``tf.update`` with a lens. An unannotated lambda that
returns the key or the parent type-checks as returning ``A``, and the result is
still typed ``S``. The user wrote no ``Any``: the lambda agrees with the static type
triefocals gave it. Their real types are ``Hashable | None`` and ``object``.
"""

from typing import assert_type

from immutables import Map

from _hole import done, hole
from triefocals import at, update

M = Map[str, int]
m: M = Map(a=1)


def ints(r: object) -> bool:
    return isinstance(r, Map) and all(isinstance(v, int) for v in r.values())


assert_type((at(m) / "a").update(lambda v, k: k), M)
assert_type(update(m, at[M] / "a", lambda v, k, p: p), M)
hole(
    "(at(m) / 'a').update(lambda v, k: k)",
    lambda: (at(m) / "a").update(lambda v, k: k),
    "Map[str, int]",
    ints,
)
hole(
    "(at[M] / 'a').update(m, lambda v, k: k)",
    lambda: (at[M] / "a").update(m, lambda v, k: k),
    "Map[str, int]",
    ints,
)
hole(
    "update(m, at[M] / 'a', lambda v, k, p: p)",
    lambda: update(m, at[M] / "a", lambda v, k, p: p),
    "Map[str, int]",
    ints,
)

done()
