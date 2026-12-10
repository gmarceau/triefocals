"""Typed creation: the runtime type form drives what a write creates (triefocals-4az.76).

A lens built from ``at[T]`` keeps ``T`` in ``Lens.root``. Walking that form down the
steps (:func:`triefocals._engine.declared_forms`, which calls :func:`child` once per
step) gives the declared type of every intermediate, so a missing (or ``None``) one
is created as the empty value of its *static* type (:func:`create`), not as what the
next step asks for. Design: ``proposals/sound-creation.md`` (Q5, Q8 and the 4az.76
amendments).

The form walk
-------------

* ``Map[K, V]`` / ``Mapping[K, V]`` / ``dict[K, V]`` -> ``V`` for any key;
* ``tuple[T, ...]`` / ``Sequence[T]`` / ``list[T]`` -> ``T``; a fixed
  ``tuple[A, B]`` -> the type at that position;
* a record (dataclass, namedtuple, pydantic model) -> the field's annotation
  (string annotations resolved with ``get_type_hints``);
* a union -> the one member the step can enter (:func:`pick`): a record step
  (``.attr``, ``.field`` attribute) a record, an index step (``.index``, ``[i]``) a
  sequence, a key step a mapping (else a record, for a ``str`` key), an un-hinted
  int item step (``/ 0``, ``.getitem(0)``) a mapping or a sequence, refusing when
  the union has both; ``None`` members are dropped, and a lone remaining member is
  taken whatever the step;
* PEP 695 aliases (``type X = ...``) unwrap ``__value__``; ``Annotated`` its first
  argument; ``NewType`` its supertype.

The walk loses the form (``None`` below: "no form") at ``Any``, ``object``, a
TypeVar, a string annotation it can't resolve, a ``Lens.of`` step, and anything it
doesn't know. Without a form a write creates what the step asks for (Q1: ``.key``
``Map()``, ``.index`` ``()``, ``/``/``.getitem`` ``Map()`` for a non-int key and
``KeyError`` for an int one).

Creation table, at a missing or ``None`` level whose declared type is known
--------------------------------------------------------------------------

Typed steps (``/``, ``.key``, ``.index``, ``.field``, ``.attr``, ``Lens.of``):

* ``Map``/``Mapping`` -> ``Map()``; ``dict``/``MutableMapping`` -> ``{}``;
* ``tuple[T, ...]``/``Sequence[T]`` -> ``()``; ``list``/``MutableSequence`` -> ``[]``
  (a typed write appends at ``len`` only: ``_containers.store(pad=False)``);
* a TypedDict refuses (``KeyError``): ``{}`` may lack its required keys;
* a fixed tuple refuses (``KeyError``): one write into ``()`` gives a 1-tuple. The
  exception is ``tuple[X]`` written at index 0, which gives ``(v,)``;
* a record whose fields all have defaults -> ``Rec()``; any other record, and any
  other class (``int``, a protocol, an ABC) -> ``KeyError``, as ``Lens.of``;
* a union the next step can't pick one member of -> ``KeyError``.

Raw steps (raw-path tokens: ``//``, ``.path(p)``) create by pydash's rules (a key
token ``Map()``, an index token ``()`` padded with ``None``), and the created level
is checked against the form in O(1) (:func:`check_raw`, Q8): the container's class
against the form's origin, the token's class against a plain-class key type, and,
when the token pads, whether the element type admits ``None``. A disagreement
raises ``TypeError``. Existing containers are never checked.
"""

import collections.abc
import dataclasses
import functools
import inspect
import reprlib
import types
import typing
from collections.abc import Hashable
from typing import Any, Final, NewType, get_args, get_origin, get_type_hints

from immutables import Map
from pydantic import BaseModel
from typing_extensions import is_typeddict

from triefocals._sentinel import MISSING
from triefocals._steps import Custom, Prop, Step

AMBIGUOUS: Final = object()
""":func:`pick` result for a union the step can't pick exactly one member of."""

_FORMLESS: Final = (Any, object)


