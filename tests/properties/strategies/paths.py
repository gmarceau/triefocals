"""Shared path strategies for the property suite (PT-F3).

A *token list* is the canonical form of a path: a ``list`` whose ``str`` elements
are keys (or record field names) and whose ``int`` elements are sequence indexes,
exactly what ``triefocals.PathLike``'s list form means. Everything here produces
token lists, and :func:`spellings` renders a token list in every form the library
accepts.

- ``tokens()``: the PT-F2 key alphabet plus ``st.integers(0, 3)``. The str/int
  collisions (``'0'`` vs ``0``) are deliberate: ``'0'`` reads the key ``'0'`` and
  falls back to ``0``; ``0`` never falls back to ``'0'``.
- ``any_path()``: an arbitrary token list of at most 4 tokens; may cross ``None``,
  leaves, records, or nothing at all.
- ``existing_paths(s)``: walks ``s`` choosing an existing key / index / field at
  each step; ``get(s, p)`` succeeds. Non-empty, stops at a leaf or at any node on
  the way (``s`` must be a container).
- ``existing_prefixes(s)``: an existing path with its last token dropped, so its
  focus is a container (possibly ``[]``, the root itself).
- ``near_paths(s)``: an existing prefix ending on a non-record container plus 0-2
  absent segments; ``get(s, p)`` is missing exactly when a segment was added.
- ``spellings(tokens)``: spelling name -> rendered path (see the table below).
- ``lens_for(tokens, s=None)``: the ``.key`` / ``.index`` / ``.attr`` chain.

Spellings and where they are partial (a spelling that can't render is absent
from the dict, never approximated):

==============  =====================================  ==========================
name            rendered                               renders for
==============  =====================================  ==========================
``list``        ``['a', 0]``                           every token list
``dotted``      ``"a.b.0"``                            non-empty, all-``str``
``bracket``     ``"a[0].b"`` (keys dotted, ints [i])   non-empty
``int``         ``0``                                  exactly one ``int`` token
``path``        ``path(list)``                         every token list
``at_path``     ``at().path(list)``                    every token list
``at_floordiv`` ``at() // list``                       every token list
``lens``        ``lens_for(tokens)``                   every token list
==============  =====================================  ==========================

Why the partial ones are partial:

- ``dotted``: ``"a.0"`` parses ``0`` as the *string* key ``'0'``, so a dotted
  string cannot spell an ``int`` token. (On reads it often agrees through the
  one-way fallback, but not when ``'0'`` and ``0`` are both present.)
- ``dotted`` / ``bracket`` on ``[]``: ``""`` parses as the single key ``''``,
  not the empty path; no string spells the empty path.
- ``int``: a bare int is a one-segment path, and only an ``int`` token: ``0``
  never falls back to ``'0'``, so it can't spell the str token ``'0'``.
  pydash parses a bare int as a *key* token (``seq=False``), unlike ``[0]``;
  that only decides what container a missing parent becomes, and a one-segment
  path has no parent, so it reads and writes the same slot.
- A ``tuple`` is not a path (pydash reads it as one key) and is never rendered.
- Str tokens contain no ``.``/``[``/``\\`` (the alphabet is ``a b 0 1``), so no
  escaping is needed; an int-valued Map key can only be spelled by ``list`` (as an
  index token, which reads it) or by ``.key(k)`` in a hand-written lens.

``bracket``, ``dotted`` and the token list parse to the same ``Prop`` steps
(``triefocals._paths.parse``); ``lens_for`` builds those same steps too, with
``.key``/``.attr`` for ``str`` tokens and ``.index`` for ``int`` tokens.
"""

from typing import Any

from hypothesis import strategies as st
from immutables import Map

from strategies.data import FIELD_NAMES, KEY_ALPHABET, is_record
from triefocals import Lens, PathLike, at, path

type Token = str | int
type Spelling = PathLike | Lens[Any, Any]

MAX_PATH_LEN = 4
SPELLING_NAMES: tuple[str, ...] = (
    "list",
    "dotted",
    "bracket",
    "int",
    "path",
    "at_path",
    "at_floordiv",
    "lens",
)
TOTAL_SPELLINGS: frozenset[str] = frozenset({"list", "path", "at_path", "at_floordiv", "lens"})


def tokens() -> st.SearchStrategy[Token]:
    return st.one_of(st.sampled_from(KEY_ALPHABET), st.integers(0, 3))


def any_path(max_size: int = MAX_PATH_LEN) -> st.SearchStrategy[list[Token]]:
    """Arbitrary token lists: may cross None, leaves, records or nothing."""
    return st.lists(tokens(), max_size=max_size)


# ---- walking real data


def step_choices(x: object) -> list[tuple[Token, Any]]:
    """The (token, child) pairs that address an existing child of ``x``.

    Map/dict: every key (a str key is a str token, an int key an int token, both
    read exactly that key). Records: the field names (a namedtuple also offers its
    indexes). list/tuple: every non-negative index. Leaves: none.
    """
    if isinstance(x, (Map, dict)):
        return list(x.items())
    if is_record(x):
        out: list[tuple[Token, Any]] = [(f, getattr(x, f)) for f in FIELD_NAMES]
        if isinstance(x, tuple):
            out += list(enumerate(x))
        return out
    if isinstance(x, (list, tuple)):
        return list(enumerate(x))
    return []


