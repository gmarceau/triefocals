"""``omit`` / ``omit_by`` (triefocals-4az.49): pydash ``omit``/``omit_by``, persistent."""

from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, NamedTuple

import pytest
from immutables import Map

import triefocals as tf
from triefocals import Lens, at, path


class P(NamedTuple):
    x: int
    y: int


@dataclass(frozen=True)
class D:
    a: Any
    b: int = 0


# ---- omit: containers


def test_map_dict_tuple_list_nested() -> None:
    assert tf.omit(Map(a=Map(b=1, c=2), d=3), "a.b", "d") == Map(a=Map(c=2))
    assert tf.omit(Map(a=[1, 2, 3]), "a[0]") == Map(a=[2, 3])
    mixed = Map(a=[Map(p=1, q=[1, 2]), Map(r=1)])
    assert tf.omit(mixed, "a[0].p", "a[0].q[1]", "a[1].r") == Map(a=[Map(q=[1]), Map()])
    # a dict or tuple loses an entry only under a declared form (triefocals-4az.86.20)
    dd = at[dict[str, dict[str, int]]]
    assert tf.omit({"a": {"b": 1, "c": 2}, "d": {}}, dd // "a.b", dd // "d") == {"a": {"c": 2}}
    assert tf.omit(Map(a=(1, 2, 3)), at[Map[str, tuple[int, ...]]] // "a.0") == Map(a=(2, 3))


@pytest.mark.parametrize(
    ("obj", "p"),
    [
        ({"a": {"b": 1}}, "a.b"),  # a raw dict may be a TypedDict
        ({"a": 1}, "zz"),  # absent too: decided by type before data
        (Map(a=(1, 2, 3)), "a.0"),  # a raw tuple may be fixed
        (Map(s=5), "s.x"),  # an int has no entries
    ],
)
def test_omit_follows_the_removal_rule(obj: object, p: str) -> None:
    with pytest.raises(TypeError, match="cannot remove"):
        tf.omit(obj, p)


def test_types_preserved() -> None:
    class MyDict(dict[str, int]):
        pass

    out = tf.omit(MyDict(a=1, b=2), at[dict[str, int]] // "a")  # only a parametrized form counts
    assert type(out) is MyDict and out == {"b": 2}
    assert type(tf.omit(Map(a=[1, 2]), "a.0")["a"]) is list


def test_missing_paths_are_noops() -> None:
    m: Map[str, Any] = Map(a=Map(b=Map()), n=None, s=5)
    assert tf.omit(m, "x", "a.x", "a.b.c", "n.x", "zz.x", [["a", 9]]) is m
    assert tf.omit(m) is m
    assert tf.omit(m, []) is m  # an empty list argument is zero paths, as pydash
    d = {"a": 1}
    assert tf.omit(d, at[dict[str, int]] // "zz") is d


def test_identity_and_sharing() -> None:
    keep = Map(deep=Map(x=1))
    m = Map(a=Map(b=1, c=keep), other=keep)
    out = tf.omit(m, "a.b")
    assert out["a"]["c"] is keep and out["other"] is keep


def test_old_versions_unchanged() -> None:
    d = Map(a=Map(b=[1, 2, 3]), c=1)
    out = tf.omit(d, "a.b[0]", "c")
    assert d == Map(a=Map(b=[1, 2, 3]), c=1)
    assert out == Map(a=Map(b=[2, 3]))
    m = Map(a=Map(b=1, c=2))
    tf.omit(m, "a.b", "a.c")
    assert m == Map(a=Map(b=1, c=2))


def test_argument_flattening_as_pydash() -> None:
    m = Map(a=Map(b=1, c=2), b=2, c=3)
    assert tf.omit(m, ["a", "c"]) == Map(b=2)  # a list argument is several paths
    assert tf.omit(m, ("b", "c")) == Map(a=Map(b=1, c=2))  # so is a tuple argument
    assert tf.omit(m, [["a", "b"]]) == Map(a=Map(c=2), b=2, c=3)  # a nested list: one token path
    assert tf.omit(m, ["b", ["a", "c"]], "c") == Map(a=Map(b=1))


def test_duplicate_paths() -> None:
    assert tf.omit(Map(a=1, b=2), "a", "a", ["a"]) == Map(b=2)
    # in a sequence each index is read after the previous shift, as pydash
    assert tf.omit(Map(a=[1, 2, 3]), "a.0", "a.0") == Map(a=[3])


def test_shared_prefixes_and_parent_wins() -> None:
    m = Map(a=Map(b=1, c=2, d=3), e=1)
    assert tf.omit(m, [["a", "b"]], "a.c") == Map(a=Map(d=3), e=1)
    assert tf.omit(m, ["a", "b"]) == Map(e=1)  # a flat list argument: the keys a and b
    assert tf.omit(m, [["a", "b"], ["a", "c"], ["a"]]) == Map(e=1)
    assert tf.omit(m, "a", "a.b") == tf.omit(m, "a.b", "a") == Map(e=1)
    assert tf.omit(Map(a=Map(b=1)), "a", "a.b") == Map()


def test_several_indexes_in_argument_order() -> None:
    assert tf.omit(Map(a=[1, 2, 3, 4]), "a.0", "a.3") == Map(a=[2, 3, 4])
    assert tf.omit(Map(a=[1, 2, 3, 4]), "a.3", "a.0") == Map(a=[2, 3])
    assert tf.omit(Map(a=[1, 2, 3, 4]), "a[-1]", "a[-1]") == Map(a=[1, 2])
    # a descent and a removal around it address elements after the shift
    data = Map(a=[Map(p=1, q=2), Map(p=3)])
    assert tf.omit(data, "a.0.p", "a.0", "a.0.p") == Map(a=[Map()])


def test_top_level_namedtuple_is_a_record_not_a_sequence() -> None:
    # triefocals-5l3.17: follows unset; pydash gives {1: 2}
    p = P(1, 2)
    assert tf.omit(p) is p
    with pytest.raises(TypeError, match="cannot remove field"):
        tf.omit(p, "z")  # absent too: decided by type (triefocals-4az.86.20)
    with pytest.raises(TypeError, match="cannot remove field"):
        tf.omit(p, 0)
    with pytest.raises(TypeError, match="cannot remove field"):
        tf.omit(p, "x")


def test_top_level_sequence_gives_map_of_remaining_indices() -> None:
    assert tf.omit([1, 2, 3, 4], 0, 3) == Map({1: 2, 2: 3})
    assert tf.omit((1, 2, 3), 1) == Map({0: 1, 2: 3})
    assert tf.omit([1, 2, 3]) == Map({0: 1, 1: 2, 2: 3})  # even when nothing goes
    assert tf.omit([1, 2], at / 0) == Map({1: 2})  # a one-step lens counts as one token
    # a deeper path keeps the sequence, shifting like unset
    assert tf.omit([[1, 2], 3], "0.0") == [[2], 3]
    assert tf.omit([1, [2, 9], 3], 0, "0.0") == [[9], 3]
    with pytest.raises(TypeError, match="no declared type"):
        tf.omit((1, (2, 9), 3), 0, "0.0")  # a deeper path: a raw tuple refuses


def test_lens_and_traversal_paths() -> None:
    m = Map(a=Map(b=1, c=2), d=Map({0: "x", 1: "y"}))
    assert tf.omit(m, at / "a" / "b", path("d"), at[Map[str, Any]] / "zz") == Map(a=Map(c=2))
    assert tf.omit(m, at / "d" / 0) == Map(a=Map(b=1, c=2), d=Map({1: "y"}))  # int Map key
    # a non-Prop step (Lens.of): the optic's own unset, at its place in the arguments
    a = Lens[Any, Any].of(lambda s: s["a"], lambda s, v: s.set("a", v))
    assert tf.omit(m, a / "b", "d", a // "c") == Map(a=Map())
    with pytest.raises(TypeError):
        tf.omit(m, "d", a)  # a Lens.of focus can't be unset, as unset


def test_slot_the_read_hit() -> None:
    assert tf.omit(Map(a=Map({0: "x", 1: "y"})), "a.0") == Map(a=Map({1: "y"}))


def test_errors() -> None:
    with pytest.raises(TypeError):
        tf.omit(Map(a=1), [[]])  # the empty path, as unset
    with pytest.raises(TypeError):
        tf.omit(Map(a=1), at())
    with pytest.raises(TypeError):
        tf.omit(Map(p=P(1, 2)), "p.x", "p.y")  # a record field can't be removed
    assert tf.omit(Map(r=D(Map(k=1, j=2))), "r.a.k", "r.a.j") == Map(r=D(Map()))
    with pytest.raises(TypeError):
        tf.omit(Map(s="abc"), "s.0", "s.1")


def test_deep_paths_any_depth() -> None:
    n = 3000
    m: Map[str, Any] = Map(x=1, y=2, z=3)
    for _ in range(n):
        m = Map(a=m)
    p = ["a"] * n
    out = tf.omit(m, [[*p, "x"], [*p, "y"]])
    assert tf.get(out, p) == Map(z=3)


# ---- omit_by


def test_omit_by() -> None:
    m = Map(a=1, b="2", c=3)
    assert tf.omit_by(m, lambda v: isinstance(v, int)) == Map(b="2")
    assert tf.omit_by(m, lambda v, k: k == "a") == Map(b="2", c=3)
    assert tf.omit_by(m, lambda v: False) is m
    assert tf.omit_by([1, "x", 3], lambda v: isinstance(v, int)) == Map({1: "x"})
    assert tf.omit_by((1, 2, 3), lambda v, i: i == 0) == Map({1: 2, 2: 3})


def test_omit_by_needs_a_callable() -> None:
    with pytest.raises(TypeError, match="omit"):
        tf.omit_by(Map(a=1), "a")  # type: ignore[call-overload]


def test_omit_by_static_types() -> None:
    m: Map[str, int] = Map(a=1)
    out: Map[str, int] = tf.omit_by(m, lambda v: v > 0)
    seq: Map[int, str] = tf.omit_by(["x"], lambda v, i: i == 0)
    kept: Map[str, int] = tf.omit(m, "a")
    assert (out, seq, kept) == (Map(), Map(), Map())


def test_omit_by_nothing_flagged_identity() -> None:
    m = Map(a=1, b=2)
    assert tf.omit_by(m, lambda v: False) is m  # a Map may come back as obj itself
    for seq in ([1, 2], (1, 2)):
        out = tf.omit_by(seq, lambda v: False)
        assert isinstance(out, Map) and out == Map({0: 1, 1: 2})  # a list/tuple never does


def test_omit_by_predicate_raising_propagates() -> None:
    def boom(v: object) -> bool:
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        tf.omit_by(Map(a=1), boom)
    with pytest.raises(ValueError, match="boom"):
        tf.omit_by([1], boom)
    with pytest.raises(ValueError, match="boom"):
        tf.omit_by((1,), boom)


def test_omit_by_namedtuple_raises() -> None:
    # a record, not a sequence (triefocals-5l3.17); pydash gives {1: 2}
    with pytest.raises(TypeError):
        tf.omit_by(P(1, 2), lambda v: v == 1)  # statically a tuple: only the runtime refuses


@pytest.mark.parametrize("obj", [{"a": 1, "b": 2}, OrderedDict(a=1), {}])
def test_omit_by_dict_raises(obj: dict[str, int]) -> None:
    # Map, list and tuple only (triefocals-4az.86.29); pydash gives a dict
    with pytest.raises(TypeError, match="omit_by needs a Map, a list or a tuple, got"):
        tf.omit_by(obj, lambda v: v == 1)  # type: ignore[call-overload]
    with pytest.raises(TypeError):  # type before data: nothing flagged still refuses
        tf.omit_by(obj, lambda v: False)  # type: ignore[call-overload]


def test_omit_by_three_arg_predicate_raises_as_pydash() -> None:
    with pytest.raises(TypeError):
        tf.omit_by(Map(a=1), lambda v, k, o: True)  # type: ignore[arg-type, misc]


@pytest.mark.parametrize("obj", [D(1), "abc", None])
def test_omit_by_non_container_raises(obj: object) -> None:
    # pydash returns {} here (divergence filed as a docs bead off triefocals-5l3.13)
    with pytest.raises(TypeError, match="omit_by needs a Map, a list or a tuple, got"):
        tf.omit_by(obj, lambda v: True)  # type: ignore[call-overload]
