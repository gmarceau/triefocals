"""V3: ``immutables.Map[K, V]`` is a real pydantic type once ``triefocals`` is imported."""

import json
import subprocess
import sys
from typing import Any

import pytest
from immutables import Map
from pydantic import BaseModel, TypeAdapter, ValidationError

import triefocals  # noqa: F401  # installs the schema hook
from triefocals import _typedict
from triefocals._pydantic import SCHEMA_HOOK, install_map_schema


def _errors(adapter: TypeAdapter[Any], value: object, *, strict: bool = True) -> list[tuple[str, tuple[Any, ...]]]:
    with pytest.raises(ValidationError) as exc:
        adapter.validate_python(value, strict=strict)
    return [(e["type"], tuple(e["loc"])) for e in exc.value.errors()]


STR_INT: TypeAdapter[Map[str, int]] = TypeAdapter(Map[str, int])
NESTED: TypeAdapter[Map[str, Map[str, int]]] = TypeAdapter(Map[str, Map[str, int]])


class Inv(BaseModel):
    counts: Map[str, int]
    nested: Map[str, Map[str, int]] = Map()
    maybe: Map[str, int] | None = None


# strict ----------------------------------------------------------------------


def test_strict_accepts_map() -> None:
    m = Map(a=1, b=2)
    assert STR_INT.validate_python(m, strict=True) == m


def test_strict_rejects_wrong_value() -> None:
    assert _errors(STR_INT, Map(a="1")) == [("int_type", ("a",))]


def test_strict_rejects_wrong_key() -> None:
    assert _errors(STR_INT, Map({1: 1})) == [("string_type", (1, "[key]"))]


def test_strict_rejects_plain_dict() -> None:
    assert _errors(STR_INT, {"a": 1}) == [("is_instance_of", ())]


def test_strict_nested_error_location() -> None:
    assert _errors(NESTED, Map(z=Map(q="x"))) == [("int_type", ("z", "q"))]
    assert _errors(NESTED, Map(z={"q": 1})) == [("is_instance_of", ("z",))]


def test_strict_model_config() -> None:
    with pytest.raises(ValidationError):
        Inv.model_validate({"counts": {"a": 1}}, strict=True)
    assert Inv.model_validate({"counts": Map(a=1)}, strict=True).counts == Map(a=1)


# lax -------------------------------------------------------------------------


def test_lax_dict_to_map() -> None:
    out = STR_INT.validate_python({"a": "1"})
    assert isinstance(out, Map)
    assert out == Map(a=1)


def test_lax_coerces_map_contents() -> None:
    out = STR_INT.validate_python(Map(a="1"))
    assert isinstance(out, Map)
    assert out == Map(a=1)


def test_lax_nested_dicts_become_maps() -> None:
    out = NESTED.validate_python({"z": {"q": 1}})
    assert isinstance(out, Map)
    assert isinstance(out["z"], Map)
    assert out == Map(z=Map(q=1))


def test_lax_rejects_non_mapping() -> None:
    assert _errors(STR_INT, [1, 2], strict=False) == [("dict_type", ())]


def test_json_input() -> None:
    out = NESTED.validate_json('{"z": {"q": 1}}')
    assert out == Map(z=Map(q=1))
    assert isinstance(out["z"], Map)
    # JSON can't produce a Map, so strict JSON accepts objects (items still strict)
    assert STR_INT.validate_json('{"a": 1}', strict=True) == Map(a=1)
    with pytest.raises(ValidationError):
        STR_INT.validate_json('{"a": "1"}', strict=True)


# models, serialization, JSON schema -------------------------------------------


def test_map_in_model() -> None:
    inv = Inv(counts={"a": 1}, nested={"x": {"y": 2}})  # type: ignore[arg-type]
    assert inv.counts == Map(a=1)
    assert isinstance(inv.nested["x"], Map)
    dumped = inv.model_dump()
    assert dumped == {"counts": {"a": 1}, "nested": {"x": {"y": 2}}, "maybe": None}
    assert type(dumped["counts"]) is dict
    assert type(dumped["nested"]["x"]) is dict
    assert json.loads(inv.model_dump_json()) == dumped
    assert Inv.model_validate_json(inv.model_dump_json()) == inv


def test_json_schema() -> None:
    assert STR_INT.json_schema() == {"type": "object", "additionalProperties": {"type": "integer"}}


def test_dump_python_and_json() -> None:
    m = Map(z=Map(q=1))
    assert NESTED.dump_python(m) == {"z": {"q": 1}}
    assert NESTED.dump_json(m) == b'{"z":{"q":1}}'


# shapes ----------------------------------------------------------------------


def test_bare_map_accepts_anything() -> None:
    bare: TypeAdapter[Map[Any, Any]] = TypeAdapter(Map)
    m = Map({1: "x", "y": [1]})
    assert bare.validate_python(m, strict=True) is m
    assert bare.validate_python({1: 2}) == Map({1: 2})


def test_optional_map() -> None:
    opt: TypeAdapter[Map[str, int] | None] = TypeAdapter(Map[str, int] | None)
    assert opt.validate_python(None, strict=True) is None
    m = Map(a=1)
    assert opt.validate_python(m, strict=True) is m
    assert Inv(counts=Map(), maybe=Map(a=1)).maybe == Map(a=1)
    with pytest.raises(ValidationError):
        opt.validate_python(Map(a="x"), strict=True)


def test_optional_values() -> None:
    ad: TypeAdapter[Map[str, int | None]] = TypeAdapter(Map[str, int | None])
    m = Map(a=None, b=1)
    assert ad.validate_python(m, strict=True) is m


# identity --------------------------------------------------------------------


def test_identity_preserved() -> None:
    m = Map(a=Map(b=1))
    assert NESTED.validate_python(m, strict=True) is m
    assert NESTED.validate_python(m) is m
    inner = m["a"]
    assert Inv(counts=Map(), nested=m).nested is m
    assert m["a"] is inner


def test_identity_not_preserved_when_coerced() -> None:
    m = Map(a=Map(b="1"))
    out = NESTED.validate_python(m)
    assert out is not m
    assert out == Map(a=Map(b=1))


def test_identity_not_preserved_when_key_coerced() -> None:
    m = Map({1.0: 1})
    out: Map[int, int] = TypeAdapter(Map[int, int]).validate_python(m)
    assert out is not m
    assert [type(k) for k in out] == [int]


# installation ----------------------------------------------------------------


def test_hook_is_installed_and_ours() -> None:
    assert _typedict.is_ours(Map.__dict__[SCHEMA_HOOK])


def test_install_is_idempotent() -> None:
    install_map_schema()
    install_map_schema()
    assert STR_INT.validate_python(Map(a=1), strict=True) == Map(a=1)
    assert TypeAdapter(Map[str, int]).validate_python({"a": "2"}) == Map(a=2)


def test_without_triefocals_map_has_no_schema() -> None:
    """In a fresh interpreter, pydantic refuses Map until triefocals is imported."""
    code = (
        "from immutables import Map\n"
        "from pydantic import TypeAdapter, PydanticSchemaGenerationError\n"
        "try:\n"
        "    TypeAdapter(Map[str, int])\n"
        "except PydanticSchemaGenerationError:\n"
        "    pass\n"
        "else:\n"
        "    raise SystemExit('expected no schema before import')\n"
        "import triefocals\n"
        "assert TypeAdapter(Map[str, int]).validate_python({'a': '1'}) == Map(a=1)\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
