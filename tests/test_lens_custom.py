"""V4 capstone (triefocals-4az.11.2): ``.field``, ``Lens.of``, ``then`` and ``check_laws``."""

import dataclasses
from typing import Any, NamedTuple

import pytest
from immutables import Map

from triefocals import FieldRecordError, Lens, at, get, has, omit, path, set_, unset, update
from triefocals._steps import Custom, Prop
from triefocals.testing import check_laws


@dataclasses.dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]
    tags: tuple[str, ...] = ()


class Point(NamedTuple):
    x: int
    y: int


@dataclasses.dataclass(frozen=True)
class Addr:
    city: str


@dataclasses.dataclass(frozen=True)
class User:
    name: str
    age: int
    addr: Addr | None = None
    users: Map[str, "User"] = dataclasses.field(default_factory=Map)


def _age_set(u: User, n: int) -> User:
    return dataclasses.replace(u, age=n)


AGE = Lens[User, int].of(lambda u: u.age, _age_set, name="age")


# ---- .field


def test_field_records_steps() -> None:
    assert at[User].field(lambda u: u.addr.city).steps == (  # type: ignore[union-attr]
        Prop("addr", record=True),
        Prop("city", record=True),
    )
    mixed = at[User].field(lambda u: u.users["bob"].addr)
    assert mixed.steps == (Prop("users", record=True), Prop("bob"), Prop("addr", record=True))
    assert at[Inventory].field(lambda i: i.tags[0]).steps == (Prop("tags", record=True), Prop(0, seq=True))
    # attribute steps are .attr's, not raw tokens': they can't create their parent
    assert at[Inventory].field(lambda i: i.counts).key("apples") == at[Inventory].attr("counts").key("apples")
    assert at[Inventory].field(lambda i: i.counts).key("apples") != path("counts.apples")
    assert at[Inventory].field(lambda i: i.counts).root is Inventory


def test_field_ops_on_records() -> None:
    inv = Inventory(Map(apples=1), ("a", "b"))
    apples = at[Inventory].field(lambda i: i.counts).key("apples")
    assert apples.get(inv) == 1
    assert apples.set(inv, 3) == Inventory(Map(apples=3), ("a", "b"))
    assert apples.update(inv, lambda n: n + 1) == Inventory(Map(apples=2), ("a", "b"))
    assert apples.set(inv, 1) is inv
    assert apples.unset(inv) == Inventory(Map(), ("a", "b"))
    assert apples.set(Inventory(Map()), 7) == Inventory(Map(apples=7))
    first = at[Inventory].field(lambda i: i.tags[0])
    assert first.set(inv, "z") == Inventory(Map(apples=1), ("z", "b"))
    assert at[Point].field(lambda p: p.y).set(Point(1, 2), 5) == Point(1, 5)
    assert inv == Inventory(Map(apples=1), ("a", "b"))  # never mutated


def test_field_creates_missing_intermediates_like_key() -> None:
    u = User("a", 1)
    city = at[User].field(lambda u: u.addr.city)  # type: ignore[union-attr]
    assert not city.has(u)  # addr is None: a None intermediate is missing on reads
    with pytest.raises(KeyError):
        city.get(u)
    bob = at[User].field(lambda u: u.users["bob"]).then(at[User].field(lambda u: u.age))
    with pytest.raises(KeyError):
        bob.get(u)
    # a missing Map key under a record field is created as Map()
    assert at[User].field(lambda u: u.users["bob"]).set(u, User("b", 2)).users == Map(bob=User("b", 2))


def test_field_of_the_identity_function_is_the_same_lens() -> None:
    """``.field(lambda c: c)`` records no step and returns the lens it was called on,
    as ``at / l is l`` (triefocals-4az.88)."""
    root = at[User]
    assert root.field(lambda u: u) is root
    addr = at[User].field(lambda u: u.addr)
    assert addr.field(lambda a: a) is addr
    assert at[User].field(lambda u: u.addr).field(lambda a: a) == addr
    untyped = at()
    assert untyped.field(lambda x: x) is untyped
    u = User("a", 1)
    assert root.field(lambda u: u).get(u) is u
    assert addr.field(lambda a: a).set(u, Addr("x")) == User("a", 1, Addr("x"))  # still writable
    focus = at(u).field(lambda u: u.addr)
    assert focus.field(lambda a: a) is focus
    assert root.field(lambda u: (lambda v: v)(u)) is root  # a call changes nothing here


def test_field_unset_of_a_record_field_is_a_type_error() -> None:
    with pytest.raises(TypeError):
        at[Point].field(lambda p: p.x).unset(Point(1, 2))


