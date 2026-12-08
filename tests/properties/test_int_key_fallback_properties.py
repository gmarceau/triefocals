"""PT-K1: the int-key fallback switch (``tf.int_key_fallback``) over generated data.

``tests/test_int_key_fallback.py`` (triefocals-4az.47) pins one example per rule;
these properties check the rules on every container, path and spelling the PT-F2 /
PT-F3 strategies produce (``test_lens_path_equivalence.cases``):

* **off == on unless switch-sensitive.** For every op (``get`` with and without a
  default, ``has``, ``set_``, ``update`` with and without ``default=``, ``unset``,
  ``pop``) the outcome with the fallback off equals the outcome with it on, except
  in the *switch-sensitive* cases:

  - ``reads_via_int_fallback(data, toks)`` (PT-F4): with the switch on, some ``str``
    token reads an int key / index only through ``int(tok)``;
  - a write (``set_``, ``update``) whose ``str`` token meets an existing plain
    ``list``/``tuple`` where nothing is there to read: on, the write goes to
    ``int(tok)`` (pydash ``base_set``: pads with ``None``, or ``ValueError`` for a
    non-numeric token); off, ``TypeError`` ("not an int index", documented in
    ``PathLike``). The bead's oracle named only the first case; the second was
    found while writing this file (recorded in the bead notes).

* **off is exact in the switch-sensitive cases**, checked against a fallback-free
  model of the read (``exact_step``): the walk misses at the first token the exact
  lookup can't find, so reads miss (``KeyError`` / the default / ``False``),
  ``unset`` returns the root itself, ``pop`` raises ``KeyError`` (or returns
  ``(default, root)``), ``update`` without a default raises ``KeyError``, and
  ``set_`` / ``update(default=)`` write the ``str`` key as given into a mapping
  (leaving the int key untouched) or raise ``TypeError`` into anything else (a
  sequence, a namedtuple, a ``str``). With the switch on these cases are pydash
  parity, which ``test_pydash_parity`` covers, so nothing is asserted about them
  here.

* **every spelling obeys the switch identically**: in both modes the raw token
  list, the ``dotted``/``bracket``/bare-``int`` strings, the ``.key``/``.index``/
  ``.attr`` lens (method and free function), ``path(...)``, ``at() // list``, the
  bound ``Focus`` and the patched ``Map.*_path`` methods give the same outcome. The
  ``/`` spellings (``at / k`` and ``Focus / k``) are generated only for ``str``
  tokens on ``Map``/``dict`` foci (triefocals-4az.51 leaves ``/`` on tuples and
  records undecided). ``at / '7'`` reads int key ``7`` while the switch is on:
  typed ``/`` means *not parsed*, not *no fallback*.

* **nested blocks restore**: a random stack of ``tf.int_key_fallback(on/off)``
  blocks, some exited by an exception, sees its own setting inside each block and
  ends at the starting value.

The switch is only ever changed through the ``ContextVar``-scoped context manager,
so a failing example can't leak a mode into later tests. ``merge`` exactness is
PT-M1's (triefocals-5l3.5), not here.
"""

from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Any

from hypothesis import event, given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
import triefocals.patch  # noqa: F401  (Map.*_path)
from strategies.divergence import MISSING, reads_via_int_fallback
from strategies.paths import Token, existing_paths, has_existing_path, lens_for, spellings, typed_pads
from test_focus_agreement import bound_focus
from test_lens_path_equivalence import DEFAULT, RAW_SPELLINGS, VALUE, Outcome, cases, mark, outcome, tag
from triefocals import Focus, Lens, at, path
from triefocals._containers import int_key_fallback_enabled

OPS: tuple[str, ...] = ("get", "get_default", "has", "set", "update", "update_default", "unset", "pop", "pop_default")
WRITES = frozenset({"set", "update", "update_default"})


# ---- a fallback-free model of the read


def _is_namedtuple(x: object) -> bool:
    return isinstance(x, tuple) and hasattr(x, "_fields")


def _plain_seq(x: object) -> bool:
    return isinstance(x, (list, tuple)) and not _is_namedtuple(x)


def exact_step(node: object, tok: Token) -> Any:
    """What one step reads with the fallback off: the key itself, never ``int(tok)``.

    ``base_get``'s dispatch (dict by membership, other containers by subscript,
    namedtuples and plain objects then by ``getattr``) without the int retry.
    """
    if node is None:
        return MISSING
    if isinstance(node, Mapping):
        return node[tok] if tok in node else MISSING
    try:
        return node[tok]  # type: ignore[index]
    except Exception:
        pass
    if isinstance(node, Sequence) and not _is_namedtuple(node):
        return MISSING
    if not isinstance(tok, str):
        return MISSING
    try:
        return getattr(node, tok)
    except Exception:
        return MISSING


def exact_miss(s: object, toks: list[Token]) -> tuple[int, object] | None:
    """``(i, node)``: the first token the exact walk can't find, and the node it looked in."""
    node = s
    for i, tok in enumerate(toks):
        child = exact_step(node, tok)
        if child is MISSING:
            return i, node
        node = child
    return None


