"""Probe for triefocals-4az.64: unset on an absent Lens.of focus vs other missing foci.

Run: uv run python proposals/probes/unset_missing_lens_of.py
"""

from dataclasses import dataclass

import pydash
from immutables import Map

import triefocals as tf
from triefocals import Lens, at

K = Lens.of(lambda m: m["k"], lambda m, v: m.set("k", v), name="k")
L = at().key("a").then(K)


@dataclass(frozen=True)
class P:
    x: int


def show(label: str, thunk: object) -> None:
    try:
        r = thunk()  # type: ignore[operator]
        print(f"{label:52} -> {r!r}")
    except Exception as e:  # noqa: BLE001
        print(f"{label:52} -> {type(e).__name__}: {e}")


print("# Lens.of focus")
show("L.unset(Map(a=Map()))         [absent focus]", lambda: L.unset(Map(a=Map())))
show("tf.unset(Map(a=Map()), L)     [absent focus]", lambda: tf.unset(Map(a=Map()), L))
show("L.unset(Map())                [missing intermediate]", lambda: L.unset(Map()))
show("L.unset(Map(a=None))          [None intermediate]", lambda: L.unset(Map(a=None)))
show("L.unset(Map(a=Map(k=1)))      [present focus]", lambda: L.unset(Map(a=Map(k=1))))
show("L.pop(Map(a=Map()), None)     [absent focus]", lambda: L.pop(Map(a=Map()), None))
show("L.pop(Map(a=Map(k=1)))        [present focus]", lambda: L.pop(Map(a=Map(k=1))))
show("L.get(Map(a=Map()))           [absent focus]", lambda: L.get(Map(a=Map())))
show("L.has(Map(a=Map()))           [absent focus]", lambda: L.has(Map(a=Map())))

print("# record fields (raw .attr)")
show("tf.unset(Map(a=P(1)), 'a.x')  [present field]", lambda: tf.unset(Map(a=P(1)), "a.x"))
show("tf.unset(Map(a=P(1)), 'a.y')  [absent attr]", lambda: tf.unset(Map(a=P(1)), "a.y"))
show("tf.unset(Map(), 'a.count')    [missing intermediate]", lambda: tf.unset(Map(), "a.count"))

print("# pydash parity")
d = {"a": {}}
show("pydash.unset({'a': {}}, 'a.k') [absent]", lambda: (pydash.unset(d, "a.k"), d))

print("# candidate fix: Custom.over honours Step.over's contract (DELETE of MISSING -> obj)")
from triefocals import _steps  # noqa: E402

_orig = _steps.Custom.over


def _patched(self, obj, k, ctx):  # type: ignore[no-untyped-def]
    def k2(child, key):  # type: ignore[no-untyped-def]
        new = k(child, key)
        return child if (new is _steps.DELETE and child is _steps.MISSING) else new

    return _orig(self, obj, k2, ctx)


_steps.Custom.over = _patched  # type: ignore[method-assign]
s = Map(a=Map())
show("L.unset(s) is s                [absent focus]", lambda: L.unset(s) is s)
show("tf.unset(s, L) is s            [absent focus]", lambda: tf.unset(s, L) is s)
show("tf.omit(s, L) is s             [absent focus]", lambda: tf.omit(s, L) is s)
show("at(s).key('a').then(K).unset() is s [Focus]", lambda: at(s).key("a").then(K).unset() is s)
show("L.unset(Map(a=Map(k=1)))       [present: still raises]", lambda: L.unset(Map(a=Map(k=1))))