def resolve(form: object) -> object:
    """``form`` with aliases, ``Annotated`` and ``NewType`` unwrapped; ``None`` when it
    says nothing usable (no form, ``Any``, ``object``, a TypeVar, a string or
    ``ForwardRef``, ``Literal``, a subscripted PEP 695 alias)."""
    while True:
        if form is None or form in _FORMLESS:
            return None
        if isinstance(form, typing.TypeAliasType):
            form = form.__value__
            continue
        if isinstance(form, NewType):
            form = form.__supertype__
            continue
        origin = get_origin(form)
        if origin is typing.Annotated:
            form = get_args(form)[0]
            continue
        if isinstance(form, (str, typing.ForwardRef, typing.TypeVar, typing.ParamSpec)):
            return None
        if origin is typing.Literal or isinstance(origin, typing.TypeAliasType):
            return None
        return form


def is_type_form(v: object) -> bool:
    """A class, a parametrized generic (``Map[str, int]``), a PEP 695 alias or any
    other object of a ``typing``/``typing_extensions`` type (``TypeVar``, ``NewType``,
    ``Never``, ``ForwardRef``, bare ``Union``, ...): what ``at[T]`` takes and ``at(v)``
    does not. ``annotationlib`` is where ``ForwardRef`` lives from Python 3.14. A class
    stored as data can't be a focus root (documented limitation)."""
    return (
        isinstance(v, type | types.GenericAlias | typing.TypeAliasType)
        or get_origin(v) is not None
        or type(v).__module__ in ("typing", "typing_extensions", "annotationlib")
    )


def _is_union(form: object) -> bool:
    return get_origin(form) in (typing.Union, types.UnionType)


def _origin_class(form: object) -> type | None:
    """The class a (resolved, non-union) form stands for, or ``None``."""
    origin = get_origin(form) or form
    return origin if isinstance(origin, type) else None


_PROMOTIONS: Final[dict[type, tuple[type, ...]]] = {float: (float, int), complex: (complex, float, int)}
"""PEP 484's numeric tower: mypy accepts an ``int`` where a ``float`` is declared."""


def _runtime_class(cls: type) -> type:
    """The class ``cls``'s values have at runtime: ``dict`` for a TypedDict (its values
    are plain dicts, and Python refuses ``isinstance``/``issubclass`` against it)."""
    return dict if is_typeddict(cls) else cls


def check_root(form: object, v: object) -> None:
    """``TypeError`` when ``v``'s class can't be the root of the form ``form``: an O(1)
    ``isinstance`` against the class ``form`` stands for (aliases, ``Annotated`` and
    ``NewType`` unwrapped). Skipped for forms that are no single class (unions,
    TypeVars, ``Any``/``object``, ``Literal``) and protocols; what ``v`` holds inside
    is not looked at (only O(1) checks run unasked)."""
    m = resolve(form)
    if m is None or _is_union(m):
        return
    cls = _origin_class(m)
    if cls is None or getattr(cls, "_is_protocol", False):
        return
    cls = _runtime_class(cls)
    if not isinstance(v, _PROMOTIONS.get(cls, cls)):
        raise TypeError(
            f"this lens's root is {_show(form)}, so it binds a {cls.__qualname__}: "
            f"got {type(v).__qualname__} {reprlib.repr(v)}."
        )


def is_record(cls: type) -> bool:
    """A dataclass, a namedtuple or a pydantic model."""
    return (
        dataclasses.is_dataclass(cls)
        or (issubclass(cls, tuple) and hasattr(cls, "_fields"))
        or issubclass(cls, BaseModel)
    )


def _family(form: object) -> str | None:
    """``"mapping"``, ``"sequence"``, ``"record"`` or ``None`` for a resolved form."""
    cls = _origin_class(form)
    if cls is None:
        return None
    if is_record(cls):
        return "record"
    if issubclass(cls, collections.abc.Mapping):
        return "mapping"
    if issubclass(cls, collections.abc.Sequence) and not issubclass(cls, (str, bytes, bytearray)):
        return "sequence"
    return None


def _wants(step: Step) -> tuple[str, ...]:
    """The families a step enters, most specific first (see :func:`pick`)."""
    if type(step) is Prop:
        if step.record:
            return ("record",)
        if step.seq:
            return ("sequence",)
        return ("mapping", "record") if isinstance(step.key, str) else ("mapping",)
    return ()


