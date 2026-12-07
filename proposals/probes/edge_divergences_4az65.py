import copy, dataclasses
from collections import namedtuple
import pydash
import triefocals as tf
from immutables import Map

def run(label, f):
    try: r = f(); print(f"{label:55} -> {r!r}")
    except Exception as e: print(f"{label:55} !! {type(e).__name__}: {e}")

NT = namedtuple("NT", "x y")
@dataclasses.dataclass
class Mut: w: int
@dataclasses.dataclass(frozen=True)
class Fro: w: int
class Plain:
    def __init__(s): s.w = 1

print("== 1 unset through record")
d = {"a": NT({"x": 1}, 2)}
run("pd.get a.x.x", lambda: pydash.get(d, "a.x.x"))
run("pd.set a.x.x", lambda: (lambda c: (pydash.set_(c, "a.x.x", 9), c)[1])(copy.deepcopy(d)))
run("pd.unset a.x.x", lambda: (lambda c: (pydash.unset(c, "a.x.x"), c))(copy.deepcopy(d)))
run("pd.unset dataclass a.w.x", lambda: (lambda c: (pydash.unset(c, "a.w.x"), c))({"a": Mut({"x":1})}))
run("tf.unset a.x.x", lambda: tf.unset(d, "a.x.x"))

print("== 2 second '0' key")
run("pd.set a.0.b", lambda: (lambda c: (pydash.set_(c, "a.0.b", 2), c)[1])({"a": {0: {"b": 1}}}))
run("tf.set a.0.b", lambda: tf.set_({"a": {0: {"b": 1}}}, "a.0.b", 2))

print("== 3 non-field name")
for nm, rec in [("Mut", Mut(1)), ("Fro", Fro(1)), ("NT", NT(1, 2)), ("Plain", Plain())]:
    run(f"tf.set {nm}.z", lambda rec=rec: tf.set_({"a": rec}, "a.z", 2))
    run(f"tf.get {nm}.z", lambda rec=rec: tf.get({"a": rec}, "a.z"))
    run(f"tf.has {nm}.z", lambda rec=rec: tf.has({"a": rec}, "a.z"))
    run(f"tf.update {nm}.z default", lambda rec=rec: tf.update({"a": rec}, "a.z", lambda n: n, default=0))
    run(f"tf.unset {nm}.z", lambda rec=rec: tf.unset({"a": rec}, "a.z"))
    run(f"tf.set {nm}.z.q (deep)", lambda rec=rec: tf.set_({"a": rec}, "a.z.q", 2))
    run(f"pd.set {nm}.z", lambda rec=rec: (lambda c: (pydash.set_(c, "a.z", 2), vars(c["a"]) if hasattr(c["a"], "__dict__") else c))({"a": copy.deepcopy(rec)}))
run("tf.merge Mut z", lambda: tf.merge({"a": Mut(1)}, {"a": {"z": 2}}))

print("== 4 unset str char")
for p in ["a.0", "a.5", "a.b", "a.0.x"]:
    run(f"tf.unset 'xy' {p}", lambda p=p: tf.unset({"a": "xy"}, p))
    run(f"pd.unset 'xy' {p}", lambda p=p: pydash.unset({"a": "xy"}, p))
run("tf.unset b'xy' a.0", lambda: tf.unset({"a": b"xy"}, "a.0"))
run("tf.unset int a.0", lambda: tf.unset({"a": 5}, "a.0"))
run("tf.unset Fro a.w", lambda: tf.unset({"a": Fro(1)}, "a.w"))
run("tf.unset Fro a.q (missing)", lambda: tf.unset({"a": Fro(1)}, "a.q"))
run("tf.pop 'xy' a.0", lambda: tf.pop({"a": "xy"}, "a.0"))
run("tf.omit 'xy' a.0", lambda: tf.omit({"a": "xy"}, "a.0"))
run("tf.omit 'xy' a.5", lambda: tf.omit({"a": "xy"}, "a.5"))

print("== 5 exception types")
for nm, leaf in [("int", 1), ("str", "xy"), ("None", None)]:
    for op, f in [("get", lambda o: tf.get(o, "a.b")), ("get0", lambda o: tf.get(o, "a.0")),
                  ("has", lambda o: tf.has(o, "a.b")),
                  ("set", lambda o: tf.set_(o, "a.b", 2)), ("set0", lambda o: tf.set_(o, "a.0", 2)),
                  ("set deep", lambda o: tf.set_(o, "a.b.c", 2)),
                  ("update", lambda o: tf.update(o, "a.b", lambda n: n)),
                  ("update dflt", lambda o: tf.update(o, "a.b", lambda n: n, default=0)),
                  ("unset", lambda o: tf.unset(o, "a.b")), ("unset deep", lambda o: tf.unset(o, "a.b.c")),
                  ("pop", lambda o: tf.pop(o, "a.b")),
                  ]:
        run(f"tf.{op} below {nm}", lambda f=f, leaf=leaf: f({"a": leaf}))
    for op, f in [("set", lambda o: pydash.set_(o, "a.b", 2)), ("set0", lambda o: pydash.set_(o, "a.0", 2)),
                  ("update", lambda o: pydash.update(o, "a.b", lambda n: n)),
                  ("unset", lambda o: pydash.unset(o, "a.b"))]:
        run(f"pd.{op} below {nm}", lambda f=f, leaf=leaf: f({"a": leaf}))
