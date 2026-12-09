"""Which documented pydash divergence applies to a case (PT-F4).

``classify(data, tokens, op)`` names the divergences from pydash 8.1.0 that an
``op`` on ``data`` at the token list ``tokens`` runs into. Parity beads skip
exactly the cases it flags, and divergence beads assert them. It's computed by
walking ``data`` with a re-implementation of pydash's ``base_get`` lookup rules;
it never calls a triefocals or pydash op.

``op`` is one of ``get``, ``has``, ``set``, ``update`` (no ``default=``),
``update_default`` (``update(..., default=d)`` with ``d`` not ``None``) and
``unset``. ``tokens`` is a token list (see ``strategies.paths``): ``str``
elements are keys (or field names), ``int`` elements are index tokens.

Names, keyed to the sections of ``docs/differences-from-pydash.md``:

=====================  ====  ==============================================
name                   doc   applies when
=====================  ====  ==============================================
``container-creation`` 2, 9  ``set``/``update`` must create a missing
                             intermediate: triefocals makes a ``Map`` (key
                             token) or a ``tuple`` (index token); pydash a
                             ``dict`` or a ``list``.
``immutable-write``    3     a write goes into a plain ``tuple``, a
                             namedtuple or a frozen dataclass on the path
                             (pydash raises); never for ``unset`` (a raw
                             ``tuple`` is ``removal-refused``).
``leaf-write``         3     triefocals raises ``TypeError`` where pydash
                             doesn't: ``set``/``update`` of a non-field name
                             on a mutable record (pydash ``setattr``s a new
                             attribute), ``unset`` from a ``str``
                             (pydash returns False).
``none-intermediate``  4     ``set``/``update`` crosses an existing ``None``
                             intermediate: triefocals replaces it, pydash
                             no-ops (or raises ``TypeError`` when an index
                             token addresses an intermediate below it).
``slot-difference``    5     a write's ``str`` token reads an existing int
                             key of a dict/Map only via the ``int(key)``
                             fallback: triefocals writes/removes that int
                             key, pydash writes a second ``str`` key (at any
                             depth) or, for ``unset``, does nothing. Also:
                             ``unset`` crossing a record intermediate, which
                             triefocals reads like ``get`` and pydash's
                             ``unset`` (subscript only) can't step through.
``unset-return``       6     every ``unset``: triefocals returns the new
                             object, pydash a bool.
``unset-field``        6     ``unset`` of a record field, present or
                             not: triefocals raises ``TypeError``, pydash
                             returns False (or no-ops).
``removal-refused``    6     ``unset`` whose last container is present and
                             neither a ``Map`` nor a ``list`` nor a record
                             nor a ``str`` (a ``dict``, a ``tuple``, a
                             scalar), present key or not: triefocals
                             raises ``TypeError`` (the removal rule,
                             triefocals-4az.86.20), pydash deletes or
                             no-ops.
``empty-path``         7     ``set``/``update``/``unset`` with
                             ``tokens == []``: the empty path is the
                             whole object, which ``set`` replaces
                             (pydash writes under a ``None`` key) and
                             ``unset`` can't remove: ``TypeError``
                             (pydash no-ops, returning ``False``).
``missing-keyerror``   8     ``get`` on a missing path, ``update`` on a
                             missing leaf: ``KeyError`` (pydash returns
                             ``None`` / calls the updater with ``None``);
                             ``update_default`` on a missing leaf: the
                             updater sees the default, not ``None`` (unless
                             pydash no-ops at a ``None`` intermediate).
=====================  ====  ==============================================

Not classified:

- Doc 1 (nothing is mutated) applies to every write; parity beads compare
  pydash's mutated deep copy against triefocals' return value instead.
- Doc 10 (``*_path`` methods) is about names, not behaviour.
- The one-way ``int(key)`` read fallback is pydash's own rule, so reads agree;
  :func:`reads_via_int_fallback` labels such cases for coverage only.

``Map`` is classified as the ``dict`` it thaws to (pydash would treat it as
read-only, but triefocals' docs present every divergence on ``Map`` data); a
``tuple``, namedtuple or frozen dataclass is classified as itself (doc 3).
Negative or out-of-range indexes that make either library raise
``IndexError`` aren't modelled: the path strategies only draw indexes 0-3.
One such raise still reaches a flagged case: a ``str`` token reading an int key
through the ``int(key)`` fallback into a namedtuple, then an index past its last
field. Triefocals raises ``IndexError`` there and pydash writes a fresh ``str``
key; ``_tf_can_store`` treats it as a failed store, so it's ``slot-difference``.
"""

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from immutables import Map

