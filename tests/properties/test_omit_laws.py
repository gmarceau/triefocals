"""``omit`` / ``omit_by`` self-consistency laws, beyond the pydash oracle (PT-O1).

``test_omit_pydash_oracle`` compares against pydash on dict/list data. These laws
tie ``omit`` to the rest of triefocals on every container family (Map/tuple,
dict/list, records) and every path spelling:

* one path: ``omit(s, [toks]) == unset(s, toks)``, except a top-level
  ``list``/``tuple`` with a one-token path, which becomes a ``Map`` of the
  remaining indices first (``omit((1, 2, 3), 0) == Map({1: 2, 2: 3})``);
* a ``list``/``tuple`` *argument* is several paths, flattened one level
  (the TRAP: ``omit(s, ["a", "b"])`` removes ``a`` and ``b``, not ``a.b``);
* identity and sharing: ``omit(s)`` is ``s`` (a new ``Map`` for a top-level
  sequence), a nothing-removed omit is ``s`` itself, untouched subtrees are shared;
* several sequence indices apply in argument order, each after the previous
  shift (but no shift in the ``Map`` of a top-level sequence); a parent key and
  its child together remove the parent whatever the order;
* ``omit(s, *ps)`` is the left fold of ``unset`` (cheap, near tautological);
* ``omit_by(s, pred) == omit(s, *flagged_keys)``, keys passed bare;
* every spelling of a path (token list, lens, dotted/bracket strings, bare int,
  ``path()``, ``at().path``, ``at() // ...``) gives the same ``omit`` result.

A top-level namedtuple record is caught by the sequence rule (pydash parity, but
it silently keeps the field ``unset`` refuses to remove): bug triefocals-5l3.17,
pinned by the strict xfail at the bottom and skipped by the other laws.
"""

from functools import partial, reduce
from typing import Any

import pytest
from hypothesis import assume, event, example, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import (
    KEY_ALPHABET,
    NTRec,
    containers,
    is_record,
    leaves,
    values,
)
from strategies.paths import (
    Token,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
    spellings,
    step_choices,
    walk,
)
from test_lens_path_equivalence import Outcome, cases, outcome, tag
from triefocals import omit, omit_by, set_, unset

NT_BUG = "triefocals-5l3.17"


def is_namedtuple(x: object) -> bool:
    return isinstance(x, tuple) and is_record(x)


def is_seq(x: object) -> bool:
    """A plain list/tuple (the containers ``omit`` turns into a Map at the top)."""
    return isinstance(x, (list, tuple)) and not is_record(x)


def index_map(s: Any) -> Map[int, Any]:
    return Map(enumerate(s))


@st.composite
def paths_on(draw: st.DrawFn, s: object) -> list[Token]:
    """An existing, near-miss or arbitrary path into ``s``."""
    kinds = ["any"]
    if has_existing_path(s):
        kinds += ["existing", "existing", "near"]
    kind = draw(st.sampled_from(kinds))
    if kind == "existing":
        return draw(existing_paths(s))
    if kind == "near":
        return draw(near_paths(s))[0]
    return draw(any_path())


@st.composite
def multi_cases(draw: st.DrawFn) -> tuple[Any, list[list[Token]]]:
    """``(s, paths)``: PT-L6 data plus 0-4 paths into it (a duplicate now and then)."""
    s, toks = draw(cases())
    paths = [toks, *draw(st.lists(paths_on(s), max_size=3))]
    paths = paths[: draw(st.integers(0, len(paths)))]
    dup: bool = draw(st.booleans())
    if paths and dup:
        paths.append(draw(st.sampled_from(paths)))
    return s, paths


def shallow(s: object, paths: list[list[Token]]) -> bool:
    """``omit`` switches ``s`` to a Map of its indices (every path one token)."""
    return isinstance(s, (list, tuple)) and all(len(p) == 1 for p in paths)


def unset_fold(s: Any, paths: list[list[Token]]) -> Outcome:
    start = index_map(s) if shallow(s, paths) else s
    return outcome(lambda: reduce(lambda acc, p: unset(acc, list(p)), paths, start))


# ---- one path: omit == unset, except the sequence-to-Map switch