def walk(s: object, toks: list[Token]) -> Any:
    """Follow ``toks`` through ``s`` the way :func:`step_choices` addresses children."""
    for t in toks:
        s = dict(step_choices(s))[t]
    return s


@st.composite
def existing_paths(draw: st.DrawFn, s: object) -> list[Token]:
    """A non-empty path to an existing value of the container ``s``."""
    toks: list[Token] = []
    node = s
    while True:
        choices = step_choices(node)
        if not choices or (toks and draw(st.booleans())):
            break
        t, node = draw(st.sampled_from(choices))
        toks.append(t)
    if not toks:
        raise ValueError(f"existing_paths needs a non-empty container, got {s!r}")
    return toks


def has_existing_path(s: object) -> bool:
    return bool(step_choices(s))


@st.composite
def existing_prefixes(draw: st.DrawFn, s: object) -> list[Token]:
    """An existing path stopped one level early: its focus is a container."""
    return draw(existing_paths(s))[:-1]


def _absent_first(node: object) -> list[Token]:
    """Tokens that miss in ``node`` (a non-record container), on read."""
    if isinstance(node, (Map, dict)):
        # A str key falls back to int(key) on reads, so '0' is present if 0 is.
        return [
            k
            for k in KEY_ALPHABET
            if k not in node and not (isinstance(k, str) and k.isdigit() and int(k) in node)
        ]
    assert isinstance(node, (list, tuple))
    return [len(node), len(node) + 1, len(node) + 2]


@st.composite
def near_paths(draw: st.DrawFn, s: object) -> tuple[list[Token], int]:
    """``(path, n_absent)``: an existing container prefix plus ``n_absent`` (0-2) absent tokens.

    The prefix focus is a Map/dict/list/tuple (never a record, which has no
    absent fields to add). The first absent token is a missing key or an
    out-of-range index of that focus; the second is any token below it.
    """
    prefix = draw(existing_prefixes(s))
    node = walk(s, prefix)
    while is_record(node) and prefix:
        prefix = prefix[:-1]
        node = walk(s, prefix)
    if is_record(node):
        return prefix, 0
    first = _absent_first(node)
    n = draw(st.integers(0, 2)) if first else 0
    out = list(prefix)
    if n >= 1:
        out.append(draw(st.sampled_from(first)))
    if n == 2:
        out.append(draw(tokens()))
    return out, n


# ---- spellings


def lens_for(toks: list[Token], s: object = None) -> Lens[Any, Any]:
    """The ``.key``/``.index``/``.attr`` chain for ``toks``.

    ``int`` -> ``.index(i)``, ``str`` -> ``.key(k)``; given the data ``s``, a ``str``
    token whose parent is a record becomes ``.attr(name)`` instead. All three
    build the same ``Prop`` step the token list parses to.
    """
    lens: Lens[Any, Any] = at()
    node: object = s
    for t in toks:
        if isinstance(t, int):
            lens = lens.index(t)
        elif s is not None and is_record(node):
            lens = lens.attr(t)
        else:
            lens = lens.key(t)
        if s is not None:
            node = dict(step_choices(node)).get(t)
    return lens


def dotted(toks: list[Token]) -> str | None:
    if not toks or not all(isinstance(t, str) for t in toks):
        return None
    return ".".join(str(t) for t in toks)


def bracket(toks: list[Token]) -> str | None:
    if not toks:
        return None
    out = ""
    for t in toks:
        if isinstance(t, int):
            out += f"[{t}]"
        else:
            out += f".{t}" if out else t
    return out


def spellings(toks: list[Token], s: object = None) -> dict[str, Spelling]:
    """Every spelling of ``toks`` the library accepts; partial ones are omitted.

    ``s`` (optional) only lets the ``lens`` spelling use ``.attr`` under records.
    """
    out: dict[str, Spelling] = {"list": list(toks)}
    if (d := dotted(toks)) is not None:
        out["dotted"] = d
    if (b := bracket(toks)) is not None:
        out["bracket"] = b
    if len(toks) == 1 and isinstance(toks[0], int):
        out["int"] = toks[0]
    out["path"] = path(list(toks))
    out["at_path"] = at().path(list(toks))
    out["at_floordiv"] = at() // list(toks)
    out["lens"] = lens_for(toks, s)
    return out


def typed_pads(lens: Lens[Any, Any], s: object) -> bool:
    """Whether writing through ``lens`` on ``s`` would pad a sequence at a *typed*
    step (``.index``, ``/``, a ``.field`` subscript), which raises ``IndexError``
    since triefocals-4az.76: a typed index appends at ``len`` only. Raw-path
    tokens still pad. Missing levels are created per the no-form rule (an index
    step creates ``()``, a key step ``Map()``); ``lens`` must have no root form.
    """
    from triefocals._containers import lookup  # noqa: PLC0415 - test helper only
    from triefocals._sentinel import MISSING  # noqa: PLC0415
    from triefocals._steps import Prop  # noqa: PLC0415

    node: object = s
    for st_ in lens.steps:
        assert isinstance(st_, Prop)
        if node is None:
            node = () if st_.seq else Map()
        key = st_.key
        index = int(key) if isinstance(key, str) and key.lstrip("-").isdigit() else key  # int(key) fallback
        if (
            isinstance(node, (list, tuple))
            and not is_record(node)
            and isinstance(index, int)
            and not isinstance(index, bool)
            and index > len(node)
            and not st_.raw
        ):
            return True
        found = lookup(node, key)
        node = None if found is MISSING else found  # a missing level is created next
    return False
