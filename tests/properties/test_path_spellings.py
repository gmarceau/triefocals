"""PT-L5: every raw-path spelling of the same tokens gives identical results.

For one token list, PT-F3 ``spellings`` renders the dotted string, bracket string,
bare int, token list, ``path(...)``, ``at().path(...)`` and ``at() // p`` (the
partial ones only where they can spell those tokens; see the table in
``strategies/paths.py``). The ``.key``/``.index``/``.attr`` chain is PT-L6's
subject and is left out here.

Each op (``get``, ``get`` with a default, ``has``, ``set_``, ``update``,
``unset``) runs once per spelling and the outcomes must all agree:

- a returned value compares ``==`` (Map/tuple/records compare structurally, so
  no thaw is needed: every spelling runs on the same input);
- whether the result ``is`` the input (the identity short-circuit of ``set_``
  writing back the value already there, and of ``unset`` on a missing path)
  agrees too;
- a raised exception agrees on its type (the message names the spelling, e.g.
  ``KeyError('a.b')`` vs ``KeyError(['a', 'b'])``, so it is not compared);
- ``update``'s updater sees the same ``(value, key, parent)`` under every spelling.

Paths mix existing paths, near paths (existing prefix plus absent segments) and
arbitrary token lists (crossing leaves, ``None``, records or nothing).

Finding: ``unset`` on the empty path disagrees (raw ``[]`` returns the input, the
lens spellings raise ``TypeError``) - bug triefocals-4az.29, pinned and xfailed
in ``test_unset_empty_path_agrees``.
"""

from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import containers, leaves
from strategies.paths import (
    Spelling,
    Token,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
    spellings,
)
from triefocals import get, has, set_, unset, update

type Outcome = tuple[str, Any, bool]
"""``('ok', value, value is input)`` or ``('raise', exception type, False)``."""


def raw_spellings(toks: list[Token]) -> dict[str, Spelling]:
    """Every PT-F3 spelling of ``toks`` except the lens chain (PT-L6)."""
    out = spellings(toks)
    del out["lens"]
    return out


def outcome(s: object, run: Callable[[Spelling], Any], p: Spelling) -> Outcome:
    try:
        r = run(p)
    except Exception as e:
        return ("raise", type(e), False)
    return ("ok", r, r is s)


def assert_agree(s: object, toks: list[Token], run: Callable[[Spelling], Any]) -> None:
    sp = raw_spellings(toks)
    results = {name: outcome(s, run, p) for name, p in sp.items()}
    ref = results["list"]
    for name, got in results.items():
        assert got == ref, f"{name} {sp[name]!r}: {got!r} != list {toks!r}: {ref!r}"


@st.composite
def paths_for(draw: st.DrawFn, s: object) -> list[Token]:
    """An existing path, a near path, or an arbitrary token list for ``s``."""
    options: list[st.SearchStrategy[list[Token]]] = [any_path()]
    if has_existing_path(s):
        options += [existing_paths(s), near_paths(s).map(lambda pn: pn[0])]
    return draw(st.one_of(options))


@given(st.data(), containers())
def test_get_agrees(data: st.DataObject, s: Any) -> None:
    toks = data.draw(paths_for(s), label="tokens")
    assert_agree(s, toks, lambda p: get(s, p))


@given(st.data(), containers(), leaves())
def test_get_default_agrees(data: st.DataObject, s: Any, d: Any) -> None:
    toks = data.draw(paths_for(s), label="tokens")
    assert_agree(s, toks, lambda p: get(s, p, d))


@given(st.data(), containers())
def test_has_agrees(data: st.DataObject, s: Any) -> None:
    toks = data.draw(paths_for(s), label="tokens")
    assert_agree(s, toks, lambda p: has(s, p))


@given(st.data(), containers(), leaves())
def test_set_agrees(data: st.DataObject, s: Any, v: Any) -> None:
    toks = data.draw(paths_for(s), label="tokens")
    assert_agree(s, toks, lambda p: set_(s, p, v))


@given(st.data(), containers())
def test_set_existing_value_identity_agrees(data: st.DataObject, s: Any) -> None:
    """Writing back the value already there: every spelling returns ``s`` itself."""
    if not has_existing_path(s):
        return
    toks = data.draw(existing_paths(s), label="tokens")
    v = get(s, toks)
    for name, p in raw_spellings(toks).items():
        assert set_(s, p, v) is s, name


@given(st.data(), containers(), leaves(), st.booleans())
def test_update_agrees(data: st.DataObject, s: Any, d: Any, with_default: bool) -> None:
    toks = data.draw(paths_for(s), label="tokens")

    def run(p: Spelling) -> tuple[Any, bool, list[tuple[Any, Any, Any]]]:
        calls: list[tuple[Any, Any, Any]] = []

        def f(old: Any, key: Any, parent: Any) -> Any:
            calls.append((old, key, parent))
            return ("new", old)

        r = update(s, p, f, default=d) if with_default else update(s, p, f)
        return r, r is s, calls

    assert_agree(s, toks, run)


@given(st.data(), containers())
def test_unset_agrees(data: st.DataObject, s: Any) -> None:
    """Non-empty paths; the empty path is ``test_unset_empty_path_agrees``."""
    toks = data.draw(paths_for(s).filter(bool), label="tokens")
    assert_agree(s, toks, lambda p: unset(s, p))


# triefocals-4az.29: raw unset(s, []) returns s; path([]) / at().path([]) / at() // []
# raise TypeError (identity lens). Remove the xfail when that bug is fixed.
@pytest.mark.xfail(strict=True, reason="triefocals-4az.29")
@example(s=Map())
@given(containers())
def test_unset_empty_path_agrees(s: Any) -> None:
    assert_agree(s, [], lambda p: unset(s, p))