@given(cases())
@example(((1, 2, 3), [0]))  # top-level tuple, one token: Map of the remaining indices
@example(([1, 2, 3], ["0"]))  # str token: int-key fallback on the index Map
@example(([[1, 2], 3], [0, 0]))  # deeper path: stays a list, same as unset
@example((Map(a=Map(b=1), b=2), ["a", "b"]))  # wrapped: one path a.b, b stays
def test_omit_one_path_is_unset(case: tuple[Any, list[Token]]) -> None:
    s, toks = case
    assume(not is_namedtuple(s))  # triefocals-5l3.17
    got = outcome(lambda: omit(s, [list(toks)]))
    if shallow(s, [toks]):
        event("omit one path: sequence -> Map")
        assert got == outcome(lambda: unset(index_map(s), list(toks)))
        (t,) = toks
        if isinstance(t, int) and t < len(s):
            want = Map({j: v for j, v in enumerate(s) if j != t})
            assert got == ("ok", tag(want))
        return
    event(f"omit one path: {got[0]}")
    assert got == outcome(lambda: unset(s, list(toks)))


# ---- the TRAP: a list/tuple argument is several paths, flattened one level


@given(cases())
@example((Map(a=Map(b=1), b=2), ["a", "b"]))  # removes a and b: Map(), not Map(a=Map(), b=2)
@example(((1, 2, 3), [0, 0]))  # two one-token paths on a tuple: no shift in the Map
def test_list_argument_is_several_paths(case: tuple[Any, list[Token]]) -> None:
    s, toks = case
    want = outcome(lambda: omit(s, *toks))
    assert outcome(lambda: omit(s, list(toks))) == want
    assert outcome(lambda: omit(s, tuple(toks))) == want
    assert outcome(lambda: omit(s, *[[t] for t in toks])) == want  # each token its own path
    if len(toks) >= 2 and isinstance(s, (Map, dict)):
        # the trap is real: unless removing a.b happens to equal removing a and b
        one_path = outcome(lambda: omit(s, [list(toks)]))
        event("trap: flat list vs one path " + ("differ" if want != one_path else "agree"))


def test_trap_example() -> None:
    s = Map(a=Map(b=1), b=2)
    assert omit(s, ["a", "b"]) == Map()
    assert omit(s, [["a", "b"]]) == Map(a=Map(), b=2)


# ---- identity and sharing


@given(containers())
def test_omit_nothing(s: Any) -> None:
    assume(not is_namedtuple(s))  # triefocals-5l3.17
    r = omit(s)
    if is_seq(s):
        assert isinstance(r, Map) and r is not s
        assert tag(r) == tag(index_map(s))
        assert omit(s, []) is not r  # a new Map every time
    else:
        assert r is s
        assert omit(s, []) is s
        assert omit(s, ()) is s


@given(multi_cases())
def test_nothing_removed_is_s_itself_and_untouched_subtrees_are_shared(
    case: tuple[Any, list[list[Token]]],
) -> None:
    s, paths = case
    assume(not is_namedtuple(s))  # triefocals-5l3.17
    before = tag(s)
    got = outcome(lambda: omit(s, [list(p) for p in paths]))
    assert tag(s) == before  # nothing mutated
    if got[0] == "raise" or shallow(s, paths):
        return
    r = omit(s, [list(p) for p in paths])
    if got[1] == before:
        event("nothing removed")
        assert r is s
        return
    event("something removed")
    if isinstance(s, (Map, dict)) and isinstance(r, (Map, dict)):
        for k, v in r.items():
            if k in s and tag(v) == tag(s[k]):
                assert v is s[k], k


# ---- sequence indices in argument order; parent and child


def _inner_seqs(s: object, prefix: tuple[Token, ...] = ()) -> list[list[Token]]:
    """Every non-empty path to a plain list/tuple inside ``s``."""
    out: list[list[Token]] = []
    for t, child in step_choices(s):
        p = (*prefix, t)
        if is_seq(child):
            out.append(list(p))
        out += _inner_seqs(child, p)
    return out


