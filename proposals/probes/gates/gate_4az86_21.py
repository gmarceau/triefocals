"""Close gate for triefocals-4az.86.21 (soundness-audit S3): ``.field``-recorded
subscript steps (``x[k]``, int and str keys) refuse to create a missing/``None``
parent when no type form is known (``KeyError``), as ``.field`` attribute steps do.

Run: uv run python proposals/probes/gates/gate_4az86_21.py   (every line PASS, exit 0)

``at(v)`` keeps only ``type(v)`` (a bare ``Map``), so below the root nothing says
whether ``m["a"]`` is a ``Map``, a ``dict``, a ``list`` or a fixed tuple. Under a
known form (``at[T]``) creation is unchanged; ``/``, ``.key``, ``.index`` and raw
paths are unchanged. Inverts ``proposals/probes/soundness/s3_erased_root_creation.py``.
"""

from __future__ import annotations

from immutables import Map

from triefocals import at, path

from _gate import done, expect

MD = Map[str, dict[str, int]]
md: MD = Map()
ML = Map[str, list[int]]
ml: ML = Map()
MT = Map[str, tuple[int, int]]
mt: MT = Map()
MDM = Map[str, dict[str, Map[str, int]]]
mdm: MDM = Map()

# no form: .field subscripts refuse (str key, int key, fixed tuple, None parent)
expect("at(md).field(m['a']['b']).set", lambda: at(md).field(lambda m: m["a"]["b"]).set(1), KeyError)
expect("at(ml).field(m['a'][0]).set", lambda: at(ml).field(lambda m: m["a"][0]).set(1), KeyError)
expect("at(mt).field(m['a'][0]).set", lambda: at(mt).field(lambda m: m["a"][0]).set(1), KeyError)
expect(
    "None parent: at(Map(a=None)).field(m['a']['b']).set",
    lambda: at(Map(a=None)).field(lambda m: m["a"]["b"]).set(1),
    KeyError,
)
expect("at().field(m['a']['b']).set", lambda: at().field(lambda m: m["a"]["b"]).set(Map(), 1), KeyError)
# Focus.merge follows the same rule
expect(
    "at(mdm).field(m['a']['b']).merge",
    lambda: at(mdm).field(lambda m: m["a"]["b"]).merge(Map(x=1)),
    KeyError,
)
# existing parents still written; a leaf subscript still adds a key
expect(
    "existing parent",
    lambda: at(Map(a={"b": 0})).field(lambda m: m["a"]["b"]).set(1),
    Map(a={"b": 1}),
)
expect("leaf key", lambda: at(md).field(lambda m: m["a"]).set({"b": 1}), Map(a={"b": 1}))

# at[T]: the form creates the declared value
expect("at[MD] creates {}", lambda: at[MD].field(lambda m: m["a"]["b"]).set(md, 1), Map(a={"b": 1}))
expect("at[ML] creates []", lambda: at[ML].field(lambda m: m["a"][0]).set(ml, 1), Map(a=[1]))
expect("at[MT] refuses fixed tuple", lambda: at[MT].field(lambda m: m["a"][0]).set(mt, 1), KeyError)
expect(
    "at[MDM].merge creates {}",
    lambda: at[MDM](mdm).field(lambda m: m["a"]["b"]).merge(Map(x=1)),
    Map(a={"b": Map(x=1)}),
)

# / .key .index and raw paths: unchanged
expect("/ creates Map()", lambda: (at(md) / "a" / "b").set(1), Map(a=Map(b=1)))
expect(".key creates Map()", lambda: at(md).key("a").key("b").set(1), Map(a=Map(b=1)))
expect(".index creates ()", lambda: (at(ml) / "a").index(0).set(1), Map(a=(1,)))
expect("raw path creates Map()", lambda: path("a.b").set(Map(), 1), Map(a=Map(b=1)))
expect("/ merge wraps", lambda: (at(mdm) / "a" / "b").merge(Map(x=1)), Map(a=Map(b=Map(x=1))))

done()
