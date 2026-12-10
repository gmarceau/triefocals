"""Close gate for triefocals-4az.86.35 (86.32 review, decisions 1, 2 and 7):

* ``.attr`` keeps reads; every write through it raises ``TypeError``;
* a ``.field`` function that calls something (``getattr``) records a lens whose
  writes raise ``TypeError``; a plain ``.field(lambda r: r.x)`` still writes;
* ``at / l`` is ``l`` (root kept), so a fold from ``at`` creates what the
  hand-written chain creates.

Run: uv run python proposals/probes/gates/gate_4az86_35.py   (every line PASS, exit 0)
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import reduce
from operator import truediv
from typing import Any

from immutables import Map

import triefocals as tf
from triefocals import at

from _gate import done, expect


@dataclass(frozen=True)
class Rec:
    x: int = 0
    m: Map[str, int] = Map()


@dataclass(frozen=True)
class Opt:
    x: int | None = 1


ATTR = "cannot write through .attr('x')|write with .field(lambda r: r.x)"
FIELD = "cannot write through .field(|calls something"
name = "x"

# decision 1/2: .attr reads, refuses every write
expect("A1 .attr get", lambda: at[Rec].attr("x").get(Rec(x=3)), 3)
expect("A2 .attr has", lambda: at(Rec()).attr("x").has(), True)
expect("A3 .attr set", lambda: at[Rec].attr("x").set(Rec(), 3), TypeError, ATTR)
expect("A4 .attr update default=", lambda: at[Rec].attr("x").update(Rec(), lambda v: v, default=0), TypeError, ATTR)
expect("A5 .attr unset", lambda: at[Opt].attr("x").unset(Opt()), TypeError, ATTR)
expect("A6 .attr pop", lambda: at[Opt].attr("x").pop(Opt(), default=None), TypeError, ATTR)
expect("A7 omit .attr", lambda: tf.omit(Opt(), at[Opt].attr("x")), TypeError, ATTR)
expect("A8 Focus.attr merge", lambda: at(Rec()).attr("m").merge(Map(a=1)), TypeError, "cannot write through .attr('m')")
expect("A9 .attr missing parent: refused before the data", lambda: (at() / "a").attr("x").set(Map(), 1), TypeError, ATTR)
expect("A10 .attr == .field", lambda: at[Rec].attr("x") == at[Rec].field(lambda r: r.x), True)

# the getattr loophole
expect("F1 getattr .field get", lambda: at[Rec].field(lambda q: getattr(q, name)).get(Rec(x=2)), 2)
expect("F2 getattr .field set", lambda: at[Rec].field(lambda q: getattr(q, name)).set(Rec(), "str"), TypeError, FIELD)
expect("F3 plain .field set", lambda: at[Rec].field(lambda r: r.x).set(Rec(), 3), Rec(x=3))

# decision 7: at / l is l
L: Any = (at[Map[str, dict[str, int]]] / "a").field(lambda d: d["b"])
expect("I1 at / l is l", lambda: (at / L) is L, True)
expect("I2 (at / l).set creates as l declares", lambda: type((at / L).set(Map(), 1)["a"]), dict)
expect("I3 at() / l keeps l's root", lambda: (at() / L).root == L.root, True)
l1 = at[Map[str, dict[str, int]]] / "a"
l2 = at[dict[str, int]].field(lambda d: d["b"])
expect("I4 reduce(truediv, [l1, l2], at) == l1 / l2", lambda: reduce(truediv, [l1, l2], at) == l1 / l2, True)
expect("I5 the fold creates the declared dict", lambda: reduce(truediv, [l1, l2], at).set(Map(), 1), Map(a={"b": 1}))

done()
