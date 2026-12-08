"""Close gate for triefocals-4az.86.6: Lens.__call__ binds a value (at[T](v)); at(v)
uses type(v) as its form (sound-creation.md Q2).

Run: uv run python proposals/probes/gates/gate_4az86_6.py   (every line PASS, exit 0)
Static half: uv run mypy --strict proposals/probes/gates/gate_4az86_6_typing.py
Ordered after triefocals-4az.86.5 (decided 2026-12-08): once an int / without a form
refuses, B3 passes only if the bound form really reaches the walk. B5 pins existing
behaviour (at(v) already keeps type(v) as its root); it must keep passing after 86.5.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from immutables import Map

from triefocals import at
from triefocals._focus import Focus

from _gate import done, expect

M = Map[str, Map[int, str]]


@dataclass(frozen=True)
class Outer:
    m: Map[str, Map[int, str]] = field(default_factory=Map)


expect("B1 at[T](v) is a Focus on v", lambda: (type(at[M](Map())).__name__, at[M](Map(a=Map())).get()), ("Focus", Map(a=Map())))
leg = at[Map[str, Map[str, int]]] / "a" / "b"
expect("B2 a reusable lens bound to a value", lambda: leg(Map()).set(1), Map(a=Map(b=1)))
expect("B3 the bound form drives creation", lambda: (at[M](Map()) / "a" / 0).set("x"), Map(a=Map({0: "x"})))
expect("B4 a bound lens keeps its steps", lambda: isinstance(leg(Map()), Focus) and leg(Map(a=Map(b=2))).get() == 2, True)
# at(v): form = type(v); a record root's field annotations are a full form
expect("B5 at(record) walks type(v)", lambda: (at(Outer()).field(lambda o: o.m) / "a" / 0).set("x"), Outer(m=Map(a=Map({0: "x"}))))
done()
