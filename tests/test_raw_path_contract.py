"""Pins for the raw-path token contract: where pydash's path grammar bites.

Raw paths are parsed by pydash's ``to_path_tokens`` (``_paths.parse``), so parse
parity with pydash holds by construction, and the pydash pin floats
(``pydash>=8.1.0``). The property suite never generates the spellings below:
bracketed-int list elements, backslash escapes, a tuple as the whole path, and
odd (non-str, non-int) list elements. These tests pin triefocals' behaviour on
them. ``test_tokens_match_pydash`` is the upgrade guard: if a pydash release
changes any of these grammar rules, it fails ``task check``.

Backslashes are built from ``BS`` so the count in each spelling is easy to see.
"""

from typing import Any

import pydash
import pytest
from immutables import Map
from pydash.utilities import to_path_tokens

from triefocals import at, get, has, set_, unset, update
from triefocals._paths import parse
from triefocals._steps import Prop

BS = "\\"  # one backslash

# --- parse-level pins ---------------------------------------------------------


@pytest.mark.parametrize("element", ["[0]", "[00]", "[-0]"], ids=repr)
def test_bracketed_int_list_element_is_index_zero(element: str) -> None:
    assert parse(["a", element]) == (Prop("a"), Prop(0, seq=True))


def test_bracketed_negative_list_element_is_index() -> None:
    assert parse(["a", "[-1]"]) == (Prop("a"), Prop(-1, seq=True))


@pytest.mark.parametrize("element", ["[+5]", "[0 ]", "[x]", "a[0]", "[0][1]"], ids=repr)
def test_other_bracket_list_elements_are_plain_keys(element: str) -> None:
    assert parse(["a", element]) == (Prop("a"), Prop(element))


@pytest.mark.parametrize(
    "path, key",
    [
        ([f"a{BS}.b"], "a.b"),  # list element, one backslash: escape eaten
        ([f"a{BS * 2}.b"], "a.b"),  # two backslashes: still lands on 'a.b'
        ([f"a{BS * 4}.b"], f"a{BS}.b"),  # four: the literal key a-backslash-dot-b
        (f"a{BS}.b", "a.b"),  # string, one backslash: escaped dot
        (f"a{BS * 3}.b", f"a{BS}.b"),  # string, three: the literal key
    ],
    ids=repr,
)
def test_backslash_ladder(path: Any, key: str) -> None:
    assert parse(path) == (Prop(key),)


def test_bare_tuple_is_one_key() -> None:
    assert parse(("a", "b")) == (Prop(("a", "b")),)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "element, expected",
    [
        (True, Prop(True, seq=True)),  # bool is int: an INDEX token
        (None, Prop(None)),
        (3.5, Prop(3.5)),
        (b"x", Prop(b"x")),
        (("x", 1), Prop(("x", 1))),
    ],
    ids=repr,
)
def test_odd_list_elements(element: object, expected: Prop) -> None:
    assert parse([element]) == (expected,)


# --- token-level differential vs pydash (the upgrade guard) -------------------

TRICKY_PATHS: list[Any] = [
    ["a", "[0]"],
    ["a", "[-1]"],
    ["a", "[00]"],
    ["a", "[-0]"],
    ["a", "[+5]"],
    ["a", "[0 ]"],
    ["a", "[x]"],
    ["a", "a[0]"],
    ["a", "[0][1]"],
    [f"a{BS}.b"],
    [f"a{BS * 2}.b"],
    [f"a{BS * 4}.b"],
    f"a{BS}.b",
    f"a{BS * 3}.b",
    ("a", "b"),
    [True],
    [None],
    [3.5],
    [b"x"],
    [("x", 1)],
    "a[+5]",
    "a[0 ]",
    "a[00]",
    "a[-1]",
    "[0].a",
    45,
    [45],
    "45.t",
]


@pytest.mark.parametrize("path", TRICKY_PATHS, ids=repr)
def test_tokens_match_pydash(path: Any) -> None:
    ours = [(s.key, s.seq) for s in parse(path)]
    theirs = [(t.key, t.default_factory is list) for t in to_path_tokens(path)]
    assert ours == theirs
    # == is not enough: True == 1 and 0 == -0 == False; pin the key types too.
    assert [type(k) for k, _ in ours] == [type(k) for k, _ in theirs]


# --- outcome pins ---------------------------------------------------------------


STATION = Map({"[0]": Map({"checkins": 3})})


def test_bracket_key_set_writes_a_second_branch() -> None:
    # The LC 1396 trap: a data key spelled '[0]' is re-parsed to index 0.
    out = set_(STATION, ["[0]", "checkins"], 99)
    assert out == Map({0: Map({"checkins": 99}), "[0]": Map({"checkins": 3})})
    # A round-trip does not catch it: the same spelling reads the new branch back.
    assert get(out, ["[0]", "checkins"]) == 99