def pick(form: object, step: Step) -> object:
    """The resolved form ``step`` steps into: ``form`` itself, or for a union the one
    member ``step`` can enter (``None`` members dropped; a lone remaining member is
    taken whatever the step: the form wins). An un-hinted int item step (``/ 0``,
    ``.getitem(0)``) enters a mapping and a sequence alike, so it picks the single
    mapping-or-sequence member (Q1). ``None`` when there is no form,
    :data:`AMBIGUOUS` when a union has no or several members ``step`` can enter."""
    form = resolve(form)
    if form is None or not _is_union(form):
        return form
    members = [resolve(a) for a in get_args(form) if a is not type(None)]
    if len(members) == 1:
        return members[0]
    if any(m is None for m in members):
        return AMBIGUOUS  # a member says nothing (Any, a TypeVar): can't rule it out
    if type(step) is Prop and step.unhinted and _index(step) is not None:
        # an un-hinted int (/ 0, .getitem(0)) enters a Map[int, V] and a tuple alike (Q1)
        found = [m for m in members if _family(m) in ("mapping", "sequence")]
        return found[0] if len(found) == 1 else AMBIGUOUS
    for family in _wants(step):
        found = [m for m in members if _family(m) == family]
        if len(found) == 1:
            return found[0]
        if found:
            return AMBIGUOUS
    return AMBIGUOUS


@functools.cache
def _hints(cls: type) -> dict[str, Any]:
    """``get_type_hints(cls)``; when one annotation can't be resolved, each field's
    hint resolved on its own, the unresolvable ones left as written (a string says
    nothing as a form, and doesn't admit ``None``), so its siblings keep theirs."""
    try:
        return get_type_hints(cls)
    except Exception:
        pass
    hints: dict[str, Any] = {}
    for base in reversed(cls.__mro__):
        try:
            own = inspect.get_annotations(base)
        except Exception:
            continue
        scope = {**vars(base), **{p.__name__: p for p in getattr(base, "__type_params__", ())}}
        for name, annotation in own.items():
            stub = type("_", (), {"__module__": base.__module__, "__annotations__": {name: annotation}})
            try:
                hints[name] = get_type_hints(stub, localns=scope)[name]
            except Exception:
                hints[name] = annotation
    return hints


def child(form: object, step: Step) -> object:
    """The declared type of the focus after ``step``, from the declared type ``form``
    of the focus before it; ``None`` when unknown (see the module docstring)."""
    if step.transparent:
        return form
    if type(step) is not Prop:
        return None  # Lens.of (and V6 traversals): the form is lost
    m = pick(form, step)
    if m is None or m is AMBIGUOUS:
        return None
    cls = _origin_class(m)
    if cls is None:
        return None
    args = get_args(m)
    key = step.key
    if is_record(cls):
        if isinstance(key, int) and not isinstance(key, bool) and hasattr(cls, "_fields"):
            fields: tuple[str, ...] = getattr(cls, "_fields")
            key = fields[key] if -len(fields) <= key < len(fields) else None
        return _hints(cls).get(key) if isinstance(key, str) else None
    if is_typeddict(cls):  # its field's hint (get_type_hints strips Required/NotRequired)
        return _hints(cls).get(key) if isinstance(key, str) else None
    if issubclass(cls, collections.abc.Mapping):
        return args[1] if len(args) == 2 else None
    if issubclass(cls, tuple):
        if len(args) == 2 and args[1] is Ellipsis:
            return args[0]
        if args and args != ((),) and isinstance(key, int) and not isinstance(key, bool):
            return args[key] if -len(args) <= key < len(args) else None
        return None
    if issubclass(cls, collections.abc.Sequence):
        return args[0] if len(args) == 1 else None
    return None


def _fixed_tuple(form: object) -> tuple[object, ...] | None:
    """The element types of a fixed tuple form (``tuple[int, str]``, ``tuple[()]``),
    else ``None`` (a variadic or bare tuple, or not a tuple)."""
    if get_origin(form) is not tuple:
        return None
    args = get_args(form)
    if len(args) == 2 and args[1] is Ellipsis:
        return None
    return () if args == ((),) else args


def _index(step: Step) -> int | None:
    key = step.key if type(step) is Prop else None
    return key if isinstance(key, int) and not isinstance(key, bool) else None