@st.composite
def seq_index_cases(draw: st.DrawFn) -> tuple[Any, list[Token], list[int]]:
    """``(s, prefix, indices)``: ``walk(s, prefix)`` is a list/tuple below the top."""
    s, _ = draw(cases())
    found = _inner_seqs(s)
    if found:
        prefix = draw(st.sampled_from(found))
    else:
        seq = draw(st.lists(values(8), max_size=5).map(draw(st.sampled_from([list, tuple]))))
        s = draw(st.sampled_from([Map, dict]))({"a": seq})
        prefix = ["a"]
    n = len(walk(s, prefix))
    indices = draw(st.lists(st.integers(0, n + 1), min_size=1, max_size=5))
    return s, prefix, indices


@given(seq_index_cases())
@example((Map(a=(1, 2, 3, 4)), ["a"], [0, 3]))  # 3 is out of range after the shift
@example(({"a": [1, 2, 3, 4]}, ["a"], [3, 0]))
@example(({"a": [1, 2, 3]}, ["a"], [0, 0]))  # a duplicate index removes two elements
def test_sequence_indices_apply_in_order_after_each_shift(
    case: tuple[Any, list[Token], list[int]],
) -> None:
    s, prefix, indices = case
    focus = walk(s, prefix)
    model = list(focus)
    for i in indices:
        if i < len(model):
            del model[i]
    want = outcome(lambda: set_(s, list(prefix), type(focus)(model)))
    assert outcome(lambda: omit(s, *[[[*prefix, i]] for i in indices])) == want


@st.composite
def top_seq_indices(draw: st.DrawFn) -> tuple[Any, list[int]]:
    s = draw(st.lists(leaves(), max_size=5).map(draw(st.sampled_from([list, tuple]))))
    return s, draw(st.lists(st.integers(0, len(s) + 1), max_size=5))


@given(top_seq_indices())
@example(((1, 2, 3, 4), [0, 0, 3]))  # the Map does not shift: 0 twice is one removal
def test_top_level_sequence_indices_do_not_shift(case: tuple[Any, list[int]]) -> None:
    s, indices = case
    want = Map({j: v for j, v in enumerate(s) if j not in indices})
    for r in (omit(s, *indices), omit(s, indices), omit(s, *[[i] for i in indices])):
        assert isinstance(r, Map) and tag(r) == tag(want)


def _all_paths(s: object, prefix: tuple[Token, ...] = ()) -> list[tuple[Token, ...]]:
    out: list[tuple[Token, ...]] = []
    for t, child in step_choices(s):
        p = (*prefix, t)
        out += [p, *_all_paths(child, p)]
    return out


def _removes_a_key(s: object, parent: tuple[Token, ...]) -> bool:
    """``parent``'s last step removes a Map/dict key with no int-fallback twin
    (removing str '0' would leave the int key 0 readable under the same token)."""
    holder, k = walk(s, list(parent[:-1])), parent[-1]
    if not isinstance(holder, (Map, dict)):
        return False
    return not (isinstance(k, str) and k.isdigit() and int(k) in holder)


@st.composite
def parent_child_cases(draw: st.DrawFn) -> tuple[Any, list[Token], list[Token]]:
    """``(s, parent, child)``: existing paths, ``child`` strictly below ``parent``,
    whose last step removes a key of a Map/dict (an index would shift a sibling
    under the child path; a record field can't be removed)."""
    s, _ = draw(cases())
    pairs = [
        (p, c)
        for c in _all_paths(s)
        for j in range(1, len(c))
        if _removes_a_key(s, p := c[:j])
    ]
    if not pairs:
        inner = draw(containers().filter(has_existing_path))
        s = draw(st.sampled_from([Map, dict]))({"k": inner})
        pairs = [(("k",), ("k", *c)) for c in _all_paths(inner)]
    parent, child = draw(st.sampled_from(pairs))
    return s, list(parent), list(child)


@given(parent_child_cases())
@example((Map(a=Map(b=1)), ["a"], ["a", "b"]))
@example(({"a": [{"p": 1}]}, ["a"], ["a", 0, "p"]))
def test_parent_and_child_remove_the_parent_in_any_order(
    case: tuple[Any, list[Token], list[Token]],
) -> None:
    s, parent, child = case
    assume(outcome(lambda: unset(s, list(child)))[0] == "ok")  # e.g. not a record field
    want = outcome(lambda: unset(s, list(parent)))
    assert want[0] == "ok"
    assert outcome(lambda: omit(s, [list(parent)], [list(child)])) == want
    assert outcome(lambda: omit(s, [list(child)], [list(parent)])) == want


