"""PT-D4: targeted coverage of the bool / int / float key collision.

``bool`` subclasses ``int``: ``True == 1 == 1.0`` and ``False == 0 == 0.0``, with
equal hashes. A ``dict`` or an ``immutables.Map`` therefore sees each group as
ONE key. The shared PT-F2 key alphabet leaves bools out on purpose (they would
silently collapse generated mappings); this module covers the collision instead.

The documented contract, verified here for both container families:

- bool (and float) keys are legal, in data and as path tokens (raw paths and
  ``.key()``), but collapse onto their equal int;
- reading through any member of a group finds the slot (``get``, ``has``,
  ``Map.__getitem__``): ``Map({True: 'x'})[1] == 'x'`` and
  ``Map({1: 'x'})[True] == 'x'``;
- writing through any member overwrites the existing slot: the FIRST-inserted
  key object is kept, the LAST value wins (``set_(Map({1: 'a'}), [True], 'b')``
  is ``Map({1: 'b'})``, exactly one key whose type is still ``int``);
  ``update`` behaves the same; ``unset`` removes the equal key whatever its type;
- a write through a token with no equal key adds that token object as the key
  (``set_(Map(), [True], 'b')`` keys on ``True``, not ``1``);
- no crash, never a duplicate key, and the Map side thawed equals the dict side
  (key types included). On plain dicts the results match pydash 8.1.0.

The reference model is plain Python: ``m = dict(d); m[tok] = v`` (or
``m.pop(tok, None)``) - dict assignment already keeps the first key object and
the last value. Results are compared as ``(type(k), k, v)`` so a key that
equals but changed type (``1`` -> ``True``) is caught.

Side note, not part of the collision contract: on sequences a bool token is a
legal index (``('x', 'y')[True]`` is ``'y'``), so tokens here are only used on
mappings.
"""

from typing import Any

import pydash
import pytest
from hypothesis import given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import thaw
from triefocals import at, get, has, set_, unset, update

# Each group is one key to dict / Map.
COLLIDING_KEYS: list[Any] = [True, 1, 1.0, False, 0, 0.0, "a"]


