"""``pop``/``unset`` on chains with ``Lens.of`` steps (PT-P1, folds PT-P2; triefocals-5l3.8).

``test_pop_agreement`` covers raw, record and builder paths. Here some steps of the
chain are ``Lens.of`` lenses that mimic a key step: the getter is ``node[k]`` and
raises ``KeyError`` when the key is missing *or* the node is not a mapping (so a
``None``/missing intermediate reads as missing instead of propagating as an "other
getter error", ``tests/test_lens_custom.py::test_of_other_getter_errors_propagate``);
the setter is ``m.set(k, v)`` (``Map``) or ``{**m, k: v}`` (``dict``).

A ``Lens.of`` step replaces a builder step only where the token's parent is a
``Map``/``dict`` or absent (missing, ``None``, or not walked), so reads through the
chain are exactly reads through the token path (where ``node[k]`` and the engine's
key read differ, a raw ``'0'`` falling back to an int key ``0``, the builder step stays). The oracle is therefore
``test_pop_agreement.expected`` on the tokens, with one change, the documented
``Lens.of`` contract (``Lens.unset``/``Lens.pop`` docstrings, rule A of
triefocals-4az.64/4az.66):

* present focus, ``Lens.of`` mid-chain (a builder step after the last one): the
  setter writes the removal back, so ``pop == (get, unset)`` == the token-path pop;
* present focus, ``Lens.of`` as the LAST step: unremovable, ``unset`` and ``pop``
  both raise ``TypeError``;
* absent focus (missing key, missing or ``None`` intermediate): ``get`` and ``pop``
  raise ``KeyError``, ``pop`` with a default returns ``(default, s)`` with ``s``
  itself, and ``unset`` returns ``s`` itself (rule A), when the last step is a
  ``Lens.of``; with a builder last step the removal rule (triefocals-4az.86.20)
  applies as on the tokens (a ``dict`` parent refuses, present key or not).

Spellings: ``Lens.pop``, ``triefocals.pop(s, lens)`` and the bound ``Focus``
(``root(s).then(lens)``). No Traversals: ``Traversal.pop`` is undecided (4az.63).
"""

from typing import Any

from hypothesis import assume, event, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import is_record
from strategies.paths import Token, existing_paths, has_existing_path
from test_focus_agreement import root
from test_lens_path_equivalence import DEFAULT, Outcome, cases, outcome, tag
from test_pop_agreement import expected
from triefocals import Lens, at, get, pop, unset

_ABSENT = object()


def key_of(k: Token) -> Lens[Any, Any]:
    """A ``Lens.of`` that behaves like a key step on ``Map``/``dict`` nodes."""

    def getter(m: Any) -> Any:
        if not isinstance(m, (Map, dict)):
            raise KeyError(k)
        return m[k]

    def setter(m: Any, v: Any) -> Any:
        if isinstance(m, Map):
            return m.set(k, v)
        if isinstance(m, dict):
            return {**m, k: v}
        raise KeyError(k)  # unreachable in these properties: no Lens.of write creates

    return Lens.of(getter, setter, name=f"key_of({k!r})")


def builder_step(lens: Lens[Any, Any], t: Token, node: object) -> Lens[Any, Any]:
    """The ``lens_for`` step for ``t`` under ``node``."""
    if isinstance(t, int):
        return lens.index(t)
    if node is not _ABSENT and is_record(node):
        return lens.attr(t)
    return lens.key(t)


def _eligible(node: object, k: Token) -> bool:
    """A :func:`key_of` step can stand for the token ``k`` under ``node``: the parent is
    absent, ``None``, or a mapping where ``node[k]`` reads what the engine reads (a raw
    ``'0'`` falls back to an int key ``0``, pydash parity, which ``node[k]`` doesn't)."""
    if node is _ABSENT or node is None:
        return True
    if not isinstance(node, (Map, dict)):
        return False
    m = node
    return outcome(lambda: m[k]) == outcome(lambda: get(m, [k]))


@st.composite
def custom_chains(draw: st.DrawFn) -> tuple[Any, list[Token], Lens[Any, Any], list[bool]]:
    """``(s, toks, lens, customs)``: ``lens`` spells ``toks``, with ``customs[i]`` marking
    the steps made with :func:`key_of` (at least one, when any step allows it)."""
    s, toks = draw(cases())
    if has_existing_path(s) and draw(st.booleans()):
        toks = draw(existing_paths(s))  # cases() draws "any" paths most of the time; favour present foci
    # each step's parent as the token path itself reads it (a raw '0' indexes a tuple,
    # which step_choices doesn't model), _ABSENT when missing
    nodes: list[object] = [get(s, list(toks[:i]), default=_ABSENT) for i in range(len(toks))]
    eligible = [_eligible(n, k) for n, k in zip(nodes, toks, strict=True)]
    assume(any(eligible))  # no Lens.of step possible (empty path, tuple/record-only chain): covered elsewhere
    customs = [e and draw(st.booleans()) for e in eligible]
    if not any(customs):
        customs[draw(st.sampled_from([i for i, e in enumerate(eligible) if e]))] = True
    lens: Lens[Any, Any] = at()
    for t, n, c in zip(toks, nodes, customs, strict=True):
        lens = lens.then(key_of(t)) if c else builder_step(lens, t, n)
    event(f"Lens.of steps: {sum(customs)}")
    present = outcome(lambda: lens.get(s))[0] == "ok"
    event(f"{'present' if present else 'absent'}, Lens.of {'last' if customs[-1] else 'mid-chain only'}")
    return s, toks, lens, customs