def _all_defaults(cls: type) -> bool:
    """Every field of record ``cls`` has a default, so ``cls()`` builds it."""
    if issubclass(cls, BaseModel):
        return not any(f.is_required() for f in cls.model_fields.values())
    if dataclasses.is_dataclass(cls):
        return all(
            f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING
            for f in dataclasses.fields(cls)
            if f.init
        )
    defaults: dict[str, object] = getattr(cls, "_field_defaults")
    return len(defaults) == len(getattr(cls, "_fields"))


def _typed_empty(m: object, nxt: Step) -> object:
    """The empty value of the resolved, non-union form ``m``, or ``MISSING`` when it
    has none (see the module docstring's creation table)."""
    cls = _origin_class(m)
    if cls is None or is_typeddict(cls):
        return MISSING  # a TypedDict is never created: {} may lack its required keys
    if is_record(cls):
        return cls() if _all_defaults(cls) else MISSING
    if issubclass(cls, (dict, collections.abc.MutableMapping)):
        return {} if issubclass(dict, cls) else MISSING
    if issubclass(cls, collections.abc.Mapping):
        return Map() if issubclass(Map, cls) else MISSING
    if issubclass(cls, (list, collections.abc.MutableSequence)):
        return [] if issubclass(list, cls) else MISSING
    if issubclass(cls, collections.abc.Sequence) and not issubclass(cls, (str, bytes, bytearray)):
        fixed = _fixed_tuple(m)
        if fixed is not None and not (len(fixed) == 1 and _index(nxt) == 0):
            return MISSING  # one write into () can't make a fixed tuple, but tuple[X] at 0
        return () if issubclass(tuple, cls) else MISSING
    return MISSING


def _admits_none(form: object) -> bool:
    form = resolve(form)
    if form is None or form is type(None):
        return True
    return _is_union(form) and any(resolve(a) in (None, type(None)) for a in get_args(form))


def check_raw(m: object, created: object, nxt: Prop) -> str | None:
    """Why the container pydash creates (``created``, for raw token ``nxt``) disagrees
    with the resolved, non-union form ``m``, or ``None`` when it agrees. O(1)."""
    cls = _origin_class(m)
    if cls is None or not isinstance(created, _runtime_class(cls)):
        return f"the raw path creates {type(created).__name__}"
    args = get_args(m)
    if isinstance(created, collections.abc.Mapping):
        if len(args) == 2:
            k = args[0]
            if isinstance(k, type) and get_origin(k) is None and not isinstance(nxt.key, k):
                return f"the raw path writes key {nxt.key!r} ({type(nxt.key).__name__})"
        return None
    i = _index(nxt)
    fixed = _fixed_tuple(m)
    if fixed is not None:
        return None if len(fixed) == 1 and i == 0 else "the raw path creates a tuple of another length"
    if i is not None and i > 0 and not _admits_none(args[0] if args else None):
        return f"the raw path pads with None up to index {i}"
    return None


def create(declared: object, nxt: Step, key: Hashable | None) -> object:
    """The value replacing a missing/``None`` level declared ``declared`` before step
    ``nxt`` (``key`` is that level's key, for errors).

    No form -> ``nxt.empty()`` (which may be ``MISSING``: the caller decides), except
    an un-hinted int item step (``/ 0``, ``.getitem(0)``), which raises ``KeyError``:
    an int fits both ``Map[int, V]`` and ``tuple[E, ...]`` (Q1); so does a union with
    both a mapping and a sequence member (:func:`pick` is :data:`AMBIGUOUS`). Raw
    ``nxt`` -> ``nxt.empty()`` checked by :func:`check_raw` (``TypeError``). Typed
    ``nxt`` -> the form's empty value, else ``KeyError``.
    """
    m = pick(declared, nxt)
    if (m is None or m is AMBIGUOUS) and isinstance(nxt, Prop) and nxt.unhinted and isinstance(nxt.key, int):
        raise KeyError(
            f"cannot create {key!r}: no declared type says whether it is a Map or a tuple for "
            f"the int item step {nxt.key!r}; spell the step .key({nxt.key!r}) (Map) or "
            f".index({nxt.key!r}) (tuple), or give the root a declared type with at[T]"
        )
    if m is None or type(nxt) not in (Prop, Custom):
        return nxt.empty()
    if isinstance(nxt, Prop) and nxt.raw:
        created = nxt.empty()
        members = [m] if m is not AMBIGUOUS else [resolve(a) for a in get_args(resolve(declared))]
        whys = [check_raw(x, created, nxt) for x in members if x is not None and x is not type(None)]
        if whys and all(whys):
            raise TypeError(f"cannot create {key!r}: {whys[0]}, but its declared type is {_show(declared)}")
        return created
    if m is AMBIGUOUS:
        raise KeyError(key)
    created = _typed_empty(m, nxt)
    if created is MISSING:
        raise KeyError(key)
    return created


