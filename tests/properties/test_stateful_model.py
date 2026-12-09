"""Stateful differential machine (PT-S1): random op sequences vs a plain-dict model.

The machine holds the current record-free ``Map`` and a shadow *model*: a plain
``dict``/``list`` tree that is mutated in place by an independent second
implementation of the documented write semantics (``triefocals._api`` and
``docs/differences-from-pydash.md``). Each rule applies one ``set_`` / ``update`` /
``unset`` to both; the invariant is ``thaw(current) == model``. The model never
calls triefocals, so a difference is a real finding (epic failure protocol).

The model's rules, per token (``str`` = key, ``int`` = index, as a token list means):

- *Read*: a dict reads the token as a key; a ``str`` digit token that misses falls
  back to ``int(token)`` (one way: an ``int`` token never tries ``'0'``). A list
  reads an in-range index, a digit ``str`` through the same fallback. A ``str``
  leaf reads characters the same way. ``None``, ints and bools have no children.
- *Write* (``set_``/``update``): goes to the slot the read hit (``'0'`` writes an
  existing int key ``0``); a missing slot is written as parsed. A missing or
  ``None`` intermediate is created: ``{}`` before a key token, ``[]`` before an
  index token (``Map()`` / ``()`` in the library; ``thaw`` makes them the same).
  Writing past the end of a list pads with ``None``.
- *Unset*: a missing or ``None`` intermediate is a no-op. Otherwise the removal
  rule (triefocals-4az.86.20) decides by type before data: the library's state is
  ``Map``/``tuple`` (a model ``dict`` is a ``Map``, a model ``list`` a ``tuple``),
  and with no declared type only a ``Map`` loses an entry, so a ``list`` or a
  non-container holding the last token refuses (``TypeError``), present or not; a
  missing key of a ``dict`` is a no-op.
- *update* on a missing leaf raises ``KeyError`` unless ``default=`` is given, in
  which case the updater receives the default.

Excluded from the model (no documented result): writing into a non-container
(``str`` is documented as ``TypeError``, ints/bools are not containers either)
and storing a non-digit ``str`` key into a list (the library raises
``ValueError`` from ``int(key)``; undocumented). For those the model answers
``EXCLUDED`` and the rule only checks that the library raised and left the state
alone, or wrote nothing (identity short-circuit: ``set_(Map(s='ab'), ['s', 0],
'a')`` stores ``'a'`` over ``'a'`` and never reaches the ``str``).

Paths are drawn per step against the current state with the PT-F3 strategies
(existing, near, and arbitrary token lists, never empty, so the root stays a Map)
and rendered in a random accepted spelling.
"""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import event, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule
from immutables import Map

from strategies.data import frozen_containers, keys, leaves, thaw
from strategies.paths import (
    Token,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
    spellings,
    typed_pads,
)
from triefocals import Lens, set_, unset, update

STEPS = 50


class _Excluded(Exception):
    """The model has no documented result for this op."""


class _Refused(Exception):
    """The removal rule refuses this unset: the library must raise ``TypeError``."""


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"


MISSING = _Missing()

# ---- the model: plain dict/list, mutated in place, no triefocals inside


def _digit(tok: Token) -> int | None:
    if isinstance(tok, str) and tok.isdigit():
        return int(tok)
    return None


def _read(node: Any, tok: Token) -> tuple[Any, Token]:
    """``(child or MISSING, slot the read hit)``; the slot is ``tok`` when nothing hit."""
    if isinstance(node, dict):
        if tok in node:
            return node[tok], tok
        d = _digit(tok)
        if d is not None and d in node:
            return node[d], d
        return MISSING, tok
    if isinstance(node, (list, str)):
        i = tok if isinstance(tok, int) else _digit(tok)
        if i is not None and 0 <= i < len(node):
            return node[i], i
        return MISSING, tok
    return MISSING, tok  # None, int, bool: no children


def _store(node: Any, slot: Token, value: Any) -> None:
    if isinstance(node, dict):
        node[slot] = value
        return
    if isinstance(node, list):
        i = slot if isinstance(slot, int) else _digit(slot)
        if i is None:
            raise _Excluded(f"non-digit key {slot!r} into a list")
        node.extend([None] * (i + 1 - len(node)))
        node[i] = value
        return
    raise _Excluded(f"write into {type(node).__name__}")


def model_write(node: Any, toks: list[Token], leaf: Callable[[Any], Any]) -> None:
    """``set_``/``update`` on the model; ``leaf(old_or_MISSING) -> new``."""
    child, slot = _read(node, toks[0])
    if len(toks) == 1:
        new = leaf(child)
    else:
        if child is MISSING or child is None:
            child = [] if isinstance(toks[1], int) else {}
        model_write(child, toks[1:], leaf)
        new = child
    _store(node, slot, new)


def model_unset(node: Any, toks: list[Token]) -> None:
    for tok in toks[:-1]:
        node, _ = _read(node, tok)
        if node is MISSING or node is None:
            return
    if not isinstance(node, dict):  # a tuple (model list) or a non-container
        raise _Refused(f"delete from {type(node).__name__}")
    child, slot = _read(node, toks[-1])
    if child is MISSING:
        return
    del node[slot]


