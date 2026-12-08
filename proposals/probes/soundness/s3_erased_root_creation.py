"""S3: ``at(v)`` erases the type arguments of a generic root (``root = type(v)``,
e.g. bare ``Map``), so below it a write creates what the *step* asks for. That is
sound for ``/``, ``.key`` and ``.index`` (their self-types prove a ``Map`` / a
variadic tuple, modulo S1), but ``.field`` subscripts can step into a ``dict``,
``list`` or fixed tuple level, which then gets a ``Map()`` or ``()``. ``Focus.merge``
wraps sources the same way. ``at[T]`` (form kept) creates the declared value, so the
two spellings disagree. Reachable from fully typed code. Broader than 4az.86.13 (2),
which covers only the int subscript.
"""

from typing import assert_type

from immutables import Map

from _hole import done, hole
from triefocals import Focus, at

MD = Map[str, dict[str, int]]
md: MD = Map()
assert_type(at(md).field(lambda m: m["a"]["b"]), Focus[MD, int])
hole(
    "at(md).field(lambda m: m['a']['b']).set(1)",
    lambda: at(md).field(lambda m: m["a"]["b"]).set(1),
    "Map[str, dict[str, int]]",
    lambda r: isinstance(r, Map) and isinstance(r["a"], dict),
)
print("  contrast at[MD]:", at[MD].field(lambda m: m["a"]["b"]).set(md, 1))

ML = Map[str, list[int]]
ml: ML = Map()
hole(
    "at(ml).field(lambda m: m['a'][0]).set(1)",
    lambda: at(ml).field(lambda m: m["a"][0]).set(1),
    "Map[str, list[int]]",
    lambda r: isinstance(r, Map) and isinstance(r["a"], list),
)

MT = Map[str, tuple[int, int]]
mt: MT = Map()
assert_type(at(mt).field(lambda m: m["a"][0]), Focus[MT, int])  # precise, no S1 join
hole(
    "at(mt).field(lambda m: m['a'][0]).set(1)",
    lambda: at(mt).field(lambda m: m["a"][0]).set(1),
    "Map[str, tuple[int, int]]",
    lambda r: isinstance(r, Map) and len(r["a"]) == 2,
)
hole(
    "(at(mt) / 'a').index(0).set(1)  (S1 + S3)",
    lambda: (at(mt) / "a").index(0).set(1),
    "Map[str, tuple[int, int]]",
    lambda r: isinstance(r, Map) and len(r["a"]) == 2,
)

MDM = Map[str, dict[str, Map[str, int]]]
mdm: MDM = Map()
hole(
    "at(mdm).field(lambda m: m['a']['b']).merge(Map(x=1))",
    lambda: at(mdm).field(lambda m: m["a"]["b"]).merge(Map(x=1)),
    "Map[str, dict[str, Map[str, int]]]",
    lambda r: isinstance(r, Map) and isinstance(r["a"], dict),
)

done()
