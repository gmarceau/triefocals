"""Static typing suite for first-class lenses (V4).

Everything here is checked by ``mypy --strict`` in ``task check``; pytest only
imports the module. ``assert_type`` pins inferred types. Each negative check
carries a ``# type: ignore[code]``; ``warn_unused_ignores`` (on under ``strict``)
fails the build if the line stops being an error, so a regression that makes mypy
accept a wrong call is caught.
"""

import dataclasses
from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal, NamedTuple, Optional, TypeAlias, Union, assert_type

from immutables import Map

import triefocals as tf
from triefocals import Focus, Lens, at, get, path, pop, set_, update
from triefocals._api import UseAtBracketsForAType
from triefocals._optics import Traversal
from triefocals.testing import check_laws


@dataclasses.dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]
    tags: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True)
class Addr:
    city: str
    zips: tuple[int, ...] = ()


@dataclasses.dataclass(frozen=True)
class User:
    name: str
    age: int
    addr: Addr
    friends: Map[str, "User"] = dataclasses.field(default_factory=Map)


class Point(NamedTuple):
    x: int
    y: float


def _field_typing() -> None:  # pragma: no cover - mypy only
    inv = Inventory(Map())
    apples = at[Inventory].field(lambda i: i.counts).key("apples")
    assert_type(apples, Lens[Inventory, int])
    assert_type(at[Inventory].field(lambda i: i.counts), Lens[Inventory, Map[str, int]])
    assert_type(at[Inventory].field(lambda i: i.tags[0]), Lens[Inventory, str])
    assert_type(at[User].field(lambda u: u.addr.city), Lens[User, str])
    assert_type(at[User].field(lambda u: u.addr.zips).index(0), Lens[User, int])
    assert_type(at[User].field(lambda u: u.friends["bob"].addr), Lens[User, Addr])
    assert_type(at[Point].field(lambda p: p.y), Lens[Point, float])
    # .field keeps typing through chains and from an untyped start
    assert_type(at[User].field(lambda u: u.addr).field(lambda a: a.city), Lens[User, str])
    assert_type(at().field(lambda x: x.anything), Lens[Any, Any])
    # a function that returns its argument: the same lens, the same types (triefocals-4az.88)
    assert_type(at[User].field(lambda u: u), Lens[User, User])
    assert_type(at[User].field(lambda u: u.addr).field(lambda a: a), Lens[User, Addr])

    assert_type(apples.set(inv, 3), Inventory)
    assert_type(apples.update(inv, lambda n: n + 1), Inventory)
    assert_type(set_(inv, apples, 3), Inventory)
    assert_type(update(inv, apples, lambda n: n + 1, default=0), Inventory)

    # negatives: wrong-type set/update, unknown fields, wrong source
    apples.set(inv, "3")  # type: ignore[arg-type]
    apples.set(inv, None)  # type: ignore[arg-type]
    apples.update(inv, lambda n: n / 2)  # type: ignore[arg-type, return-value]
    apples.update(inv, lambda n: n.upper())  # type: ignore[attr-defined]
    set_(inv, apples, 1.5)  # type: ignore[misc]
    update(inv, apples, lambda n: [n])  # type: ignore[arg-type, return-value]
    at[User].field(lambda u: u.nmae)  # type: ignore[attr-defined]
    at[User].field(lambda u: u.addr.city).set(User("a", 1, Addr("x")), 3)  # type: ignore[arg-type]
    at[User].field(lambda u: u.age).get(inv)  # type: ignore[call-overload]
    at[Point].field(lambda p: p.x).set(Point(1, 2.0), 1.5)  # type: ignore[arg-type]