type Op = Literal["get", "has", "set", "update", "update_default", "unset"]
type Token = str | int

OPS: tuple[Op, ...] = ("get", "has", "set", "update", "update_default", "unset")

CONTAINER_CREATION = "container-creation"
IMMUTABLE_WRITE = "immutable-write"
LEAF_WRITE = "leaf-write"
NONE_INTERMEDIATE = "none-intermediate"
SLOT_DIFFERENCE = "slot-difference"
UNSET_RETURN = "unset-return"
UNSET_FIELD = "unset-field"
REMOVAL_REFUSED = "removal-refused"
EMPTY_PATH = "empty-path"
MISSING_KEYERROR = "missing-keyerror"

DIVERGENCES: frozenset[str] = frozenset(
    {
        CONTAINER_CREATION,
        IMMUTABLE_WRITE,
        LEAF_WRITE,
        NONE_INTERMEDIATE,
        SLOT_DIFFERENCE,
        UNSET_RETURN,
        UNSET_FIELD,
        REMOVAL_REFUSED,
        EMPTY_PATH,
        MISSING_KEYERROR,
    }
)

_TEXT = (str, bytes, bytearray)


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"


MISSING: Any = _Missing()


# ---- pydash base_get, re-implemented (pydash.helpers.base_get, 8.1.0)


def _subscript(obj: Any, key: Any) -> Any:
    """``obj[key]``, then ``obj[int(key)]`` for a non-int key; ``MISSING`` if both fail."""
    try:
        return obj[key]
    except Exception:
        pass
    if not isinstance(key, int):
        try:
            return obj[int(key)]
        except Exception:
            pass
    return MISSING


def read_step(node: object, tok: Token) -> tuple[Any, Token]:
    """``(child, slot)``: what ``base_get(node, tok)`` reads, and the key it hit.

    ``child`` is ``MISSING`` when nothing is there (``node`` ``None`` included);
    ``slot`` is ``int(tok)`` when only the ``int`` fallback hit, else ``tok``.
    """
    if node is None:
        return MISSING, tok
    if isinstance(node, dict):
        if tok in node:
            return node[tok], tok
        if not isinstance(tok, int):
            try:
                ikey = int(tok)
            except Exception:
                return MISSING, tok
            if ikey in node:
                return node[ikey], ikey
        return MISSING, tok
    is_nt = isinstance(node, tuple) and hasattr(node, "_fields")
    if isinstance(node, (Mapping, Sequence)) and not is_nt:
        return _hit(node, tok)
    # _base_get_object: subscript first, then getattr
    child, slot = _hit(node, tok)
    if child is MISSING and isinstance(tok, str):
        try:
            return getattr(node, tok), tok
        except Exception:
            pass
    return child, slot


def _hit(node: Any, tok: Token) -> tuple[Any, Token]:
    try:
        return node[tok], tok
    except Exception:
        pass
    if not isinstance(tok, int):
        try:
            ikey = int(tok)
            return node[ikey], ikey
        except Exception:
            pass
    return MISSING, tok


# ---- container kinds


def _is_record(x: object) -> bool:
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return True
    return isinstance(x, tuple) and hasattr(x, "_fields")


def _is_frozen_record(x: object) -> bool:
    if isinstance(x, tuple):  # namedtuple
        return True
    params = getattr(type(x), "__dataclass_params__", None)
    return bool(params is not None and params.frozen)


def _record_fields(x: object) -> tuple[str, ...]:
    if isinstance(x, tuple):
        return tuple(getattr(x, "_fields"))
    return tuple(f.name for f in dataclasses.fields(x))  # type: ignore[arg-type]


def _int_able(tok: Token) -> bool:
    try:
        int(tok)
    except ValueError:
        return False
    return True