def sensitive(s: object, toks: list[Token], op: str) -> bool:
    """Whether the switch may change ``op``'s outcome (see the module docstring)."""
    if reads_via_int_fallback(s, toks):
        return True
    if op not in WRITES:
        return False
    miss = exact_miss(s, toks)
    return miss is not None and _plain_seq(miss[1]) and isinstance(toks[miss[0]], str)


# ---- ops through the canonical spelling (the raw token list)


def run(op: str, s: Any, p: Any) -> Any:
    """``op`` on ``s`` at ``p`` (a raw path or a lens), through the free functions."""
    match op:
        case "get":
            return tf.get(s, p)
        case "get_default":
            return tf.get(s, p, default=DEFAULT)
        case "has":
            return tf.has(s, p)
        case "set":
            return tf.set_(s, p, VALUE)
        case "update":
            return tf.update(s, p, mark)
        case "update_default":
            return tf.update(s, p, mark, default=DEFAULT)
        case "unset":
            return tf.unset(s, p)
        case "pop":
            return tf.pop(s, p)
        case "pop_default":
            return tf.pop(s, p, default=DEFAULT)
    raise AssertionError(op)


@st.composite
def switch_cases(draw: st.DrawFn) -> tuple[Any, list[Token]]:
    """``cases()``, or an existing path with some ``int`` tokens turned into their
    ``str`` form, which reads through the fallback (unless the ``str`` key is also
    there): plain ``cases()`` rarely hit it."""
    s, toks = draw(cases())
    if not (draw(st.booleans()) and has_existing_path(s)):
        return s, toks
    toks = draw(existing_paths(s))
    flip = draw(st.lists(st.booleans(), min_size=len(toks), max_size=len(toks)))
    toks = [str(t) if isinstance(t, int) and f else t for t, f in zip(toks, flip, strict=True)]
    event("path: existing, int tokens stringified")
    return s, toks


def in_mode(on: bool, f: Callable[[], Any]) -> Outcome:
    with tf.int_key_fallback(on):
        return outcome(f)


# ---- property: off == on unless switch-sensitive; off exact otherwise


@given(st.data(), st.sampled_from(OPS))
def test_off_equals_on_unless_switch_sensitive(data: st.DataObject, op: str) -> None:
    s, toks = data.draw(switch_cases())
    off = in_mode(False, lambda: run(op, s, list(toks)))
    if not sensitive(s, toks, op):
        event("switch-insensitive: off == on")
        assert off == in_mode(True, lambda: run(op, s, list(toks)))
        return
    miss = exact_miss(s, toks)
    assert miss is not None, "a switch-sensitive path always misses the exact walk"
    i, node = miss
    event(f"switch-sensitive {op}: exact miss in {type(node).__name__}")
    event(f"reads via int fallback: {reads_via_int_fallback(s, toks)}")
    if op in ("get", "pop", "update"):
        assert off == ("raise", "KeyError")
    elif op == "get_default":
        assert off == outcome(lambda: DEFAULT)
    elif op == "has":
        assert off == outcome(lambda: False)
    elif op == "unset":
        with tf.int_key_fallback(False):
            assert tf.unset(s, list(toks)) is s
    elif op == "pop_default":
        with tf.int_key_fallback(False):
            value, rest = tf.pop(s, list(toks), default=DEFAULT)
        assert value is DEFAULT and rest is s
    else:
        written = VALUE if op == "set" else mark(DEFAULT)
        if not isinstance(node, Mapping):
            assert off == ("raise", "TypeError")
            return
        with tf.int_key_fallback(False):
            r = run(op, s, list(toks))
            assert tf.get(r, list(toks)) == written
            # the str key is a new key next to the int one: removing it gives back the old node
            prefix = list(toks[:i])
            assert tag(tf.unset(tf.get(r, prefix), [toks[i]])) == tag(node)
            assert tag(tf.set_(r, prefix, node)) == tag(s)


# ---- property: every spelling obeys the switch identically


def _all_mappings_on_the_walk(s: object, toks: list[Token]) -> bool:
    """Every node the walk visits (until it leaves the data) is a ``Map``/``dict``, every token a ``str``."""
    node = s
    for tok in toks:
        if not isinstance(tok, str):
            return False
        if node is MISSING or node is None:
            continue  # created on writes: a Map, since the token is a str
        if not isinstance(node, Mapping):
            return False
        node = exact_step(node, tok)
    return True


def slash_lens(toks: list[Token]) -> Lens[Any, Any]:
    lens: Lens[Any, Any] = at()
    for tok in toks:
        lens = lens / tok
    return lens