def test_sequence_parent_then_child_hits_the_shifted_sibling() -> None:
    """The fold, not 'remove the parent': after ``a.0`` goes, ``a.0.0`` reads the next one."""
    s = Map(a=((1, 2), (3, 4)))
    assert omit(s, [["a", 0], ["a", 0, 0]]) == Map(a=((4,),))
    assert omit(s, [["a", 0, 0], ["a", 0]]) == Map(a=((3, 4),))


# ---- the fold, and spelling agreement


@given(multi_cases())
def test_omit_is_the_unset_fold(case: tuple[Any, list[list[Token]]]) -> None:
    s, paths = case
    assume(not is_namedtuple(s))  # triefocals-5l3.17
    want = unset_fold(s, paths)
    assert outcome(lambda: omit(s, *[[list(p)] for p in paths])) == want  # one arg per path
    assert outcome(lambda: omit(s, [list(p) for p in paths])) == want  # one list of paths


@given(cases())
def test_every_spelling_of_one_path_omits_the_same(case: tuple[Any, list[Token]]) -> None:
    s, toks = case
    want = outcome(lambda: omit(s, [list(toks)]))
    assert outcome(lambda: omit(s, (list(toks),))) == want
    for name, sp in spellings(toks, s).items():
        if name != "list":
            assert outcome(partial(omit, s, sp)) == want, name


@given(multi_cases(), st.data())
def test_mixed_spellings_of_several_paths_omit_the_same(
    case: tuple[Any, list[list[Token]]], data: st.DataObject
) -> None:
    s, paths = case
    want = outcome(lambda: omit(s, *[[list(p)] for p in paths]))
    args: list[Any] = []
    for p in paths:
        sp = spellings(p, s)
        name = data.draw(st.sampled_from(sorted(sp)))
        event(f"spelling: {name}")
        args.append([sp[name]] if name == "list" else sp[name])
    assert outcome(lambda: omit(s, *args)) == want


# ---- omit_by == omit of the flagged keys, bare


def _keys_of(s: Any) -> list[Any]:
    return list(range(len(s))) if is_seq(s) else list(s)


@given(
    containers().filter(lambda s: isinstance(s, (Map, dict)) or is_seq(s)),
    st.sets(st.sampled_from(KEY_ALPHABET)),
)
@example(Map({"0": 1, 0: 2}), {"0"})  # '0' vs 0: only the str key goes
@example(Map({"0": 1, 0: 2}), {0})
@example({"0": 1, 0: 2, "a": 3}, {"0", 0})
@example((1, "x", 3), {0, "1"})
def test_omit_by_is_omit_of_flagged_keys(s: Any, drop: set[Token]) -> None:
    def by_key(v: object, k: object) -> bool:
        return any(type(k) is type(d) and k == d for d in drop)

    def by_value(v: object) -> bool:
        return isinstance(v, int) and not isinstance(v, bool)

    pairs = list(enumerate(s)) if is_seq(s) else list(s.items())
    for pred, flagged in (
        (by_key, [k for k, v in pairs if by_key(v, k)]),
        (by_value, [k for k, v in pairs if by_value(v)]),
    ):
        ours = omit_by(s, pred)
        assert tag(ours) == tag(omit(s, *flagged))
        if is_seq(s):
            assert isinstance(ours, Map)
        elif not flagged:
            assert ours is s
        assert len(ours) == len(_keys_of(s)) - len(flagged)


# ---- triefocals-5l3.17: a top-level namedtuple record is not a sequence


@pytest.mark.xfail(strict=True, reason=NT_BUG)
@given(st.builds(NTRec, a=values(8), b=values(8)), any_path(max_size=2))
@example(NTRec(1, 2), ["a"])  # Map({0: 1, 1: 2}); unset raises TypeError
@example(NTRec(1, 2), [])
def test_omit_on_top_level_namedtuple_follows_unset(s: Any, toks: list[Token]) -> None:
    assert omit(s) is s
    if toks:
        assert outcome(lambda: omit(s, [list(toks)])) == outcome(lambda: unset(s, list(toks)))