def want_pop(s: Any, toks: list[Token], customs: list[bool], with_default: bool) -> Outcome:
    """``test_pop_agreement.expected`` with the ``Lens.of`` rule: a present focus under a
    final ``Lens.of`` step can't be removed -> ``TypeError``."""
    got = outcome(lambda: get(s, list(toks)))
    if customs and customs[-1]:
        # a final Lens.of step keeps its own rule, not the removal rule
        # (triefocals-4az.86.20 judges key/index steps only): absent -> missing
        if got[0] == "ok":
            event("pop: present, Lens.of last -> TypeError")
            return ("raise", "TypeError")
        if got == ("raise", "KeyError"):
            return ("ok", tag((DEFAULT, s))) if with_default else got
        return got
    return expected(s, toks, with_default)


def want_unset(s: Any, toks: list[Token], customs: list[bool]) -> Outcome:
    got = outcome(lambda: get(s, list(toks)))
    if customs and customs[-1]:
        if got[0] == "ok":
            return ("raise", "TypeError")
        if got == ("raise", "KeyError"):
            return ("ok", tag(s))
        return got
    return outcome(lambda: unset(s, list(toks)))


@given(custom_chains())
def test_lens_of_chain_reads_like_the_tokens(case: tuple[Any, list[Token], Lens[Any, Any], list[bool]]) -> None:
    """The generator's premise: a ``key_of`` step reads exactly like the builder step."""
    s, toks, lens, _ = case
    assert outcome(lambda: lens.get(s)) == outcome(lambda: get(s, list(toks)))
    assert lens.has(s) == (outcome(lambda: get(s, list(toks)))[0] == "ok")


@given(custom_chains(), st.booleans())
def test_pop_on_lens_of_chains(case: tuple[Any, list[Token], Lens[Any, Any], list[bool]], with_default: bool) -> None:
    s, toks, lens, customs = case
    want = want_pop(s, toks, customs, with_default)
    extra = {"default": DEFAULT} if with_default else {}
    calls: dict[str, Any] = {
        "lens method": lambda: lens.pop(s, **extra),
        "lens free": lambda: pop(s, lens, **extra),
        "focus": lambda: root(s).then(lens).pop(**extra),
    }
    for name, call in calls.items():
        assert outcome(call) == want, name


@given(custom_chains())
def test_unset_on_lens_of_chains(case: tuple[Any, list[Token], Lens[Any, Any], list[bool]]) -> None:
    s, toks, lens, customs = case
    want = want_unset(s, toks, customs)
    assert outcome(lambda: lens.unset(s)) == want, "lens method"
    assert outcome(lambda: unset(s, lens)) == want, "lens free"
    assert outcome(lambda: root(s).then(lens).unset()) == want, "focus"


@given(custom_chains(), st.booleans())
def test_pop_and_unset_agree_on_lens_of_chains(
    case: tuple[Any, list[Token], Lens[Any, Any], list[bool]], with_default: bool
) -> None:
    """``pop`` == ``(get, unset)`` computed through the same ``Lens.of`` chain."""
    s, _, lens, _ = case
    extra = {"default": DEFAULT} if with_default else {}
    got = outcome(lambda: lens.get(s))
    removed = outcome(lambda: lens.unset(s))
    popped = outcome(lambda: lens.pop(s, **extra))
    if got[0] == "raise" and got != ("raise", "KeyError"):
        assert popped == got
    elif removed[0] == "raise":  # the removal rule comes first, present focus or not
        assert popped == removed
    elif got == ("raise", "KeyError"):
        assert popped == (("ok", tag((DEFAULT, s))) if with_default else got)
        assert removed == ("ok", tag(s))
    else:
        assert popped == ("ok", ("tuple", (got[1], removed[1])))


@given(custom_chains())
def test_absent_lens_of_focus_returns_the_root_itself(case: tuple[Any, list[Token], Lens[Any, Any], list[bool]]) -> None:
    """Rule A by identity, not just equality: ``unset`` and ``pop(default)`` give ``s``."""
    s, _, lens, customs = case
    if not customs or outcome(lambda: lens.get(s)) != ("raise", "KeyError"):
        return
    if outcome(lambda: lens.unset(s))[0] == "raise":
        return  # refused by the removal rule (a builder last step under a dict/tuple)
    event("absent focus")
    assert lens.unset(s) is s
    assert unset(s, lens) is s
    assert root(s).then(lens).unset() is s
    value, new = lens.pop(s, default=DEFAULT)
    assert value is DEFAULT and new is s
    value, new = root(s).then(lens).pop(default=DEFAULT)
    assert value is DEFAULT and new is s
