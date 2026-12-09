"""Engine-level tests: _paths.parse, Prop and _engine.collect/over.

The public free functions (V1 capstone) are thin adapters over these; here the
policies are spelled out with small leaf helpers.
"""

import dataclasses
from collections import namedtuple
from collections.abc import Hashable, Iterator
from typing import Any, ClassVar

import pydash
import pytest
from immutables import Map

from triefocals._engine import Ctx, collect, first_structural, over
from triefocals._paths import PathLike, parse
from triefocals._sentinel import DELETE, MISSING
from triefocals._steps import Kont, Prop, Step


def get(obj: object, path: PathLike, default: object = None) -> object:
    return next(iter(collect(parse(path), obj)), default)


def set_(obj: object, path: PathLike, value: object) -> object:
    return over(parse(path), obj, lambda old, key, parent: value, Ctx())


def update(obj: object, path: PathLike, f: Any) -> object:
    return over(parse(path), obj, lambda old, key, parent: f(None if old is MISSING else old), Ctx())


def unset(obj: object, path: PathLike) -> object:
    return over(parse(path), obj, lambda old, key, parent: DELETE, Ctx(create=False))


@dataclasses.dataclass(frozen=True)
class Point:
    x: Any
    y: Any = None


NT = namedtuple("NT", ["a", "b"])


# --- parse ------------------------------------------------------------------


def test_parse_tokens() -> None:
    assert parse("a.b[0].c") == (Prop("a"), Prop("b"), Prop(0, seq=True), Prop("c"))
    assert parse("a.0") == (Prop("a"), Prop("0"))
    assert parse(5) == (Prop(5),)
    assert parse(["a", 0, ("x", 1)]) == (Prop("a"), Prop(0, seq=True), Prop(("x", 1)))
    assert parse("a\\.b") == (Prop("a.b"),)
    assert parse([]) == ()


def test_parse_str_is_cached() -> None:
    assert parse("q.r.s") is parse("q.r.s")


def test_first_structural() -> None:
    assert first_structural(()) is None
    assert first_structural((Prop("a"), Prop("b"))) == Prop("a")


# --- reads -------------------------------------------------------------------


MIXED = Map(a=Map(b=(1, {"c": [10, Point(x=Map(z="deep"))]})), n=None, nt=NT(1, 2))


@pytest.mark.parametrize(
    "path, expected",
    [
        ("a.b[0]", 1),
        ("a.b[1].c[1].x.z", "deep"),
        ("a.b.1.c.0", 10),  # int(key) fallback on sequences
        ("nt.b", 2),
        ("n", None),  # None leaf is a real value
        ("n.x", "dflt"),  # None intermediate
        ("missing.x", "dflt"),
        ("a.b[9]", "dflt"),
        ("a.b[1].c[1].nope", "dflt"),
    ],
)
def test_get_mixed(path: str, expected: object) -> None:
    assert get(MIXED, path, "dflt") == expected


@pytest.mark.parametrize("path", ["a.b[0]", "a.b[1].c[0]", "n", "n.x", "zz", "a.b.5"])
def test_get_matches_pydash_on_plain_containers(path: str) -> None:
    plain = {"a": {"b": [1, {"c": [10]}]}, "n": None}
    assert get(plain, path, "D") == pydash.get(plain, path, "D")


def test_collect_no_steps_yields_obj() -> None:
    assert list(collect((), None)) == [None]


def test_collect_root_none_yields_nothing() -> None:
    assert list(collect(parse("a"), None)) == []


# --- set ---------------------------------------------------------------------


def test_set_creates_missing_intermediates_with_none_padding() -> None:
    assert set_(Map(), "a.b[1].c", 1) == Map(a=Map(b=(None, Map(c=1))))
    assert set_(Map(), "a[2]", "x") == Map(a=(None, None, "x"))


def test_set_replaces_none_intermediate() -> None:
    # Deliberate divergence: pydash leaves {'a': None} unchanged.
    assert set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))
    assert set_({"a": None}, "a[0]", 1) == {"a": (1,)}