def test_bracket_key_set_matches_pydash() -> None:
    expected = pydash.set_({"[0]": {"checkins": 3}}, ["[0]", "checkins"], 99)
    assert expected == {0: {"checkins": 99}, "[0]": {"checkins": 3}}


def test_bracket_key_get_cross_talk() -> None:
    data = Map({"[0]": "station", 0: "route"})
    assert get(data, ["[0]"]) == "route"
    assert pydash.get({"[0]": "station", 0: "route"}, ["[0]"]) == "route"


def test_bracket_key_escape_hatch_is_exact_key_lens() -> None:
    lens = at / "[0]" / "checkins"
    assert lens.set(STATION, 99) == Map({"[0]": Map({"checkins": 99})})
    assert lens.get(STATION) == 3


BACKSLASH_DATA = Map({f"a{BS}.b": "bs", "a.b": "dot"})


@pytest.mark.parametrize("path", [[f"a{BS * 4}.b"], f"a{BS * 3}.b"], ids=repr)
def test_backslash_key_reached_only_by_doubled_escapes(path: Any) -> None:
    assert get(BACKSLASH_DATA, path) == "bs"
    assert set_(BACKSLASH_DATA, path, 1) == Map({f"a{BS}.b": 1, "a.b": "dot"})


@pytest.mark.parametrize("path", [[f"a{BS}.b"], [f"a{BS * 2}.b"], f"a{BS}.b"], ids=repr)
def test_backslash_short_spellings_land_on_dotted_key(path: Any) -> None:
    assert get(BACKSLASH_DATA, path) == "dot"
    assert set_(BACKSLASH_DATA, path, 1) == Map({f"a{BS}.b": "bs", "a.b": 1})


def test_backslash_outcomes_match_pydash() -> None:
    paths: list[Any] = [[f"a{BS}.b"], [f"a{BS * 2}.b"], [f"a{BS * 4}.b"], f"a{BS}.b", f"a{BS * 3}.b"]
    for path in paths:
        data = {f"a{BS}.b": "bs", "a.b": "dot"}
        assert get(BACKSLASH_DATA, path) == pydash.get(data, path)
        assert dict(set_(BACKSLASH_DATA, path, 1)) == pydash.set_(data, path, 1)


def test_bare_tuple_as_whole_path() -> None:
    path: Any = ("A", "B")
    out: Map[Any, Any] = set_(Map[Any, Any](), path, 1)
    assert out == Map[Any, Any]({("A", "B"): 1})
    assert get(out, path) == 1
    assert has(out, path)
    assert unset(out, path) == Map()
    assert pydash.set_({}, path, 1) == {("A", "B"): 1}


INT_KEYED = Map({45: Map({"t": "x"})})


def test_numeric_string_segment_reads_int_key() -> None:
    assert get(INT_KEYED, "45.t") == "x"
    assert pydash.get({45: {"t": "x"}}, "45.t") == "x"


def test_numeric_string_segment_writes_int_slot() -> None:
    # Slot difference (documented in _paths.PathLike): we write to the int key the
    # read hit; pydash adds a second key '45' and its unset does nothing.
    assert set_(INT_KEYED, "45.t", 1) == Map({45: Map({"t": 1})})
    assert update(INT_KEYED, "45.t", lambda v: v + "!") == Map({45: Map({"t": "x!"})})
    assert unset(INT_KEYED, "45.t") == Map({45: Map()})
    assert pydash.set_({45: {"t": "x"}}, "45.t", 1) == {45: {"t": "x"}, "45": {"t": 1}}


def test_numeric_string_segment_creates_string_key() -> None:
    assert set_(Map(), "45.t", 1) == Map({"45": Map({"t": 1})})
    assert pydash.set_({}, "45.t", 1) == {"45": {"t": 1}}


@pytest.mark.parametrize("key", [True, None, 3.5, b"x"], ids=repr)
def test_odd_element_set_stores_the_key(key: object) -> None:
    # [True] is a seq token, but on an existing Map root it stores the key.
    out: Map[Any, Any] = set_(Map(), [key], 1)
    assert out == Map({key: 1})
    assert type(next(iter(out.keys()))) is type(key)
    assert pydash.set_({}, [key], 1) == {key: 1}


def test_negative_bracket_creation_raises_index_error() -> None:
    with pytest.raises(IndexError):
        set_(Map(), "a[-1]", 1)
    with pytest.raises(IndexError):
        pydash.set_({}, "a[-1]", 1)