def _then_typing() -> None:  # pragma: no cover - mypy only
    addr = at[User].field(lambda u: u.addr)
    city = at[Addr].field(lambda a: a.city)
    assert_type(addr.then(city), Lens[User, str])
    assert_type(addr / city, Lens[User, str])
    assert_type(addr.then(at[Addr]), Lens[User, Addr])  # at[T] is the identity
    assert_type(at().then(city), Lens[Any, str])
    assert_type(addr.then(path("city")), Lens[Any, Any])  # an untyped right-hand lens drops S
    assert_type(addr // "city", Lens[Any, Any])  # // drops S (Q4)
    assert_type(addr.then(city).then(at[str]), Lens[User, str])

    addr.then(at[Inventory].field(lambda i: i.tags))  # type: ignore[arg-type]
    city.then(addr)  # type: ignore[arg-type]
    inv = at[Inventory]  # a variable: inline, the / context would re-infer the root
    addr / inv  # type: ignore[operator]
    addr / "city"  # type: ignore[operator]  # a key needs a Map focus: Addr is a record
    addr // city  # type: ignore[operator]  # an optic composes with /


def _slash_key_typing() -> None:  # pragma: no cover - mypy only
    """``/`` with a key is ``.key``: typed on a ``Map[K, V]`` focus (triefocals-4az.50)."""
    mm = at[Map[str, Map[str, int]]]
    assert_type(mm / "a", Lens[Map[str, Map[str, int]], Map[str, int]])
    assert_type(mm / "a" / "b", Lens[Map[str, Map[str, int]], int])
    assert_type(at[Map[str, Map[str, int]]] / "a" / "b", Lens[Map[str, Map[str, int]], int])
    assert_type(at[Map[int, str]] / 3, Lens[Map[int, str], str])
    assert_type(at() / "a" / 1, Lens[Any, Any])  # an Any focus takes any key
    assert_type(at / "a", Lens[Any, Any])
    assert_type(at // "a.b", Lens[Any, Any])
    assert_type(mm // "a.b", Lens[Any, Any])  # // drops S (Q4)
    mm / 1  # type: ignore[operator]  # wrong key type
    at[Map[int, str]] / "a"  # type: ignore[operator]  # wrong key type
    at[Inventory] / "counts"  # type: ignore[operator]  # not a Map focus
    assert_type(at[tuple[int, ...]] / 0, Lens[tuple[int, ...], int])  # / indexes a tuple too (4az.71)
    at[tuple[int, ...]] / "a"  # type: ignore[operator]  # a tuple takes an int


def _of_typing() -> None:  # pragma: no cover - mypy only
    u = User("a", 1, Addr("x"))

    def set_age(u: User, n: int) -> User:
        return dataclasses.replace(u, age=n)

    def get_age(u: User) -> int:
        return u.age

    age = Lens[User, int].of(lambda u: u.age, lambda u, n: dataclasses.replace(u, age=n))
    assert_type(age, Lens[User, int])
    assert_type(Lens.of(get_age, set_age), Lens[User, int])  # inferred from typed functions
    assert_type(Lens[User, int].of(get_age, set_age, name="age"), Lens[User, int])
    assert_type(age.get(u), int)
    assert_type(age.set(u, 2), User)
    assert_type(age.update(u, lambda n: n + 1), User)
    assert_type(at[Map[str, User]].key("bob").then(age), Lens[Map[str, User], int])
    assert_type(age.then(at[int]), Lens[User, int])

    Lens[User, int].of(lambda u: u.name, set_age)  # type: ignore[arg-type, return-value]
    Lens[User, int].of(get_age, lambda u, n: n)  # type: ignore[arg-type, return-value]
    Lens[User, int].of(get_age, lambda u, n: dataclasses.replace(u, name=n))  # type: ignore[arg-type]
    Lens[User, str].of(get_age, set_age)  # type: ignore[arg-type]
    age.set(u, "2")  # type: ignore[arg-type]
    age.update(u, lambda n: str(n))  # type: ignore[arg-type, return-value]
    get(Inventory(Map()), age)  # type: ignore[misc]  # "cannot infer S"


def _check_laws_typing() -> None:  # pragma: no cover - mypy only
    inv = Inventory(Map())
    apples = at[Inventory].field(lambda i: i.counts).key("apples")
    assert_type(check_laws(apples, inv, 1, 2), None)
    assert_type(check_laws(path("a"), Map(), 1, "x"), None)  # untyped lens: anything goes

    check_laws(apples, inv, 1, "2")  # type: ignore[misc]  # "cannot infer A"
    check_laws(apples, Map(), 1, 2)  # type: ignore[misc]  # "cannot infer S"


# ---- at[T] / at(v) / at() and Focus (triefocals-4az.53; proposals/value-bound-focus.md)


@dataclasses.dataclass(frozen=True, slots=True)
class Totals:
    total: int
    count: int

    def __add__(self, other: "Totals") -> "Totals":
        return Totals(self.total + other.total, self.count + other.count)


Trips = Map[str, Map[str, Totals]]
type _AliasState = Map[int, Map[str, int]]


def _at_forms_typing(trips: Trips, state: _AliasState, cls: type[Map[str, int]], anything: Any) -> None:  # pragma: no cover - mypy only
    # brackets: a reusable lens over any type form T (TypeForm[T]): a PEP 695 alias is typed
    assert_type(at[Trips], Lens[Trips, Trips])
    assert_type(at[Trips] / "a" / "b", Lens[Trips, Totals])
    assert_type(at[cls], Lens[Map[str, int], Map[str, int]])
    assert_type(at[_AliasState], Lens[Map[int, Map[str, int]], Map[int, Map[str, int]]])
    # parens with a value: a Focus typed from the value (the alias via a VALUE is typed)
    assert_type(at(trips), Focus[Trips, Trips])
    assert_type(at(state) / 1 / "x", Focus[_AliasState, int])
    # no argument: the untyped identity lens
    assert_type(at(), Lens[Any, Any])
    # a value of type Any matches the type and value overloads: plain Any
    assert_type(at(anything), Any)
    # a type in parens: any use is a static error (and a TypeError at runtime)
    assert_type(at(Trips), UseAtBracketsForAType)
    at(Trips) / "a"  # type: ignore[operator]
    at(Trips).get(trips)  # type: ignore[attr-defined]
    # a lens called on a value binds it: a Focus whose form is the lens root T
    assert_type(at[Trips](trips), Focus[Trips, Trips])
    assert_type((at[Trips] / "a")(trips), Focus[Trips, Map[str, Totals]])
    assert_type((at[Trips] / "a" / "b")(trips).set(Totals(0, 0)), Trips)
    at[Trips]("not trips")  # type: ignore[arg-type]


type _TfState = Map[int, Point]
_OldAlias: TypeAlias = Map[int, str]  # noqa: UP040  # the old-style spelling is what is tested


def _typeform_typing() -> None:  # pragma: no cover - mypy only
    """at[...], .check(T) and .path(p, T) take a TypeForm[T] (triefocals-4az.86.7)."""
    # PEP 695 aliases, unions and Annotated forms are typed
    assert_type(at[_TfState], Lens[Map[int, Point], Map[int, Point]])
    assert_type(at[_TfState] / 1, Lens[Map[int, Point], Point])
    assert_type(at[int | None], Lens[int | None, int | None])
    assert_type(at[Annotated[int, 0]], Lens[int, int])
    # unchanged: classes, generic aliases, old-style aliases
    assert_type(at[Map[int, str]], Lens[Map[int, str], Map[int, str]])
    assert_type(at[_OldAlias], Lens[Map[int, str], Map[int, str]])
    assert_type(at[Point], Lens[Point, Point])
    # .check and .path take a TypeForm too
    raw = at() // "a.b"
    assert_type(raw.check(int | None), Lens[Any, int | None])
    assert_type(raw.check(_TfState), Lens[Any, Map[int, Point]])
    assert_type(at().path("a.b", int | None), Lens[Any, int | None])
    assert_type(path("a.b", int | None), Lens[Any, int | None])


def _at_typeform_marker_typing(m: Map[int, str]) -> None:  # pragma: no cover - mypy only
    """at(T) is a static error for every type form: one TypeForm[T] marker (triefocals-4az.86.8)."""
    assert_type(at(_TfState), UseAtBracketsForAType)  # PEP 695 alias
    assert_type(at(_OldAlias), UseAtBracketsForAType)  # old-style alias
    assert_type(at(Map[int, str]), UseAtBracketsForAType)
    assert_type(at(int), UseAtBracketsForAType)
    # special forms (with two markers, type[T] and TypeAliasType, these were Focus[_SpecialForm, ...])
    assert_type(at(Annotated[int, 0]), UseAtBracketsForAType)
    assert_type(at(Literal[1]), UseAtBracketsForAType)
    assert_type(at(Optional[int]), UseAtBracketsForAType)  # noqa: UP045 - the spelling under test
    assert_type(at(Union[int, str]), UseAtBracketsForAType)  # noqa: UP007 - the spelling under test
    assert_type(at(Callable[[int], int]), UseAtBracketsForAType)
    # values unchanged
    assert_type(at(m), Focus[Map[int, str], Map[int, str]])
    assert_type(at(3), Focus[int, int])


def _focus_typing(trips: Trips, obj: object) -> None:  # pragma: no cover - mypy only
    leg = at(trips) / "A" / "B"
    LEG: Lens[Map[str, Totals], Totals] = at[Map[str, Totals]] / "B"

    # -- the root type comes from the value; keys narrow it
    assert_type(at(trips) / "A", Focus[Trips, Map[str, Totals]])
    assert_type(leg, Focus[Trips, Totals])
    assert_type((at(trips).key("A")).key("B"), Focus[Trips, Totals])

    # -- reads and writes need no value argument; writes return the root S
    assert_type(leg.get(), Totals)
    assert_type(leg.get(default=None), Totals | None)
    assert_type(leg.has(), bool)
    assert_type(leg.set(Totals(0, 0)), Trips)
    assert_type(leg.update(lambda t: t + Totals(1, 1), default=Totals(0, 0)), Trips)
    assert_type(leg.update(lambda t, k: t), Trips)
    assert_type(leg.update(lambda t, k, p: t), Trips)
    assert_type(leg.unset(), Trips)

    # -- the lambda is checked against the focus type
    leg.update(lambda t: t.nope)  # type: ignore[attr-defined]
    leg.update(lambda t: t.total)  # type: ignore[arg-type, return-value]
    leg.set(3)  # type: ignore[arg-type]
    leg.update(lambda t: t, default=0)  # type: ignore[call-overload]

    # -- wrong key type, key into a non-Map focus, nothing addressable on object
    at(trips) / 3  # type: ignore[operator]
    leg / "total"  # type: ignore[operator]
    at(obj) / "a"  # type: ignore[operator]
    leg.key("total")  # type: ignore[arg-type, misc]

    # -- composing a lens; recovering the lens and the root
    assert_type(at(trips) / "A" / LEG, Focus[Trips, Totals])
    assert_type((at(trips) / "A").then(LEG), Focus[Trips, Totals])
    assert_type(leg.lens, Lens[Trips, Totals])
    assert_type(leg.obj, Trips)
    at(trips) / LEG  # type: ignore[operator]  # LEG starts at Map[str, Totals], not Trips

    # -- // and .path(p): untyped, S dropped too (Q4); .attr keeps S, writes refuse at runtime
    assert_type(at(trips) // "A.B", Focus[Any, Any])
    assert_type((at(trips) // "A.B").set(Totals(0, 0)), Any)
    assert_type(at(trips).path(["A", "B"]), Focus[Any, Any])
    assert_type(leg.attr("count"), Focus[Trips, Any])
    at(trips) // LEG  # type: ignore[operator]  # an optic composes with /

    # -- records: field() is typed; tuples: index() and / are typed
    assert_type(leg.field(lambda t: t.count), Focus[Trips, int])
    assert_type(leg.field(lambda t: t), Focus[Trips, Totals])
    assert_type(leg.field(lambda t: t.count).update(lambda n: n + 1), Trips)
    pairs: Map[str, tuple[int, ...]] = Map(a=(1, 2, 3))
    assert_type((at(pairs) / "a").index(-1), Focus[Map[str, tuple[int, ...]], int])
    assert_type(at(pairs) / "a" / 0, Focus[Map[str, tuple[int, ...]], int])

    # -- merge / merge_with at the focus: sources typed A, writes return S (triefocals-4az.55)
    row = at(trips) / "A"
    assert_type(row.merge(Map({"B": Totals(1, 1)})), Trips)
    assert_type(row.merge_with(Map({"B": Totals(1, 1)}), combine=lambda d, s: d + s), Trips)
    row.merge({"B": Totals(1, 1)})  # type: ignore[arg-type]  # a dict literal into a Map focus
    row.merge_with({"B": Totals(1, 1)}, combine=lambda d, s: s)  # type: ignore[arg-type]
    leg.merge(Map(total=1))  # type: ignore[arg-type]  # record foci stay with tf.merge (4az.51)


def _pop_typing(trips: Trips, loose: Map[str, Any]) -> None:  # pragma: no cover - mypy only
    """pop: ``(value, root)``; the pins of proposals/probes/pop/probe_pop.py (triefocals-4az.60)."""
    LEG: Lens[Trips, Totals] = at[Trips] / "A" / "B"
    leg = at(trips) / "A" / "B"
    # P1 Lens.pop: (A, S), the order of get then unset
    assert_type(LEG.pop(trips), tuple[Totals, Trips])
    # P2 with a default: A | D, like get
    assert_type(LEG.pop(trips, default=None), tuple[Totals | None, Trips])
    d, _ = LEG.pop(trips, default=None)
    assert_type(d, Totals | None)
    # P3 Focus.pop: S comes from the bound value
    assert_type(leg.pop(), tuple[Totals, Trips])
    assert_type(leg.pop(default=None), tuple[Totals | None, Trips])
    fd, _ = leg.pop(default=None)
    assert_type(fd, Totals | None)
    # P4 tf.pop: lens typed; with a default a union of tuples, which unpacks to A | D
    assert_type(pop(trips, LEG), tuple[Totals, Trips])
    assert_type(pop(trips, LEG, default=None), tuple[Totals, Trips] | tuple[None, Trips])
    pd, _ = pop(trips, LEG, default=None)
    assert_type(pd, Totals | None)
    assert_type(pop(trips, ["A", "B"]), tuple[Any, Any])  # raw path: untyped (Q4)
    assert_type(pop(trips, "A.B", default=0), tuple[Any, Any])
    # P5 untyped spellings stay untyped
    assert_type((at() // "A.B").pop(trips), tuple[Any, Any])
    assert_type((at(trips) // "A.B").pop(), tuple[Any, Any])

    # P6 unpacking in the wrong order is caught when A and S differ
    t: Totals
    r: Trips
    t, r = leg.pop()
    r, t = leg.pop()  # type: ignore[assignment]
    # P7 ... and the value type is checked against the target
    n: int
    n, r = leg.pop()  # type: ignore[assignment]
    # P8 ... but not when either side is Any (a Map[str, Any] root): accepted silently
    lr: Map[str, Any]
    lr, lv = (at(loose) / "x").pop()
    # P9 a default of another type widens, it is not an error (as get)
    w, _ = LEG.pop(trips, default=0)
    assert_type(w, Totals | int)
    # P10 a record field types fine (TypeError at run time, as unset)
    assert_type(leg.field(lambda x: x.count).pop(), tuple[int, Trips])
    # P11 storing the pair as the new root (``m = f.pop()`` by habit from unset) is caught
    bad: Trips = leg.pop()  # type: ignore[assignment]
    # the root argument is checked against the lens's S
    LEG.pop(3)  # type: ignore[call-overload]
    del t, r, n, lr, lv, bad, d, fd, w, pd


def _default_is_keyword_only(trips: Trips, m: Map[str, Any]) -> None:  # pragma: no cover - mypy only
    """``default`` is keyword-only on get and pop, every spelling (triefocals-4az.85)."""
    LEG: Lens[Trips, Totals] = at[Trips] / "A" / "B"
    leg = at(trips) / "A" / "B"
    LEG.get(trips, None)  # type: ignore[call-overload]
    leg.get(None)  # type: ignore[call-overload]
    get(trips, LEG, None)  # type: ignore[call-overload]
    get(m, "a.b", 0)  # type: ignore[call-overload]
    LEG.pop(trips, None)  # type: ignore[call-overload]
    leg.pop(None)  # type: ignore[call-overload]
    pop(trips, LEG, None)  # type: ignore[call-overload]
    pop(m, "a.b", 0)  # type: ignore[call-overload]
    leg.update(lambda x: x, Totals(0, 0))  # type: ignore[call-overload]
    update(m, "a", lambda x: x, 0)  # type: ignore[call-overload]


class _Tweeter(NamedTuple):
    tweets: tuple[int, ...] = ()


def _untyped_writes_typing(mm: Map[str, Map[str, int]], users: Map[int, _Tweeter]) -> None:  # pragma: no cover - mypy only
    """sound-creation.md Q4 (triefocals-4az.86.11): untyped writes don't claim ``S``."""
    MM = Map[str, Map[str, int]]
    # // drops S
    assert_type(at[MM] // "b.y", Lens[Any, Any])
    assert_type(at(mm) // "b.y", Focus[Any, Any])
    assert_type((at(mm) // "b.y").set("str"), Any)
    assert_type(set_(mm, at[MM] // "b.y", "str"), Any)
    # PathLike writes return Any; unset keeps S
    assert_type(set_(mm, "b.y", "str"), Any)
    assert_type(update(mm, "b.y", lambda v: v), Any)
    assert_type(pop(mm, "b.y")[1], Any)
    assert_type(tf.unset(mm, "b.y"), Map[str, Map[str, int]])
    # typed paths keep S
    assert_type(set_(mm, at[MM] / "b" / "y", 1), Map[str, Map[str, int]])
    # merge / merge_with: typed sources -> S, anything else -> object (not Any: F3)
    assert_type(tf.merge(mm, Map(a=Map(b=2))), Map[str, Map[str, int]])
    assert_type(tf.merge_with(mm, Map(a=Map(b=2)), combine=lambda d, s: s), Map[str, Map[str, int]])
    ok: Map[int, _Tweeter] = tf.merge(users, Map({2: _Tweeter((11,))}))
    bad: Map[int, _Tweeter] = tf.merge(users, Map({2: Map(tweets=(11,))}))  # type: ignore[assignment]
    bad2: Map[int, _Tweeter] = tf.merge_with(  # type: ignore[assignment]
        users, Map({2: Map(tweets=(11,))}), combine=lambda d, s: s
    )
    # a dict source of another type: the honest join (no context)
    assert_type(tf.merge(mm, {"b": {"y": "str"}}), Mapping[str, Mapping[str, object]])
    del ok, bad, bad2


class _Rec(NamedTuple):
    x: int = 0


class _Wrap(NamedTuple):
    rec: _Rec = _Rec()


def _untyped_builders_typing(mm: Map[str, Map[str, int]], nt: _Rec) -> None:  # pragma: no cover - mypy only
    """Untyped builders drop ``S`` (triefocals-4az.86.26; proposals/untyped-builders-claim-s.md),
    except ``.attr``, which keeps it and refuses writes at runtime (triefocals-4az.86.35)."""
    MM = Map[str, Map[str, int]]
    MS = Map[str, Map[str, str]]
    # B1 .attr(name): keeps S, focus Any; a write raises TypeError at runtime (86.35)
    assert_type(at[_Rec].attr("x"), Lens[_Rec, Any])
    assert_type(at(nt).attr("x"), Focus[_Rec, Any])
    assert_type(at[_Wrap].attr("rec") / "x", Lens[_Wrap, Any])
    assert_type(at[_Wrap].attr("rec").field(lambda r: r.x), Lens[_Wrap, Any])
    assert_type(at[_Rec].field(lambda r: r.x), Lens[_Rec, int])  # the typed spelling keeps S
    # B2 then / `/` with an untyped (source Any) right-hand lens -> [Any, B]
    assert_type(at[MM].then(path("b.y")), Lens[Any, Any])
    assert_type(at[MM] / path("b.y"), Lens[Any, Any])
    assert_type(at[MM] / (at() // "b.y"), Lens[Any, Any])
    assert_type(at(mm) / path("b.y"), Focus[Any, Any])
    assert_type(at(mm).then(path("b.y")), Focus[Any, Any])
    assert_type((at[MM] / path("b.y")).set(mm, "str"), Any)
    assert_type(set_(mm, at[MM] / path("b.y"), "str"), Any)
    assert_type((at[MM] / path("b.y"))(mm), Focus[Any, Any])
    assert_type(at[MM].each() / path("y"), Traversal[Any, Any])
    assert_type(at[MM].each().then(path("y")), Traversal[Any, Any])
    # `at / l` is l (86.35): its source and root are kept
    by_int: Lens[Map[str, int], int] = at[Map[str, int]] / "y"
    assert_type(at / by_int, Lens[Map[str, int], int])
    assert_type(at() / by_int, Lens[Any, int])  # at() is Lens[Any, Any]
    # inline as an argument, mypy infers `at / by_int` in the outer overload's context,
    # where only the object overload fits: [Any, Any], honest (it reads a str), and
    # writes return Any. Bound to a name first, the composite is rejected (`x / y`).
    assert_type(at[MS] / "b" / (at / by_int), Lens[Any, Any])
    at[MS] / "b" / by_int  # type: ignore[operator]  # the typed spelling is rejected
    # a typed right-hand lens keeps S
    assert_type(at[MM] / "b" / (at[Map[str, int]] / "y"), Lens[MM, int])
    assert_type(at[MM].each().then(at[Map[str, int]] / "y"), Traversal[MM, int])
    # an Any focus declared by S keeps S (JSON-like data)
    assert_type(at[Map[str, Any]] / "a" / "b", Lens[Map[str, Any], Any])
    # Lens.of: the caller states S and A
    assert_type(Lens[MM, Any].of(lambda s: s["b"], lambda s, v: s.set("b", v)), Lens[MM, Any])


def test_typing_suite_module_imports() -> None:
    """The checks above run under mypy; this keeps pytest collecting the module."""
    assert callable(_field_typing)
