"""Close gate for triefocals-4az.86.33: the form walk descends into a TypedDict's
field hints (``get_type_hints`` strips ``Required``/``NotRequired``), as for records.
Below a TypedDict field the declared form is known, so (a) creation follows it
(``dict[str, int]`` -> ``{}``; a nested TypedDict is never created -> ``KeyError``);
(b) removal below it follows the 86.20 rule by that form; (c) raw-path creation (a ``Map``)
is checked against it; (d) a ``.field`` subscript step creates the declared ``{}``. A key that
is not a field of the TypedDict gives no form, as before.

Run: uv run python proposals/probes/gates/gate_4az86_33.py   (every line PASS, exit 0)
"""

from __future__ import annotations

from typing import Any, NotRequired, TypedDict

from immutables import Map

from triefocals import at

from _gate import done, expect


class Inner(TypedDict):
    k: int


class Outer(TypedDict):
    i: Inner


class Outer2(TypedDict):
    d: dict[str, int]
    n: NotRequired[dict[str, int]]


O: Any = at[Outer]
O2: Any = at[Outer2]

# (a) creation follows the field's declared form
expect("a1 (O / 'i' / 'k').set({}, 1)", lambda: (O / "i" / "k").set({}, 1), KeyError)
expect("a2 (O2 / 'd' / 'x').set({}, 1)", lambda: (O2 / "d" / "x").set({}, 1), {"d": {"x": 1}})
expect("a3 type of created level", lambda: type((O2 / "d" / "x").set({}, 1)["d"]), dict)
expect("a4 NotRequired field (O2 / 'n' / 'x').set({}, 1)", lambda: type((O2 / "n" / "x").set({}, 1)["n"]), dict)
# (b) removal below a dict[str, int] field deletes (a non-TypedDict mapping)
expect("b1 (O2 / 'd' / 'x').unset", lambda: (O2 / "d" / "x").unset({"d": {"x": 1, "y": 2}}), {"d": {"y": 2}})
# (c) raw-path creation (always Map) is checked against the field's form
expect("c1 (O2 // 'd.x').set({}, 1)", lambda: (O2 // "d.x").set({}, 1), TypeError, "raw path creates Map|dict[str, int]")
expect("c2 (O // 'i.k').set({}, 1)", lambda: (O // "i.k").set({}, 1), TypeError, "raw path creates")
# (d) .field subscript steps create the declared {}
expect(
    "d1 at[Outer2].field(o['d']['x']).set({}, 1)",
    lambda: at[Outer2].field(lambda o: o["d"]["x"]).set({}, 1),  # type: ignore[typeddict-item]
    {"d": {"x": 1}},
)
# reads unchanged
expect("r1 (O / 'i' / 'k').get", lambda: (O / "i" / "k").get({"i": {"k": 3}}), 3)
expect("r2 (O2 / 'd' / 'x').get", lambda: (O2 / "d" / "x").get({"d": {"x": 4}}), 4)
expect("r3 at[Outer](o).get()", lambda: at[Outer]({"i": {"k": 3}}).get(), {"i": {"k": 3}})
# a key that is no field of the TypedDict: no form, as before (Map created)
expect("u1 (O2 / 'zz' / 'x').set({}, 1)", lambda: (O2 / "zz" / "x").set({}, 1), {"zz": Map(x=1)})

done()