def _read_path(data: object, toks: Sequence[Token]) -> Any:
    """What ``get`` reads at ``toks`` (``MISSING`` when absent, a ``None`` intermediate included)."""
    node = data
    for tok in toks:
        node, _ = read_step(node, tok)
        if node is MISSING:
            break
    return node


# ---- triefocals, simulated (set_/update/unset): the label it raises with, or None


def _tf_can_store(node: object, slot: Token) -> bool:
    """Whether ``_containers.store(node, slot, v)`` succeeds."""
    if isinstance(node, (Map, dict)):
        return True
    if _is_record(node):
        if isinstance(slot, int):
            return isinstance(node, tuple) and 0 <= slot < len(node)
        return slot in _record_fields(node)
    if isinstance(node, (list, tuple)):
        return _int_able(slot)
    return False  # str, bytes, numbers, None, ...


def _tf_write(data: object, toks: list[Token], op: Op) -> tuple[str | None, set[str]]:
    """``(raise label or None, flags)``; flags name the creations the write does."""
    flags: set[str] = set()
    leaf_missing = _read_path(data, toks) is MISSING
    if op == "update" and leaf_missing:
        return MISSING_KEYERROR, flags
    node = data
    for i, tok in enumerate(toks):
        child, slot = read_step(node, tok)
        if not _tf_can_store(node, slot):
            return LEAF_WRITE, flags
        if i == len(toks) - 1:
            break
        if child is MISSING or child is None:
            flags.add(CONTAINER_CREATION if child is MISSING else NONE_INTERMEDIATE)
            break  # creating from here on always succeeds
        node = child
    if op == "update_default" and leaf_missing and NONE_INTERMEDIATE not in flags:
        flags.add(MISSING_KEYERROR)  # the updater sees the default; pydash's sees None
    return None, flags


type _Removal = tuple[int, Token] | None
"""``(id(parent), slot)`` an unset removes, or None for a no-op."""


def _tf_unset(data: object, toks: list[Token]) -> tuple[str | None, _Removal]:
    node = data
    for tok in toks[:-1]:
        node, _ = read_step(node, tok)
        if node is MISSING or node is None:
            return None, None
    if isinstance(node, _TEXT):
        return LEAF_WRITE, None  # decided by type: an absent character too
    if _is_record(node):
        return UNSET_FIELD, None  # decided by type: an absent field too
    if not isinstance(node, (Map, list)):
        return REMOVAL_REFUSED, None  # dict, tuple, str, scalar: present key or not
    child, slot = read_step(node, toks[-1])
    if child is MISSING:
        return None, None
    return None, (id(node), slot)


# ---- pydash 8.1.0, simulated (update_with / unset)


def _pd_settable(x: object) -> bool:
    """Whether pydash's ``setattr(x, name, v)`` succeeds for a str name."""
    return hasattr(x, "__dict__") and not _is_frozen_record(x)


def _pd_write(data: object, toks: list[Token]) -> tuple[str | None, bool]:
    """``(raise label or None, slot_difference)`` for pydash ``set_``/``update`` along ``toks``.

    Follows ``update_with``: each intermediate is ``base_set(..., allow_override=False)``
    then ``base_get``; the leaf is ``base_set``. Once pydash creates a container
    (or hits a ``None``, after which steps no-op) nothing below can raise, except
    an int token on an intermediate ``None``. The raise label is
    ``NONE_INTERMEDIATE`` for that raise (doc 4: pydash reached an existing
    ``None``), else ``IMMUTABLE_WRITE`` (doc 3).
    """
    target = data
    sd = False
    for i, tok in enumerate(toks):
        last = i == len(toks) - 1
        if target is None:
            # target stays None and every step no-ops, except an intermediate int
            # token: base_set evaluates hasattr(None, 0) (TypeError) before its
            # None check
            raises = any(isinstance(t, int) for t in toks[i:-1])
            return (NONE_INTERMEDIATE if raises else None), sd
        if isinstance(target, (Map, dict)):
            if tok in target and not last:
                target = target[tok]
                continue
            if tok not in target and read_step(target, tok)[0] is not MISSING:
                sd = True  # the read hit int(tok); pydash writes tok as parsed
            return None, sd
        if isinstance(target, list):
            if not _int_able(tok):
                return IMMUTABLE_WRITE, sd
            k = int(tok)
            if last or k >= len(target):
                return None, sd
            target = target[k]
            continue
        if isinstance(tok, int):
            return IMMUTABLE_WRITE, sd  # hasattr/setattr with an int name: TypeError
        if not last and hasattr(target, tok):
            child = read_step(target, tok)[0]
            target = None if child is MISSING else child
            continue
        return (None if _pd_settable(target) else IMMUTABLE_WRITE), sd
    return None, sd