def test_set_over_mixed_containers_preserves_types_and_does_not_mutate() -> None:
    src: dict[str, Any] = {"l": [Point(x={"k": 1})], "t": (NT(1, 2),)}
    out = set_(src, "l[0].x.k", 2)
    assert out == {"l": [Point(x={"k": 2})], "t": (NT(1, 2),)}
    assert src == {"l": [Point(x={"k": 1})], "t": (NT(1, 2),)}
    assert type(out) is dict
    assert isinstance(out, dict) and out["t"] is src["t"]  # untouched subtree shared

    assert set_(src, "t[0].b", 9) == {"l": src["l"], "t": (NT(1, 9),)}


def test_set_past_end_of_list_pads() -> None:
    assert set_([1], "[3]", 4) == [1, None, None, 4]


def test_set_identity_short_circuit() -> None:
    inner = Map(c=(1, 2))
    m = Map(a=Map(b=inner))
    assert set_(m, "a.b", inner) is m
    assert set_(m, "a.b.c[1]", 2) is m
    d = {"a": [{"b": 1}]}
    assert set_(d, "a[0].b", 1) is d


def test_set_writes_to_the_slot_the_read_hit() -> None:
    assert set_(Map(a=Map({0: "x"})), "a.0", 1) == Map(a=Map({0: 1}))
    assert set_(Map(a=Map()), "a.0", 1) == Map(a=Map({"0": 1}))


def test_set_into_str_is_type_error() -> None:
    with pytest.raises(TypeError):
        set_(Map(a="hello"), "a.b", 1)


def test_set_root_with_no_steps_calls_leaf() -> None:
    assert over((), 1, lambda old, key, parent: (old, key, parent), Ctx()) == (1, None, None)


# --- leaf arguments ------------------------------------------------------------


def test_leaf_receives_old_key_parent() -> None:
    seen: list[tuple[object, Hashable | None, object]] = []

    def leaf(old: object, key: Hashable | None, parent: object) -> object:
        seen.append((old, key, parent))
        return old

    m = Map(a=Map(b=1))
    assert over(parse("a.b"), m, leaf, Ctx()) is m
    assert seen == [(1, "b", Map(b=1))]

    seen.clear()
    over(parse("a.x"), m, leaf, Ctx())
    assert seen == [(MISSING, "x", Map(b=1))]

    seen.clear()  # resolved key, not the parsed one
    over(parse("a.0"), Map(a=("v",)), leaf, Ctx())
    assert seen == [("v", 0, ("v",))]


def test_leaf_returning_missing_on_created_path_changes_nothing() -> None:
    m: Map[str, Any] = Map()
    assert over(parse("a.b.c"), m, lambda old, key, parent: old, Ctx()) is m


# --- update ------------------------------------------------------------------


def test_update_existing_and_missing() -> None:
    m = Map(a=Map(n=1))
    assert update(m, "a.n", lambda n: n + 1) == Map(a=Map(n=2))
    assert update(m, "b.n", lambda n: (n or 0) + 1) == Map(a=Map(n=1), b=Map(n=1))
    assert update(Map(a=None), "a.n", lambda n: n) == Map(a=Map(n=None))


# --- unset -------------------------------------------------------------------


def test_unset_removes_and_shifts() -> None:
    assert unset(Map(a=Map(b=1, c=2)), "a.b") == Map(a=Map(c=2))
    assert unset(Map(a=[1, 2, 3]), "a[0]") == Map(a=[2, 3])
    assert unset(Map(a=[1, 2, 3]), "a.1") == Map(a=[1, 3])
    assert unset(Map(a=Map({0: "x"})), "a.0") == Map(a=Map())


