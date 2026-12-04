"""pydantic integration: ``immutables.Map[K, V]`` as a strict pydantic type, and cached adapters.

Two pieces (pydantic is a hard dependency of triefocals):

* :func:`map_core_schema` — the ``__get_pydantic_core_schema__`` hook for
  ``immutables.Map``. ``Map`` is a locked C type (no ``setattr``, no
  subclassing) and pydantic has no public registry for third-party types, so
  :func:`install_map_schema` writes the hook into ``Map``'s type dict with
  :func:`triefocals._typedict.install`. ``import triefocals`` calls it (V3
  implementation, triefocals-4az.6.1).
  This makes core triefocals CPython-only and changes pydantic's behaviour for
  ``Map`` process-wide: from "no schema for this type" to real validation.
  Accepted by the epic.
* :func:`as_adapter` — one ``TypeAdapter`` per type form, cached. Used by
  ``.check(T)`` / ``.path(p, T)`` (V5) so each ``Check`` step builds its
  adapter once.

Known limit (documented, not fixed): pydantic doesn't revalidate stdlib
dataclass instances, so validating ``SomeDataclass`` is shallow (isinstance
only). Check the leaves instead.
"""

from collections.abc import Callable
from typing import Any, Final, get_args, overload

from immutables import Map
from pydantic import GetCoreSchemaHandler, TypeAdapter
from pydantic_core import CoreSchema
from pydantic_core import core_schema as cs

from triefocals import _typedict

__all__ = ["SCHEMA_HOOK", "as_adapter", "install_map_schema", "map_core_schema"]

SCHEMA_HOOK: Final = "__get_pydantic_core_schema__"
"""The attribute :func:`install_map_schema` sets on ``immutables.Map``."""


def map_core_schema(cls: type[Any], source: Any, handler: GetCoreSchemaHandler, /) -> CoreSchema:
    """pydantic core schema for ``immutables.Map`` / ``Map[K, V]``.

    Installed as ``Map.__get_pydantic_core_schema__`` (a ``classmethod``, so
    ``cls`` is ``Map``); ``source`` is the annotation being built: bare ``Map``
    or ``Map[K, V]``. Bare ``Map`` means ``Map[Any, Any]``.

    Built as a ``lax_or_strict_schema`` that reuses
    ``handler.generate_schema(dict[K, V])`` for the contents, so keys and
    values are validated exactly like a ``dict[K, V]`` field (including
    nesting: ``Map[str, Map[str, int]]``, ``Map[str, int] | None``, and error
    locations such as ``('a', 'b')`` for a bad nested value or
    ``(1, '[key]')`` for a bad key):

    * **strict** (``strict=True``, ``.check``, ``ConfigDict(strict=True)``):
      the input must already be a ``Map`` (a plain ``dict`` is rejected with
      ``is_instance_of``); its items are validated strictly (no coercion, so
      ``Map(a="1")`` fails for ``Map[str, int]``). This is what keeps the lens
      laws holding through ``.check``.
    * **lax** (default model validation, JSON): also accepts a ``dict`` (or a
      JSON object) and converts the validated result to a ``Map``; item values
      are coerced the way ``dict[K, V]`` would coerce them
      (``{"a": "1"}`` -> ``Map({'a': 1})``).
    * **JSON** (``validate_json`` / ``model_validate_json``): JSON has no
      ``Map``, so a JSON object is accepted even in strict mode (its items are
      still validated strictly) and becomes a ``Map``.
    * **serialization**: to a plain ``dict`` (``model_dump`` gives a dict,
      ``model_dump_json`` a JSON object); the JSON schema is the one of
      ``dict[K, V]`` (``{"type": "object", "additionalProperties": ...}``).
    * **identity**: when the input is a ``Map`` and every validated key and
      value is the very object that came in, the input ``Map`` itself is
      returned (``TypeAdapter(Map[str, Map[str, int]]).validate_python(m,
      strict=True) is m``). Otherwise a new ``Map`` is built from the
      validated items.
    """
    args = get_args(source)
    key_t, value_t = args if len(args) == 2 else (Any, Any)
    as_dict = handler.generate_schema(dict[key_t, value_t])  # type: ignore[valid-type]

    def from_map(value: Any, validate_items: cs.ValidatorFunctionWrapHandler) -> Map[Any, Any]:
        if not isinstance(value, Map):  # lax only: a dict / Mapping / JSON object
            return Map(validate_items(value))
        items = dict(value.items())
        out: dict[Any, Any] = validate_items(items)
        if len(out) == len(items) and all(
            k_out is k_in and v_out is v_in for (k_out, v_out), (k_in, v_in) in zip(out.items(), items.items())
        ):
            return value
        return Map(out)

    lax = cs.no_info_wrap_validator_function(from_map, as_dict)
    strict = cs.chain_schema([cs.is_instance_schema(Map), lax])
    return cs.json_or_python_schema(
        json_schema=lax,  # JSON has no Map: an object is the only way in, even in strict mode
        python_schema=cs.lax_or_strict_schema(lax_schema=lax, strict_schema=strict),
        serialization=cs.plain_serializer_function_ser_schema(_to_dict, return_schema=as_dict),
    )


def _to_dict(m: Map[Any, Any]) -> dict[Any, Any]:
    return dict(m.items())


def install_map_schema() -> None:
    """Install :func:`map_core_schema` as ``immutables.Map.__get_pydantic_core_schema__``.

    Goes through :func:`triefocals._typedict.install` (as a ``classmethod``):
    CPython-only (``ImportError`` elsewhere), idempotent (importing or
    reloading triefocals twice is fine), and never clobbers a
    ``__get_pydantic_core_schema__`` that isn't ours (``RuntimeError``, e.g. if
    a future ``immutables`` ships its own). Called once at ``import triefocals``.
    """
    hook: Callable[..., CoreSchema] = map_core_schema
    _typedict.install(Map, SCHEMA_HOOK, classmethod(hook))


@overload
def as_adapter[T](t: TypeAdapter[T], /) -> TypeAdapter[T]: ...
@overload
def as_adapter[T](t: type[T], /) -> TypeAdapter[T]: ...
def as_adapter(t: Any, /) -> TypeAdapter[Any]:
    """A ``TypeAdapter`` for ``t``, cached per type form.

    * A ``TypeAdapter`` is returned as is (that's how callers pass type forms
      mypy can't take as ``type[T]``: unions, ``Annotated``, ``Literal``...).
    * Any other type form gets ``TypeAdapter(t)``, built once and cached
      (constructing an adapter is expensive). Hashable forms are cached by
      value in an LRU cache capped at 10,000 entries (metadata such as
      ``Field(...)`` hashes by identity, so an unbounded cache could grow
      forever); unhashable ones (rare) build a fresh adapter each call.

    Callers validate with ``adapter.validate_python(v, strict=True)``.
    """
    raise NotImplementedError
