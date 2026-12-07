"""Self-tests for the shared path strategies (PT-F3)."""

from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import KEY_ALPHABET, FrozenRec, NTRec, containers, is_container, is_record
from strategies.paths import (
    MAX_PATH_LEN,
    SPELLING_NAMES,
    TOTAL_SPELLINGS,
    Token,
    any_path,
    bracket,
    dotted,
    existing_paths,
    existing_prefixes,
    has_existing_path,
    lens_for,
    near_paths,
    spellings,
    tokens,
    walk,
)
from triefocals import Lens, get, has
from triefocals._paths import parse

MISS = object()


def _steps(sp: Any) -> Any:
    return sp.steps if isinstance(sp, Lens) else parse(sp)


@given(tokens())
def test_tokens_alphabet(t: Token) -> None:
    assert not isinstance(t, bool)
    assert t in KEY_ALPHABET or (isinstance(t, int) and 0 <= t <= 3)


@given(any_path())
def test_renderers_are_total(toks: list[Token]) -> None:
    sp = spellings(toks)
    assert set(sp) <= set(SPELLING_NAMES)
    assert TOTAL_SPELLINGS <= set(sp)
    assert ("dotted" in sp) == (bool(toks) and all(isinstance(t, str) for t in toks))
    assert ("bracket" in sp) == bool(toks)
    assert ("int" in sp) == (len(toks) == 1 and isinstance(toks[0], int))
    for v in sp.values():
        assert not isinstance(v, tuple)  # a tuple is not a path


@given(any_path())
def test_string_and_lens_spellings_parse_to_the_list_steps(toks: list[Token]) -> None:
    want = parse(list(toks))
    for name, sp in spellings(toks).items():
        if name == "int":
            continue  # a bare int parses as a key token (seq=False); same slot, see paths.py
        assert _steps(sp) == want, name


@given(st.data(), containers())
def test_existing_paths_land_on_existing_values(data: st.DataObject, s: Any) -> None:
    assume(has_existing_path(s))
    toks = data.draw(existing_paths(s))
    assert 1 <= len(toks)
    want = walk(s, toks)
    assert has(s, list(toks))
    assert get(s, list(toks)) == want


@given(st.data(), containers())
def test_existing_prefixes_focus_containers(data: st.DataObject, s: Any) -> None:
    assume(has_existing_path(s))
    toks = data.draw(existing_prefixes(s))
    focus = get(s, list(toks)) if toks else s
    assert is_container(focus)
    assert focus == walk(s, toks)


@given(st.data(), containers())
def test_every_spelling_resolves_like_the_token_list(data: st.DataObject, s: Any) -> None:
    assume(has_existing_path(s))
    toks = data.draw(existing_paths(s))
    want = get(s, list(toks))
    for name, sp in spellings(toks, s).items():
        assert get(s, sp) == want, name


@given(st.data(), containers())
def test_near_paths(data: st.DataObject, s: Any) -> None:
    assume(has_existing_path(s))
    toks, n = data.draw(near_paths(s))
    assert 0 <= n <= 2
    prefix = toks[: len(toks) - n]
    focus = walk(s, prefix)
    if n:
        assert is_container(focus) and not is_record(focus)
        assert not has(s, list(toks))
        assert get(s, list(toks), default=MISS) is MISS
        for name, sp in spellings(toks, s).items():
            assert get(s, sp, default=MISS) is MISS, name
    elif toks:
        assert get(s, list(toks)) == focus


@given(containers(), any_path())
def test_any_path_spellings_agree_with_the_token_list(s: Any, toks: list[Token]) -> None:
    """Even across None, leaves and records, every spelling reads like the list."""
    try:
        want = get(s, list(toks), default=MISS)
    except Exception as e:  # noqa: BLE001 - the spellings must fail the same way
        for sp in spellings(toks, s).values():
            with pytest.raises(type(e)):
                get(s, sp, default=MISS)
        return
    assert len(toks) <= MAX_PATH_LEN
    for name, sp in spellings(toks, s).items():
        got = get(s, sp, default=MISS)
        assert got is want if want is MISS else got == want, name


# ---- example-based pins


def test_spellings_examples() -> None:
    assert dotted(["a", "0"]) == "a.0"
    assert dotted(["a", 0]) is None
    assert dotted([]) is None
    assert bracket(["a", 0, "b"]) == "a[0].b"
    assert bracket([0, "a", 1, 2]) == "[0].a[1][2]"
    assert bracket(["0", 1]) == "0[1]"
    assert bracket([]) is None
    assert spellings([2])["int"] == 2
    assert "int" not in spellings(["0"])


def test_str_int_collision_reads() -> None:
    s = Map({"0": "s", 0: "i"})
    assert {n: get(s, sp) for n, sp in spellings(["0"]).items()} == dict.fromkeys(
        TOTAL_SPELLINGS | {"dotted", "bracket"}, "s"
    )
    assert {n: get(s, sp) for n, sp in spellings([0]).items()} == dict.fromkeys(
        TOTAL_SPELLINGS | {"bracket", "int"}, "i"
    )


def test_lens_for_uses_attr_under_records() -> None:
    s = Map(r=FrozenRec(a=1, b=NTRec(a=2, b=3)))
    assert lens_for(["r", "b", "a"], s).get(s) == 2
    assert lens_for(["r", "b", 1], s).get(s) == 3
    # the same steps up to .attr's record flag
    assert [(p.key, p.seq) for p in lens_for(["r", "b", "a"], s).steps] == [  # type: ignore[attr-defined]
        (p.key, p.seq) for p in lens_for(["r", "b", "a"]).steps  # type: ignore[attr-defined]
    ]