def admits_none_strictly(form: object) -> bool:
    """``None`` is assignable to the declared type ``form``: ``Any``, ``object``,
    ``None`` and a union holding one of them (a ``Literal`` holding ``None`` too),
    looking through PEP 695 aliases, ``Annotated`` and ``NewType``. Everything else
    is ``False``, including a TypeVar, a string or ``ForwardRef`` and an unknown form
    (unlike :func:`_admits_none`, which is lenient on what it can't judge; D4)."""
    while True:
        if form is None or form is type(None) or form in _FORMLESS:
            return True
        if isinstance(form, typing.TypeAliasType):
            form = form.__value__
            continue
        if isinstance(form, NewType):
            form = form.__supertype__
            continue
        origin = get_origin(form)
        if origin is typing.Annotated:
            form = get_args(form)[0]
            continue
        if isinstance(origin, typing.TypeAliasType):
            form = origin.__value__  # a parameter left as a TypeVar answers False: conservative
            continue
        if origin is typing.Literal:
            return None in get_args(form)
        if _is_union(form):
            return any(admits_none_strictly(a) for a in get_args(form))
        return False


_UNDECLARED: Final = object()
""":func:`_record_slot`'s type for a field without an annotation (``collections.namedtuple``)."""


def _record_slot(cls: type, key: Hashable) -> tuple[str, object] | None:
    """The field name and declared type ``key`` addresses in record ``cls`` (a
    namedtuple int index maps to its field; :data:`_UNDECLARED` for a field with no
    annotation), or ``None`` for an absent field."""
    fields: tuple[str, ...] = getattr(cls, "_fields", ())
    if isinstance(key, int) and not isinstance(key, bool) and fields:
        key = fields[key] if -len(fields) <= key < len(fields) else None
    if not isinstance(key, str):
        return None
    hints = _hints(cls)
    if key in hints:
        return key, hints[key]
    return (key, _UNDECLARED) if key in fields else None