@pytest.mark.parametrize(
    "fn",
    [
        lambda u: 3,
        lambda u: u.age + 1,
        lambda u: u.name.upper(),
        lambda u: u.addr or u.name,
        lambda u: len(u.users),
        lambda u: u.tags[1:],
        lambda u: u.users[["x"]],
        lambda u: u.a == 1,
    ],
)
def test_field_rejects_anything_but_access_at_build_time(fn: Any) -> None:
    with pytest.raises(FieldRecordError):
        at[User].field(fn)
    with pytest.raises(TypeError):  # FieldRecordError is a TypeError
        at().field(fn)


# ---- Lens.of


def test_of_builds_one_custom_step() -> None:
    assert isinstance(AGE, Lens)
    (step,) = AGE.steps
    assert isinstance(step, Custom)
    assert step.name == "age"
    assert step.setter is _age_set
    assert Lens[Any, Any].of(_ident, _ignore).steps == (Custom(_ident, _ignore),)


def _ident(s: object) -> object:
    return s


def _ignore(s: object, v: object) -> object:
    return s


def test_of_ops() -> None:
    u = User("a", 1)
    assert AGE.get(u) == 1
    assert AGE.set(u, 2) == User("a", 2)
    assert AGE.set(u, 1) is u  # identity short-circuit, setter not called
    assert AGE.update(u, lambda n: n + 1) == User("a", 2)
    assert AGE.has(u) and AGE.has_all(u)
    assert get(u, AGE) == 1 and has(u, AGE)
    assert set_(u, AGE, 5) == User("a", 5)
    assert update(u, AGE, lambda n: n * 10) == User("a", 10)


def test_of_updater_gets_no_key_and_the_source_as_parent() -> None:
    seen: list[object] = []

    def f(v: int, k: object, p: object) -> int:
        seen.append((k, p))
        return v

    u = User("a", 1)
    AGE.update(u, f)
    assert seen == [(None, u)]
    path("u").then(AGE).update(Map(u=u), f)
    assert seen[-1] == (None, u)


def test_of_getter_key_error_means_missing() -> None:
    def first(t: tuple[int, ...]) -> int:
        if not t:
            raise KeyError(0)
        return t[0]

    head = Lens[tuple[int, ...], int].of(first, lambda t, v: (v, *t[1:]))
    assert not head.has(())
    assert head.get((), default=-1) == -1
    with pytest.raises(KeyError):
        head.get(())
    with pytest.raises(KeyError):
        head.update((), lambda n: n + 1)
    assert head.update((), lambda n: n + 1, default=0) == (1,)
    assert head.set((), 9) == (9,)  # the setter decides what to do with a missing focus