def _pd_subscript(target: Any, tok: Token) -> Any:
    """pydash ``unset``'s step: ``target[tok]``, ``target[int(tok)]`` on TypeError only."""
    try:
        try:
            return target[tok]
        except TypeError:
            return target[int(tok)]
    except Exception:
        return MISSING


def _pd_unset(data: object, toks: list[Token]) -> tuple[_Removal, int | None]:
    """``(removal, id of the parent reached or None)`` for pydash ``unset``."""
    target: Any = data
    for tok in toks[:-1]:
        target = _pd_subscript(target, tok)
        if target is MISSING:
            return None, None
    tok = toks[-1]
    if isinstance(target, (Map, dict)):  # Map: classified as its dict
        return ((id(target), tok) if tok in target else None), id(target)
    if isinstance(target, list):
        k = tok if isinstance(tok, int) else (int(tok) if _int_able(tok) else None)
        if k is not None and -len(target) <= k < len(target):
            return (id(target), k), id(target)
    return None, id(target)  # no .pop()


# ---- the classifier


def classify(data: object, tokens: Sequence[Token], op: Op) -> frozenset[str]:
    """The documented divergences (see the module table) ``op`` on ``data`` at ``tokens`` hits."""
    if op not in OPS:
        raise ValueError(f"unknown op {op!r}")
    toks = list(tokens)
    if op == "has":
        return frozenset()
    if op == "get":
        return frozenset({MISSING_KEYERROR}) if _read_path(data, toks) is MISSING else frozenset()
    if op == "unset":
        return frozenset({UNSET_RETURN}) | _classify_unset(data, toks)
    return _classify_write(data, toks, op)


def _classify_write(data: object, toks: list[Token], op: Op) -> frozenset[str]:
    if not toks:
        return frozenset({EMPTY_PATH})
    tf_raises, flags = _tf_write(data, toks, op)
    pd_raises, sd = _pd_write(data, toks)
    if tf_raises and pd_raises:
        return frozenset()  # both raise: agreement, whatever the exception types
    if pd_raises == NONE_INTERMEDIATE:
        # pydash raised at an existing None (hasattr(None, 0)); triefocals wrote through it
        return frozenset(flags | {NONE_INTERMEDIATE} | ({SLOT_DIFFERENCE} if sd else set()))
    if pd_raises:
        return frozenset({IMMUTABLE_WRITE})
    if tf_raises == LEAF_WRITE and sd:
        return frozenset({SLOT_DIFFERENCE})  # triefocals followed int(tok) into a leaf
    if tf_raises:
        return frozenset({tf_raises} | ({SLOT_DIFFERENCE} if sd else set()))
    return frozenset(flags | ({SLOT_DIFFERENCE} if sd else set()))


def _classify_unset(data: object, toks: list[Token]) -> frozenset[str]:
    if not toks:
        # The root is present but unremovable (raises); pydash no-ops (empty-path, doc 7).
        return frozenset({EMPTY_PATH})
    tf_raises, ours = _tf_unset(data, toks)
    if tf_raises:
        return frozenset({tf_raises})
    theirs, _ = _pd_unset(data, toks)
    if ours == theirs:
        return frozenset()
    return frozenset({SLOT_DIFFERENCE})


def reads_via_int_fallback(data: object, tokens: Sequence[Token]) -> bool:
    """Whether reading ``tokens`` hits an int slot through a ``str`` token (coverage label).

    Not a divergence: pydash's ``base_get`` has the same one-way fallback.
    """
    node = data
    for tok in tokens:
        node, slot = read_step(node, tok)
        if node is MISSING:
            return False
        if slot != tok:
            return True
    return False