@pytest.mark.parametrize(
    ("obj", "path"),
    [
        ({"a": 1}, "a"),  # a dict with no declared type may be a TypedDict
        ({"a": 1}, "zz"),  # absent too: decided by type before data
        (Map(a=(1, 2, 3)), "a.1"),  # a tuple with no declared type may be fixed
        (Map(a=Map(b=(1,))), "a.b[9]"),
        (Map(a=1), "a.b"),  # an int has no entries
    ],
)
def test_unset_refuses_what_may_not_lose_an_entry(obj: object, path: str) -> None:
    with pytest.raises(TypeError, match="cannot remove"):
        unset(obj, path)


@pytest.mark.parametrize("path", ["zz", "a.zz", "a.b.c.d", "n.x", "a[5]"])
def test_unset_missing_path_returns_input_unchanged(path: str) -> None:
    m = Map(a=Map(b=(1,)), n=None)
    assert unset(m, path) is m


def test_unset_root_none_is_unchanged() -> None:
    assert unset(None, "a.b") is None


def test_unset_unremovable_is_type_error() -> None:
    with pytest.raises(TypeError):
        unset(NT(1, 2), "a")


def test_unset_field_admitting_none_writes_none() -> None:
    # Point's fields are Any, which admits None (triefocals-4az.86.30)
    assert unset(Point(x=1), "x") == Point(x=None)
    m = Map(p=Point(x=1))
    assert unset(m, "p.y") is m  # y already holds None: the input itself


def test_unset_missing_field_on_record_raises() -> None:
    with pytest.raises(TypeError, match="record field"):
        unset(Point(x=1), "nope")  # decided by type before data (triefocals-4az.86.20)


# --- intermediates that can't be created --------------------------------------


@dataclasses.dataclass(frozen=True, slots=True)
class NoCreate:
    """A structural step that can't create a container (like Custom/Select)."""

    transparent: ClassVar[bool] = False

    def focus(self, obj: object) -> Iterator[object]:
        yield from Prop("k").focus(obj)

    def over(self, obj: object, k: Kont, ctx: Ctx) -> object:
        return Prop("k").over(obj, k, ctx)

    def remove(self, parent: object) -> object:
        return parent

    def empty(self) -> object:
        return MISSING


@dataclasses.dataclass(frozen=True, slots=True)
class Transparent:
    """A step that doesn't move the focus (like Check)."""

    transparent: ClassVar[bool] = True

    def focus(self, obj: object) -> Iterator[object]:
        yield obj

    def over(self, obj: object, k: Kont, ctx: Ctx) -> object:
        return k(obj, None)

    def remove(self, parent: object) -> object:
        return parent

    def empty(self) -> object:
        return MISSING


NO_CREATE: tuple[Step, ...] = (Prop("a"), NoCreate())


def test_key_error_when_intermediate_cannot_be_created() -> None:
    with pytest.raises(KeyError):
        over(NO_CREATE, Map(), lambda o, k, p: 1, Ctx())
    with pytest.raises(KeyError):
        over(NO_CREATE, Map(a=None), lambda o, k, p: 1, Ctx())
    # unset never creates, so it doesn't raise
    m: Map[str, Any] = Map()
    assert over(NO_CREATE, m, lambda o, k, p: DELETE, Ctx(create=False)) is m


def _recorder(seen: list[object], result: object = None) -> Any:
    def leaf(old: object, key: Hashable | None, parent: object) -> object:
        seen.append((old, key, parent))
        return old if result is None else result

    return leaf


def test_transparent_steps_are_skipped_when_creating() -> None:
    steps: tuple[Step, ...] = (Prop("a"), Transparent(), Prop(0, seq=True))
    assert first_structural(steps[1:]) == Prop(0, seq=True)
    assert over(steps, Map(), lambda o, k, p: 1, Ctx()) == Map(a=(1,))
    # a transparent step keeps the leaf's key/parent
    seen: list[object] = []
    over((Prop("a"), Transparent()), Map(a=1), _recorder(seen), Ctx())
    assert seen == [(1, "a", Map(a=1))]