def rm(m: Any, toks: list[Any]) -> Any:
    """``unset``; a dict loses a key only under a declared form (triefocals-4az.86.20)."""
    return unset(m, at[dict[Any, Any]] // toks) if type(m) is dict else unset(m, toks)


def typed(m: Any) -> list[tuple[type, Any, Any]]:
    """Items with their key's exact type, so ``1`` vs ``True`` is visible.

    Order-free (Map does not keep insertion order); values are thawed."""
    return sorted(((type(k), k, thaw(v)) for k, v in m.items()), key=repr)


def assert_same_mapping(got: Any, want: dict[Any, Any]) -> None:
    assert len(got) == len(want)
    assert typed(got) == typed(want)


# ---- examples: the cases named in the bead


@pytest.mark.parametrize("family", [Map, dict])
def test_bool_token_overwrites_int_key(family: Any) -> None:
    got = set_(family({1: "a"}), [True], "b")
    assert isinstance(got, family)
    assert len(got) == 1
    [(k, v)] = got.items()
    assert type(k) is int and k == 1 and v == "b"


@pytest.mark.parametrize("family", [Map, dict])
def test_int_token_overwrites_bool_key_keeps_bool(family: Any) -> None:
    got = set_(family({True: "a"}), [1], "b")
    [(k, v)] = got.items()
    assert type(k) is bool and k is True and v == "b"


@pytest.mark.parametrize("family", [Map, dict])
def test_false_zero_and_float_collide(family: Any) -> None:
    got = set_(family({0: "a"}), [False], "b")
    assert typed(got) == [(int, 0, "b")]
    got = set_(family({1.0: "a"}), [1], "b")
    assert typed(got) == [(float, 1.0, "b")]
    got = set_(family({False: "a"}), [0.0], "b")
    assert typed(got) == [(bool, False, "b")]


@pytest.mark.parametrize("family", [Map, dict])
def test_true_and_false_do_not_collide(family: Any) -> None:
    got = set_(family({1: "a"}), [False], "b")
    assert typed(got) == sorted([(int, 1, "a"), (bool, False, "b")], key=repr)


def test_map_getitem_crosses_the_collision() -> None:
    bool_keyed: Map[Any, str] = Map({True: "x"})
    assert bool_keyed[1] == "x"
    assert Map({1: "x"})[True] == "x"
    assert Map({0: "x"})[False] == "x"
    assert Map({1.0: "x"})[True] == "x"
    bool_dict: dict[Any, str] = {True: "x"}
    assert bool_dict[1] == "x"
    assert {1: "x"}[True] == "x"


@pytest.mark.parametrize("family", [Map, dict])
@pytest.mark.parametrize(("key", "tok"), [(True, 1), (1, True), (0, False), (False, 0.0), (1.0, True)])
def test_reads_cross_the_collision(family: Any, key: Any, tok: Any) -> None:
    d = family({key: "x"})
    assert get(d, [tok]) == "x"
    assert has(d, [tok])
    assert at().key(tok).get(d) == "x"


@pytest.mark.parametrize("family", [Map, dict])
def test_unset_removes_the_equal_key(family: Any) -> None:
    assert len(rm(family({1: "a", "a": 0}), [True])) == 1
    assert len(rm(family({True: "a"}), [1.0])) == 0
    assert typed(rm(family({1: "a"}), [False])) == [(int, 1, "a")]


@pytest.mark.parametrize("family", [Map, dict])
def test_missing_key_is_created_with_the_token_object(family: Any) -> None:
    assert typed(set_(family(), [True], "b")) == [(bool, True, "b")]
    assert typed(set_(family(), [1.0], "b")) == [(float, 1.0, "b")]


def test_map_construction_keeps_first_key_last_value() -> None:
    pairs = [(True, "x"), (1, "y"), (1.0, "z")]
    assert typed(Map(pairs)) == typed(dict(pairs)) == [(bool, True, "z")]


@pytest.mark.parametrize("family", [Map, dict])
def test_nested_path_through_collided_key(family: Any) -> None:
    d = family({1: family({"k": 1})})
    got = set_(d, [True, "j"], 2)
    assert typed(got) == [(int, 1, {"k": 1, "j": 2})]
    got = update(d, [1.0, "k"], lambda v: v + 1)
    assert get(got, [True, "k"]) == 2
    assert [type(k) for k in got] == [int]


# ---- properties: random collided mappings vs the plain-dict model

keys = st.sampled_from(COLLIDING_KEYS)
pairs = st.lists(st.tuples(keys, st.integers(-9, 9)), max_size=8)


@given(pairs, keys, st.integers(-9, 9))
def test_set_matches_dict_assignment(ps: list[tuple[Any, int]], tok: Any, v: int) -> None:
    model = dict(ps)
    model[tok] = v
    for family in (Map, dict):
        got = set_(family(dict(ps)), [tok], v)
        assert_same_mapping(got, model)
        assert_same_mapping(at().key(tok).set(family(dict(ps)), v), model)
        assert get(got, [tok]) == v
    assert typed(thaw(set_(Map(dict(ps)), [tok], v))) == typed(set_(dict(ps), [tok], v))


@given(pairs, keys)
def test_update_matches_dict_assignment(ps: list[tuple[Any, int]], tok: Any) -> None:
    model = dict(ps)
    model[tok] = model.get(tok, 0) + 1
    for family in (Map, dict):
        got = update(family(dict(ps)), [tok], lambda x: x + 1, default=0)
        assert_same_mapping(got, model)


@given(pairs, keys)
def test_unset_matches_dict_pop(ps: list[tuple[Any, int]], tok: Any) -> None:
    model = dict(ps)
    model.pop(tok, None)
    for family in (Map, dict):
        assert_same_mapping(rm(family(dict(ps)), [tok]), model)


@given(pairs, keys)
def test_reads_match_dict_lookup(ps: list[tuple[Any, int]], tok: Any) -> None:
    model = dict(ps)
    for family in (Map, dict):
        d = family(model)
        assert has(d, [tok]) == (tok in model)
        if tok in model:
            assert get(d, [tok]) == model[tok]
            assert d[tok] == model[tok]


@given(pairs, keys, st.integers(-9, 9))
def test_plain_dict_matches_pydash(ps: list[tuple[Any, int]], tok: Any, v: int) -> None:
    model = dict(ps)
    assert typed(set_(model, [tok], v)) == typed(pydash.set_(dict(model), [tok], v))
    assert get(model, [tok], default=None) == pydash.get(model, [tok])
    assert has(model, [tok]) == pydash.has(model, [tok])
