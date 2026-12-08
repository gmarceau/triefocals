"""Close gate for triefocals-4az.76 (typed creation of missing levels), as amended by
triefocals-4az.77 (proposals/sound-creation.md, decided 2026-12-08).

Run: uv run python proposals/probes/creation/gate_4az76.py
Every line must print PASS (exit status 1 otherwise). On 6413d0c, 8 of 16 FAIL:
E1, E1b, E3b, E4, E6, E7, E7d, E9 change behaviour; the PASS lines pin what must
not regress (E8 passes today only because `/ 0` creates Map() without a form; after
triefocals-4az.86.5 it must pass through the form).
"""

from __future__ import annotations

import sys
from typing import NamedTuple
from immutables import Map
import triefocals as tf
from triefocals import at

class Rec(NamedTuple):
    x: Map[str, int] = Map()
class Strict(NamedTuple):
    x: Map[str, int]

FAILED: list[str] = []


def expect(name: str, f: object, want: object) -> None:
    try:
        got = f()  # type: ignore[operator]
    except Exception as e:
        got = type(e)
    ok = got == want
    print(("PASS" if ok else "FAIL"), name, "| got", got, "| want", want)
    if not ok:
        FAILED.append(name)

expect("E1 record with defaults created", lambda: tf.set_(Map(), (at[Map[str, Rec]] / "b").field(lambda r: r.x), Map(k=2)), Map(b=Rec(x=Map(k=2))))
# union pick: mypy needs narrowing for .field on Rec | None; at runtime [3] picks Rec
expect("E1b None level, union form picks Rec", lambda: tf.set_(Map(b=None), (at[Map[str, Rec | None]] / "b").field(lambda r: r.x), Map(k=2)), Map(b=Rec(x=Map(k=2))))  # type: ignore[union-attr]
expect("E2 record without defaults refuses", lambda: tf.set_(Map(), (at[Map[str, Strict]] / "b").field(lambda r: r.x), Map(k=2)), KeyError)
expect("E3 tuple append", lambda: tf.set_(Map(), (at[Map[str, tuple[int, ...]]] / "a").index(0), 9), Map(a=(9,)))
expect("E3b no padding", lambda: tf.set_(Map(a=(1,)), (at[Map[str, tuple[int, ...]]] / "a").index(3), 9), IndexError)
expect("E4 fixed tuple refuses", lambda: tf.set_(Map(), (at[Map[str, tuple[int, str]]] / "a").index(0), 1), KeyError)
expect("E4b tuple[X] at 0 creates", lambda: tf.set_(Map(), (at[Map[str, tuple[int]]] / "a").index(0), 1), Map(a=(1,)))
expect("E5 Map[int, V] under a form", lambda: tf.set_(Map(), at[Map[str, Map[int, str]]] / "a" / 0, "x"), Map(a=Map({0: "x"})))
type Recs = Map[str, Rec]
expect("E6 PEP 695 alias form", lambda: tf.set_(Map(), (at[Recs] / "b").field(lambda r: r.x), Map(k=2)), Map(b=Rec(x=Map(k=2))))
expect("E7 Q8 raw path disagrees with form", lambda: tf.set_(Map(), at[Map[str, Map[int, str]]] // "a[0]", "x"), TypeError)
expect("E7b raw path, no form: pydash", lambda: tf.set_(Map(), at() // "a[0]", "x"), Map(a=("x",)))
expect("E7c raw path agrees with form", lambda: tf.set_(Map(), at[Map[str, tuple[int, ...]]] // "a[0]", 1), Map(a=(1,)))
expect("E7d raw padding, element excludes None", lambda: tf.set_(Map(), at[Map[str, tuple[int, ...]]] // "a[2]", 1), TypeError)
expect("E7e raw padding, element admits None", lambda: tf.set_(Map(), at[Map[str, tuple[int | None, ...]]] // "a[2]", 1), Map(a=(None, None, 1)))
expect("E8 typed step after raw uses the form", lambda: tf.set_(Map(), (at[Map[str, Map[int, str]]] // "a") / 0, "x"), Map(a=Map({0: "x"})))
expect("E9 update(default=) creates from the form", lambda: tf.update(Map(), (at[Map[str, Rec]] / "b").field(lambda r: r.x), lambda m: m.set("k", 1), default=Map()), Map(b=Rec(x=Map(k=1))))


sys.exit(1 if FAILED else 0)