def test_transparent_only_rest_is_a_leaf_position() -> None:
    # a missing child before only-transparent steps reaches the leaf as MISSING
    seen: list[object] = []
    out = over((Prop("a"), Transparent()), Map(), _recorder(seen, 5), Ctx())
    assert seen == [(MISSING, "a", Map())]
    assert out == Map(a=5)
    # None before only-transparent steps is a real leaf value on reads
    assert list(collect((Prop("a"), Transparent()), Map(a=None))) == [None]


# --- deep paths (iterative engine: depth bounded by memory, not the limit) ------
#
# tf.set_/update/unset recurse per path token and RecursionError'd above ~330
# tokens; tf.get above ~988. pydash 8.1.0 set_ handles depth 400, so deep paths
# must keep working: the engine walks an explicit stack/spine instead of the
# Python call stack (triefocals-4az.22). The depth-400 cases here fail on the
# recursive engine at the default recursion limit even under pytest; depth 1000
# is the acceptance depth.


def _keys(n: int) -> list[str]:
    return [f"k{i}" for i in range(n)]


def _walk_deep_ref(ref: dict[str, Any], keys: list[str]) -> Any:
    node: Any = ref
    for k in keys:
        assert isinstance(node, dict)
        node = node[k]
    return node


def _walk_deep_ours(ours: object, keys: list[str]) -> Any:
    node = ours
    for k in keys:
        assert isinstance(node, Map)
        node = node[k]
    return node


def _unset_deep_expected(n: int) -> object:
    """What ``unset`` of an n-token all-``Map`` chain leaves: copy-on-write keeps
    every level above the removed leaf, so n-1 nested single-key Maps ending in an
    empty ``Map`` (cf. ``test_unset_removes_and_shifts``)."""
    node: object = Map()
    for i in range(n - 2, -1, -1):
        node = Map({f"k{i}": node})
    return node


def test_set_get_update_unset_at_depth_1000() -> None:
    keys = _keys(1000)
    m = set_(Map(), keys, 1)
    assert get(m, keys) == 1
    assert update(m, keys, lambda n: n + 1) == set_(Map(), keys, 2)
    assert unset(m, keys) == _unset_deep_expected(1000)


def test_get_missing_leaf_below_deep_path_returns_default() -> None:
    keys = _keys(1000)
    m = set_(Map(), keys, 1)
    assert get(m, keys + ["x"], "d") == "d"  # missing leaf under a 1000-deep chain
    assert get(m, keys[:-1], None) is not None
    assert get(Map(), keys, "d") == "d"  # missing from the first level


def test_set_depth_400_matches_pydash_shape() -> None:
    keys: list[Any] = _keys(400)
    ours = set_(Map(), keys, 1)
    ref: Any = pydash.set_({}, keys, 1)  # pydash 8.1.0 handles depth 400 (parity reference)
    assert _walk_deep_ours(ours, keys) == 1
    assert _walk_deep_ref(ref, keys) == 1


def test_set_deep_identity_short_circuit() -> None:
    keys = _keys(300)
    m = set_(Map(), keys, 1)
    assert set_(m, keys, 1) is m  # same value: the very object comes back
    assert update(m, keys, lambda n: n) is m  # updater returns the old value


def test_set_deep_replaces_none_intermediate_and_unset_short_circuits() -> None:
    keys = ["a", *_keys(199)]
    assert set_(Map(a=None), keys, 1) == set_(Map(), keys, 1)
    assert unset(Map(a=None), keys) == Map(a=None)  # None intermediate: nothing to remove


def test_unset_deep_missing_path_is_unchanged() -> None:
    keys = _keys(300)
    m = set_(Map(), keys, 1)
    assert unset(m, keys[:-1] + ["zz"]) is m
    assert unset(Map(a=None), keys) == Map(a=None)


def test_seq_tokens_deep() -> None:
    path: PathLike = ["a", 0, "b", 1, "c"]  # key, index, key, index, key
    assert set_(Map(), path, 7) == Map(a=(Map(b=(None, Map(c=7))),))
    assert get(set_(Map(), path, 7), path) == 7
