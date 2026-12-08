"""Close gate for triefocals-4az.86.5: item-step creation hints (sound-creation.md Q1).

Run: uv run python proposals/probes/gates/gate_4az86_5.py   (every line PASS, exit 0)
Static half: uv run mypy --strict proposals/probes/gates/gate_4az86_5_typing.py
"""

from __future__ import annotations

from immutables import Map

import triefocals as tf
from triefocals import at

from _gate import done, expect

m: Map[str, Map[int, str]] = Map()  # at(m): form = bare Map, nothing below the root
t: Map[str, tuple[str, ...]] = Map()
mm: Map[str, Map[str, int]] = Map()
NO_FORM = "KeyError message names the fixes"

# hinted names create their family without a form
expect("H1 .key creates Map()", lambda: (at(m) / "a").key(0).set("x"), Map(a=Map({0: "x"})))
expect("H2 .index creates ()", lambda: (at(t) / "a").index(0).set("x"), Map(a=("x",)))
# un-hinted names: a non-int key creates Map(), an int key refuses, the same way for both
expect("H3 / str creates Map()", lambda: (at(mm) / "a" / "b").set(1), Map(a=Map(b=1)))
expect("H4 / int refuses", lambda: (at(m) / "a" / 0).set("x"), KeyError, ".key|.index|at[")
expect(
    "H5 .getitem int refuses the same way",
    lambda: (at(m) / "a").getitem(0).set("x"),  # .getitem lands with 4az.71
    KeyError,
    ".key|.index|at[",
)
expect("H6 .getitem str creates Map()", lambda: (at(mm) / "a").getitem("b").set(1), Map(a=Map(b=1)))
# a form always wins
expect("H7 form decides an int /", lambda: tf.set_(Map(), at[Map[str, Map[int, str]]] / "a" / 0, "x"), Map(a=Map({0: "x"})))
# reads unchanged
expect("H8 reads: .key == /", lambda: (at(Map(a=Map({0: "x"}))) / "a").key(0).get(), "x")
expect("H9 reads: .index on a tuple", lambda: (at(Map(a=("x",))) / "a").index(0).get(), "x")
# existing containers are used as they are (no creation, no refusal)
expect("H10 / int into an existing Map", lambda: (at(Map(a=Map({1: "z"}))) / "a" / 0).set("x"), Map(a=Map({0: "x", 1: "z"})))
done()