def test_of_other_getter_errors_propagate() -> None:
    boom = Lens[object, object].of(lambda s: 1 // 0, _ignore)
    with pytest.raises(ZeroDivisionError):
        boom.get(1)


def test_of_cannot_create_intermediates() -> None:
    age_of_bob = path("bob").then(AGE)
    m: Map[str, User] = Map(bob=User("b", 3))
    assert age_of_bob.get(m) == 3
    assert age_of_bob.set(m, 4) == Map(bob=User("b", 4))
    for empty in (Map(), Map(bob=None)):
        with pytest.raises(KeyError):
            age_of_bob.set(empty, 4)
        with pytest.raises(KeyError):
            age_of_bob.update(empty, lambda n: n, default=0)
        assert not age_of_bob.has(empty)
        assert age_of_bob.unset(empty) is empty  # nothing to remove


def test_of_cannot_be_unset() -> None:
    with pytest.raises(TypeError):
        AGE.unset(User("a", 1))
    with pytest.raises(TypeError):
        unset(Map(bob=User("b", 1)), path("bob").then(AGE))


def _k_get(m: Map[str, int]) -> int:
    return m["k"]


def _k_set(m: Map[str, int], v: int) -> Map[str, int]:
    return m.set("k", v)


K: Lens[Map[str, int], int] = Lens.of(_k_get, _k_set, name="k")
A_K = path("a").then(K)


@pytest.mark.parametrize(
    "s",
    [Map(a=Map()), Map(), Map(a=None)],
    ids=["missing-key", "missing-intermediate", "none-intermediate"],
)
def test_of_unset_of_a_missing_focus_is_s_itself(s: Map[str, Any]) -> None:
    """Rule A (triefocals-4az.66): an absent ``Lens.of`` focus is a missing path."""
    assert A_K.unset(s) is s
    assert at(s).key("a").then(K).unset() is s
    assert unset(s, A_K) is s
    assert omit(s, A_K) is s


def test_of_unset_of_a_missing_root_focus_is_s_itself() -> None:
    s: Map[str, int] = Map()
    assert K.unset(s) is s
    assert unset(s, K) is s


def test_of_unset_of_a_present_focus_still_raises() -> None:
    s = Map(a=Map(k=1))
    with pytest.raises(TypeError):
        A_K.unset(s)
    with pytest.raises(TypeError):
        at(s).key("a").then(K).unset()
    with pytest.raises(TypeError):
        unset(s, A_K)
    with pytest.raises(TypeError):
        omit(s, A_K)


def test_of_composes_on_both_sides() -> None:
    @dataclasses.dataclass(frozen=True)
    class Box:
        user: User

    user = Lens[Box, User].of(lambda b: b.user, lambda b, u: Box(u))
    box_age = user.then(AGE)
    assert box_age.steps == user.steps + AGE.steps
    assert box_age.set(Box(User("a", 1)), 2) == Box(User("a", 2))
    city = user / at[User].field(lambda u: u.addr.city)  # type: ignore[union-attr, operator]
    b = Box(User("a", 1, Addr("x")))
    assert city.get(b) == "x"
    assert city.set(b, "y") == Box(User("a", 1, Addr("y")))


def test_of_equality_is_by_callables_and_name() -> None:
    g, s = (lambda u: u.age), _age_set
    assert Lens[User, int].of(g, s) == Lens[User, int].of(g, s)
    assert Lens[User, int].of(g, s) != Lens[User, int].of(g, s, name="age")
    assert len({AGE, AGE.then(at())}) == 1


# ---- check_laws


@dataclasses.dataclass(frozen=True)
class Shop:
    inv: Inventory
    owner: User


SHOP = Shop(Inventory(Map(apples=1), ("a", "b")), User("o", 40, Addr("x")))


@pytest.mark.parametrize(
    ("lens", "s", "a", "b"),
    [
        (at[Map[str, int]].key("k"), Map(k=1), 2, 3),
        (at[Map[str, int]].key("k"), Map(), 2, 3),  # missing focus: get-set skipped
        (at[tuple[int, ...]].index(1), (1, 2, 3), 7, 8),
        (at[Point].field(lambda p: p.x), Point(1, 2), 5, 6),
        (path("inv.counts.apples"), SHOP, 2, 3),
        (at[Shop].field(lambda s: s.inv.counts).key("apples"), SHOP, 2, 3),
        (at[Shop].field(lambda s: s.inv.tags[1]), SHOP, "y", "z"),
        (at[Shop].field(lambda s: s.owner.addr.city), SHOP, "y", "z"),  # type: ignore[union-attr]
        (AGE, User("a", 1), 2, 3),
        (at[Shop].field(lambda s: s.owner).then(AGE), SHOP, 2, 3),
        (at(), Map(a=1), Map(b=2), Map(c=3)),
    ],
)
def test_check_laws_passes(lens: Lens[Any, Any], s: Any, a: Any, b: Any) -> None:
    check_laws(lens, s, a, b)


def test_check_laws_catches_getter_setter_disagreement() -> None:
    wrong = Lens[User, int].of(lambda u: u.age, lambda u, n: dataclasses.replace(u, age=n + 1))
    with pytest.raises(AssertionError, match="set-get"):
        check_laws(wrong, User("a", 1), 5, 6)


def test_check_laws_catches_missing_identity_short_circuit() -> None:
    # The engine short-circuits when the written value is the one read; a getter that
    # builds a fresh (equal, not identical) value each time defeats it.
    fresh = Lens[Point, tuple[int]].of(lambda p: (p.x,), lambda p, t: p._replace(x=t[0]))
    with pytest.raises(AssertionError, match="get-set"):
        check_laws(fresh, Point(1, 2), (5,), (6,))


def test_check_laws_catches_set_set_violation() -> None:
    counter = Lens[tuple[int, int], int].of(lambda t: t[0], lambda t, v: (v, t[1] + 1))
    with pytest.raises(AssertionError, match="set-set"):
        check_laws(counter, (0, 0), 1, 2)


def test_check_laws_catches_mutation() -> None:
    def bad_set(d: dict[str, int], v: int) -> dict[str, int]:
        d["k"] = v
        return dict(d)

    mutating = Lens[dict[str, int], int].of(lambda d: d["k"], bad_set)
    with pytest.raises(AssertionError, match="mutated"):
        check_laws(mutating, {"k": 1}, 2, 3)


def test_of_writes_past_the_recursion_limit() -> None:
    """triefocals-5l3.16: a ``Lens.of`` step on a deep path writes iteratively."""
    deep = at() // (["k"] * 1000)
    m: Any = set_(Map(), deep, Map())
    all_of: Lens[Any, Any] = at()
    for _ in range(1001):
        all_of = all_of.then(K)
    for lens in (deep.then(K), all_of):
        s = set_(m, lens, 1)
        assert get(s, lens) == 1
        assert get(update(s, lens, lambda n: n + 1), lens) == 2
        assert set_(s, lens, 1) is s
    assert unset(m, deep.then(K)) is m
    with pytest.raises(TypeError, match="cannot unset"):
        unset(set_(m, deep.then(K), 1), deep.then(K))