def focus_run(op: str, f: Focus[Any, Any]) -> Any:
    match op:
        case "get":
            return f.get()
        case "get_default":
            return f.get(default=DEFAULT)
        case "has":
            return f.has()
        case "set":
            return f.set(VALUE)
        case "update":
            return f.update(mark)
        case "update_default":
            return f.update(mark, default=DEFAULT)
        case "unset":
            return f.unset()
        case "pop":
            return f.pop()
        case "pop_default":
            return f.pop(default=DEFAULT)
    raise AssertionError(op)


def lens_run(op: str, s: Any, lens: Lens[Any, Any]) -> Any:
    match op:
        case "get":
            return lens.get(s)
        case "get_default":
            return lens.get(s, default=DEFAULT)
        case "has":
            return lens.has(s)
        case "set":
            return lens.set(s, VALUE)
        case "update":
            return lens.update(s, mark)
        case "update_default":
            return lens.update(s, mark, default=DEFAULT)
        case "unset":
            return lens.unset(s)
        case "pop":
            return lens.pop(s)
        case "pop_default":
            return lens.pop(s, default=DEFAULT)
    raise AssertionError(op)


def patch_run(op: str, m: Any, p: Any) -> Any:
    match op:
        case "get":
            return m.get_path(p)
        case "get_default":
            return m.get_path(p, default=DEFAULT)
        case "has":
            return m.has_path(p)
        case "set":
            return m.set_path(p, VALUE)
        case "update":
            return m.update_path(p, mark)
        case "update_default":
            return m.update_path(p, mark, default=DEFAULT)
        case "unset":
            return m.unset_path(p)
    raise AssertionError(op)  # no pop_path


def spelled_calls(op: str, s: Any, toks: list[Token]) -> dict[str, Callable[[], Any]]:
    sp = spellings(toks, s)
    lens = lens_for(toks, s)
    calls: dict[str, Callable[[], Any]] = {
        "lens method": lambda: lens_run(op, s, lens),
        "lens free": lambda: run(op, s, lens),
        "path()": lambda: run(op, s, path(list(toks))),
        "at // list": lambda: run(op, s, at() // list(toks)),
        "focus .key": lambda: focus_run(op, bound_focus(s, toks, slash=False)),
    }
    for name in RAW_SPELLINGS:
        if name in sp:
            calls[f"raw {name}"] = partial(run, op, s, sp[name])
    if toks and _all_mappings_on_the_walk(s, toks):
        calls["at / k"] = lambda: run(op, s, slash_lens(toks))
        calls["focus / k"] = lambda: focus_run(op, bound_focus(s, toks, slash=True))
    if isinstance(s, Map) and not op.startswith("pop"):
        calls["Map.*_path list"] = lambda: patch_run(op, s, list(toks))
        if "dotted" in sp:
            calls["Map.*_path dotted"] = lambda: patch_run(op, s, sp["dotted"])
    return calls


@given(st.data(), st.sampled_from(OPS), st.booleans())
def test_every_spelling_obeys_the_switch(data: st.DataObject, op: str, on: bool) -> None:
    s, toks = data.draw(switch_cases())
    if sensitive(s, toks, op):
        event(f"switch-sensitive, fallback {'on' if on else 'off'}")
    want = in_mode(on, lambda: run(op, s, list(toks)))
    pads = in_mode(on, lambda: typed_pads(lens_for(toks, s), s))
    for name, call in spelled_calls(op, s, toks).items():
        event(f"spelling: {name}")
        got = in_mode(on, call)
        if pads and name in TYPED_SPELLINGS and got != want:
            # a typed index never pads (triefocals-4az.76): the typed spellings refuse
            assert got in REFUSED, name
            continue
        assert got == want, name


TYPED_SPELLINGS = frozenset({"lens method", "lens free", "focus .key", "at / k", "focus / k"})
REFUSED = (("raise", "IndexError"), ("raise", "KeyError"))


def test_slash_with_a_numeric_str_follows_the_switch() -> None:
    """``at / '7'`` is ``.key('7')``: unparsed, but the fallback still applies while on."""
    m = Map({7: "x"})
    with tf.int_key_fallback(True):
        assert tf.get(m, at / "7") == "x"
    with tf.int_key_fallback(False):
        assert tf.get(m, at / "7", default=None) is None


# ---- property: nested blocks restore


type Frame = tuple[bool, bool]
"""``(enabled, exit by raising)``"""


class _Unwind(Exception):
    pass


def _enter(frames: list[Frame]) -> None:
    if not frames:
        return
    (enabled, raises), rest = frames[0], frames[1:]
    outer = int_key_fallback_enabled()
    try:
        with tf.int_key_fallback(enabled):
            assert int_key_fallback_enabled() is enabled
            _enter(rest)
            assert int_key_fallback_enabled() is enabled
            if raises:
                raise _Unwind
    except _Unwind:
        pass
    assert int_key_fallback_enabled() is outer


@given(st.booleans(), st.lists(st.tuples(st.booleans(), st.booleans()), max_size=8))
def test_nested_blocks_end_where_they_started(start: bool, frames: list[Frame]) -> None:
    with tf.int_key_fallback(start):
        _enter(frames)
        assert int_key_fallback_enabled() is start