def check_removal(container: object, key: Hashable, step: Step, form: object) -> bool:
    """How ``container`` loses the entry at ``key`` (the removal rule of
    ``unset``/``omit``/``pop``, triefocals-4az.86.20 and 86.30;
    ``proposals/86-20-review.md``): ``False`` to delete it, ``True`` to write ``None``
    in its slot, ``TypeError`` when neither is sound.

    ``form`` is ``container``'s declared type (``None``: no form); ``step`` addresses
    the entry. ``container`` is ``MISSING`` for an absent container, which only a
    known form can refuse (formless: the removal is a no-op, D2). Decided by type
    before data: whether ``key`` is present is never looked at. In order:

    * class first: an ``immutables.Map`` or a ``list`` deletes;
    * then the form, parametrized only (``at(v)``'s bare ``type(v)`` is no form, D1;
      a union resolved by :func:`pick`, :data:`AMBIGUOUS` is no form): a variadic
      sequence (``tuple[T, ...]``, ``list[T]``, ``Sequence[T]``) or a mapping that is
      not a TypedDict (``dict[K, V]``, ``Mapping[K, V]``, ``Map[K, V]``) deletes;
    * a fixed-shape container writes ``None`` when the slot's declared type admits it
      (:func:`admits_none_strictly`): a fixed tuple (by its form; an index past the
      form's length has no slot, so there is nothing to remove) or a record (by the
      form or ``container``'s class: its field hints; an absent field refuses);
    * everything else refuses: a tuple or dict without a form, a TypedDict, a fixed
      tuple slot or record field that doesn't admit ``None``, a value with no entries.
    """
    if isinstance(container, (Map, list)):
        return False
    m = pick(form, step)
    if m is AMBIGUOUS:
        m = None
    cls = _origin_class(m) if m is not None else None
    if cls is not None and is_typeddict(cls):
        raise TypeError(
            f"cannot remove key {key!r} from TypedDict {cls.__qualname__}: a TypedDict never "
            "loses a key; use Map[K, V] or a dataclass with an optional field"
        )
    if cls is not None and get_args(m):
        if issubclass(cls, collections.abc.Mapping):
            return False
        if _family(m) == "sequence":
            fixed = _fixed_tuple(m)
            if fixed is None:
                return False
            if not (isinstance(key, int) and not isinstance(key, bool) and -len(fixed) <= key < len(fixed)):
                return True  # no such slot: nothing present to remove
            slot = fixed[key]
            if admits_none_strictly(slot):
                return True
            raise TypeError(
                f"cannot remove index {key!r} from {_show(m)}: a fixed tuple never changes length and "
                f"{_show(slot)} does not admit None; declare it {_show(slot)} | None"
            )
    record = cls if cls is not None and is_record(cls) else type(container)
    if is_record(record):
        found = _record_slot(record, key)
        if found is None:
            raise TypeError(f"cannot remove field {key!r} from {record.__qualname__}: it is not a record field")
        name, slot = found
        if slot is not _UNDECLARED and admits_none_strictly(slot):
            return True
        if slot is _UNDECLARED:
            why, fix = "its type is not declared", "declare it X | None"
        elif isinstance(slot, (str, typing.ForwardRef)):
            text = slot if isinstance(slot, str) else slot.__forward_arg__
            why = f"its annotation {text!r} cannot be resolved"
            fix = "make the name importable where the class is defined, and the type admit None"
        else:
            why, fix = f"{_show(slot)} does not admit None", f"declare it {_show(slot)} | None"
        raise TypeError(
            f"cannot remove field {name!r} from {record.__qualname__}: a record field never vanishes and "
            f"{why}; {fix}"
        )
    if container is MISSING:
        return False  # an absent container whose form says nothing: nothing to remove (D2)
    kind = type(container).__name__
    if isinstance(container, (dict, tuple)):
        example = "dict[str, int]" if isinstance(container, dict) else "tuple[int, ...]"
        raise TypeError(
            f"cannot remove {key!r} from a {kind}: no declared type says it may lose an entry "
            "(a dict may be a TypedDict, a tuple may be fixed); declare it, e.g. "
            f"at[{example}](v) or unset(v, at[{example}] // {key!r})"
        )
    raise TypeError(f"cannot remove {key!r} from a {kind}: it has no entries that may vanish")


def check_index_write(step: Step, form: object) -> None:
    """Refuse a write that stores through a typed int item step (``.index(i)``,
    ``/ i``, ``.getitem(i)``, ``.key(i)``) into a container whose declared type
    ``form`` is a fixed tuple of length other than 1 (soundness-audit S1,
    triefocals-4az.86.18): ``TypeError``, decided by type before data.

    mypy types such a step on ``tuple[int, str]`` as the join ``object`` while the
    root keeps its exact type, so the written value is unchecked. The marker
    overloads refuse it statically for lengths 2..8; this covers what they can't
    see (an ``Any``-typed lens, longer tuples) whenever the form is known. Raw-path
    steps (``//``, ``.path``) return ``Any``, which is honest, and ``.field``
    subscripts type the slot exactly, so both stay allowed. ``tuple[X]`` has one
    slot type and stays allowed too."""
    if type(step) is not Prop or step.raw or step.subscript or step.record:
        return
    i = _index(step)
    if i is None:
        return
    m = pick(form, step)
    fixed = _fixed_tuple(m) if m is not None and m is not AMBIGUOUS else None
    if fixed is None or len(fixed) == 1:
        return
    spelling = f".index({i})" if step.seq else f"/ {i}" if step.unhinted else f".key({i})"
    raise TypeError(
        f"cannot write through {spelling} into {_show(m)}: its slots have different types; "
        f"use .field(lambda t: t[{i}])"
    )


def _show(form: object) -> str:
    return form.__name__ if isinstance(form, type) and not get_args(form) else repr(form)