# ---- simple transforms: (library updater, model updater on thawed values)

TRANSFORMS: dict[str, tuple[Callable[[Any], Any], Callable[[Any], Any]]] = {
    "identity": (lambda x: x, lambda x: x),
    "to_none": (lambda x: None, lambda x: None),
    "wrap_tuple": (lambda x: (x,), lambda x: [x]),
    "wrap_map": (lambda x: Map(a=x), lambda x: {"a": x}),
    "str_of": (lambda x: str(x)[:4], lambda x: str(x)[:4]),
}
"""``str_of`` is only applied to leaves (``str`` of a Map and of a dict differ)."""


def _is_leaf(x: object) -> bool:
    return not isinstance(x, (Map, dict, list, tuple))


def _maps() -> st.SearchStrategy[Map[Any, Any]]:
    return st.one_of(
        st.just(Map()),
        frozen_containers().filter(lambda x: isinstance(x, Map)),
        frozen_containers().map(lambda x: Map(a=x)),
    )


def _values() -> st.SearchStrategy[Any]:
    return st.one_of(leaves(), leaves(), frozen_containers(max_leaves=6))


class OpSequenceVsModel(RuleBasedStateMachine):
    current: Map[Any, Any]
    model: dict[Any, Any]

    @initialize(m=_maps())
    def start(self, m: Map[Any, Any]) -> None:
        self.current = m
        self.model = thaw(m)

    # ---- path drawing

    def _path(self, data: st.DataObject) -> tuple[list[Token], Any]:
        kinds = ["any"] + (["near", "existing", "existing"] if has_existing_path(self.current) else [])
        kind = data.draw(st.sampled_from(kinds), label="path kind")
        if kind == "existing":
            toks = data.draw(existing_paths(self.current), label="tokens")
        elif kind == "near":
            toks = data.draw(near_paths(self.current), label="near")[0]
        else:
            toks = data.draw(any_path(), label="tokens")
        if not toks:
            toks = [data.draw(keys(), label="token")]
        sp = spellings(toks)
        name = data.draw(st.sampled_from(sorted(sp)), label="spelling")
        p = sp[name]
        if isinstance(p, Lens) and typed_pads(p, self.current):
            # the model pads; a typed index never does (triefocals-4az.76): spell it raw
            p = sp["list"]
        return toks, p

    # ---- one step, applied to both sides

    def _apply(self, op: Callable[[], Map[Any, Any]], on_model: Callable[[Any], None], exc: type[BaseException] | None = None) -> None:
        """Run ``op`` on the library and ``on_model`` on a copy of the model.

        ``exc``: the model's expected exception (``KeyError`` for update on a missing leaf).
        """
        trial = copy.deepcopy(self.model)
        try:
            on_model(trial)
        except _Refused:
            event("outcome: refused")
            with pytest.raises(TypeError):
                op()
            return
        except _Excluded:
            event("outcome: excluded")
            try:
                result = op()
            except (TypeError, ValueError):
                return
            assert result is self.current, "excluded op neither raised nor left the state alone"
            return
        except KeyError:
            event("outcome: KeyError")
            assert exc is KeyError
            with pytest.raises(KeyError):
                op()
            return
        new = op()
        event("outcome: unchanged" if new is self.current else "outcome: changed")
        self.current = new
        self.model = trial

    @rule(data=st.data(), v=_values())
    def set_rule(self, data: st.DataObject, v: Any) -> None:
        toks, p = self._path(data)
        self._apply(lambda: set_(self.current, p, v), lambda m: model_write(m, toks, lambda _old: thaw(v)))

    @rule(data=st.data(), name=st.sampled_from(sorted(TRANSFORMS)), default=st.one_of(st.none(), st.just(MISSING), leaves()))
    def update_rule(self, data: st.DataObject, name: str, default: Any) -> None:
        toks, p = self._path(data)
        fn, base_model_fn = TRANSFORMS[name]
        if name == "str_of":
            lib_fn: Callable[[Any], Any] = lambda x: fn(x) if _is_leaf(x) else x  # noqa: E731
            model_fn: Callable[[Any], Any] = lambda x: base_model_fn(x) if _is_leaf(x) else x  # noqa: E731
        else:
            lib_fn, model_fn = fn, base_model_fn

        def leaf(old: Any) -> Any:
            if old is MISSING:
                if default is MISSING:
                    raise KeyError(toks[-1])
                old = default
            return model_fn(copy.deepcopy(old))

        if default is MISSING:
            op = lambda: update(self.current, p, lib_fn)  # noqa: E731
        else:
            op = lambda: update(self.current, p, lib_fn, default=default)  # noqa: E731
        self._apply(op, lambda m: model_write(m, toks, leaf), KeyError)

    @rule(data=st.data())
    def unset_rule(self, data: st.DataObject) -> None:
        toks, p = self._path(data)
        self._apply(lambda: unset(self.current, p), lambda m: model_unset(m, toks))

    @invariant()
    def matches_model(self) -> None:
        if hasattr(self, "current"):
            assert isinstance(self.current, Map)
            assert thaw(self.current) == self.model


OpSequenceVsModel.TestCase.settings = settings(settings(), stateful_step_count=STEPS)
test_op_sequences_match_model = OpSequenceVsModel.TestCase
