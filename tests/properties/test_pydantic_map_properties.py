"""PT-P1: pydantic ``Map[K, V]`` fields - round-trip and strictness, as properties.

``import triefocals`` installs ``Map.__get_pydantic_core_schema__``
(``triefocals._pydantic.map_core_schema``). Its documented contract, checked
here on generated Maps held by module-level models:

- round-trip: ``model_validate(model_dump(m)) == m`` and the JSON round trip,
  with every ``Map`` field (nested ones too) coming back as a ``Map``, never a
  ``dict`` (``model_dump`` gives plain dicts all the way down);
- dict = Map: lax validation of the equivalent plain dict gives the same Map
  as strict validation of the Map itself;
- identity: strict validation of an already-valid Map returns that very Map;
- lax coercion: item values are coerced like ``dict[K, V]`` (``"3"`` -> ``3``);
- strictness: one wrong value type, one wrong key type (``Map[int, str]``
  with non-int keys), or one non-str key (``Map[str, X]``) is a
  ``ValidationError`` at the documented location (``(field, key)`` for a
  value, ``(field, key, '[key]')`` for a key, ``(field, k1, k2)`` nested), and
  a plain ``dict`` is rejected in strict mode (``is_instance_of``) at the top
  or nested level.

The shared PT-F2 strategies mix leaf types on purpose; typed fields need typed
contents, so the strategies here are local to this file.
"""

from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from immutables import Map
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

import triefocals  # noqa: F401  # installs the Map schema hook

# models ----------------------------------------------------------------------


class Leaves(BaseModel):
    ints: Map[str, int]
    strs: Map[str, str]
    opts: Map[str, int | None]
    by_int: Map[int, str]


class Nested(BaseModel):
    nested: Map[str, Map[str, int]]
    deep: Map[str, Map[str, Map[str, str]]]
    maybe: Map[str, int] | None = None


class StrictLeaves(Leaves):
    model_config = ConfigDict(strict=True)


NESTED_ADAPTER: TypeAdapter[Map[str, Map[str, int]]] = TypeAdapter(Map[str, Map[str, int]])

# strategies ------------------------------------------------------------------

str_keys = st.text(alphabet="ab01", max_size=4)
int_keys = st.integers(-9, 9)
ints = st.integers(-99, 99)
strs = st.text(alphabet="ab01", max_size=4)


def maps(k: st.SearchStrategy[Any], v: st.SearchStrategy[Any], max_size: int = 5) -> st.SearchStrategy[Map[Any, Any]]:
    return st.dictionaries(k, v, max_size=max_size).map(Map)


def leaves_models() -> st.SearchStrategy[Leaves]:
    return st.builds(
        Leaves,
        ints=maps(str_keys, ints),
        strs=maps(str_keys, strs),
        opts=maps(str_keys, st.none() | ints),
        by_int=maps(int_keys, strs),
    )


def nested_models() -> st.SearchStrategy[Nested]:
    return st.builds(
        Nested,
        nested=maps(str_keys, maps(str_keys, ints, 4), 4),
        deep=maps(str_keys, maps(str_keys, maps(str_keys, strs, 3), 3), 3),
        maybe=st.none() | maps(str_keys, ints),
    )


def models() -> st.SearchStrategy[Leaves | Nested]:
    return leaves_models() | nested_models()


# Values of the wrong type for each leaf type, in strict mode. bool is not an
# int and bytes is not a str under strict validation.
NOT_INT = st.one_of(st.integers(-9, 9).map(str), st.floats(allow_nan=False), st.booleans(), st.none(), strs)
NOT_STR = st.one_of(ints, st.floats(allow_nan=False), st.booleans(), st.none(), st.binary(max_size=3))
# Keys that are not str: rejected in strict *and* lax mode (pydantic never
# turns an int/None/tuple into a str key).
NON_STR_KEYS = st.one_of(int_keys, st.none(), st.tuples(int_keys), st.floats(allow_nan=False))
# Keys that are not int in strict mode (lax would coerce "1" -> 1 and 1.0 -> 1).
NOT_INT_KEYS = st.one_of(st.integers(-9, 9).map(str), strs, st.floats(allow_nan=False), st.booleans(), st.none())


# helpers ---------------------------------------------------------------------


def assert_maps_all_the_way_down(x: object) -> None:
    """Every mapping in a validated field is a ``Map`` (no ``dict`` leaked through)."""
    assert not isinstance(x, dict), x
    if isinstance(x, Map):
        for v in x.values():
            assert_maps_all_the_way_down(v)


def assert_dicts_all_the_way_down(x: object) -> None:
    """``model_dump`` output contains no ``Map``."""
    assert not isinstance(x, Map), x
    if isinstance(x, dict):
        for v in x.values():
            assert_dicts_all_the_way_down(v)


def field_maps(m: BaseModel) -> dict[str, Any]:
    return {name: getattr(m, name) for name in type(m).model_fields}


def loc_key(key: Any) -> Any:
    """How pydantic spells a key in an error ``loc``: str and int as is, anything else ``str(key)``."""
    return key if isinstance(key, (str, int)) else str(key)


def errors(exc: pytest.ExceptionInfo[ValidationError]) -> list[tuple[str, tuple[Any, ...]]]:
    return [(e["type"], tuple(e["loc"])) for e in exc.value.errors()]


# round-trip ------------------------------------------------------------------


@given(models())
def test_dump_validate_round_trip(m: Leaves | Nested) -> None:
    dumped = m.model_dump()
    assert_dicts_all_the_way_down(dumped)
    back = type(m).model_validate(dumped)
    assert back == m
    for v in field_maps(back).values():
        assert_maps_all_the_way_down(v)


@given(models())
def test_json_round_trip(m: Leaves | Nested) -> None:
    back = type(m).model_validate_json(m.model_dump_json())
    assert back == m
    for v in field_maps(back).values():
        assert_maps_all_the_way_down(v)


@given(models())
def test_plain_dict_validates_to_the_same_map(m: Leaves | Nested) -> None:
    """Lax validation of the equivalent plain dict = strict validation of the Map."""
    from_dict = type(m).model_validate(m.model_dump())
    from_map = type(m).model_validate(field_maps(m), strict=True)
    assert from_dict == from_map == m
    assert field_maps(from_dict) == field_maps(from_map)


@given(models())
def test_strict_validation_keeps_identity(m: Leaves | Nested) -> None:
    """An already-valid Map comes back as the very same object, nested ones too."""
    fields = field_maps(m)
    out = field_maps(type(m).model_validate(fields, strict=True))
    for name, v in fields.items():
        assert out[name] is v


@given(maps(str_keys, maps(str_keys, ints, 4), 4))
def test_nested_adapter_dict_equals_map(m: Map[str, Map[str, int]]) -> None:
    plain = NESTED_ADAPTER.dump_python(m)
    assert_dicts_all_the_way_down(plain)
    assert NESTED_ADAPTER.validate_python(plain) == m
    assert NESTED_ADAPTER.validate_python(m, strict=True) is m
    assert NESTED_ADAPTER.validate_json(NESTED_ADAPTER.dump_json(m)) == m


@given(st.dictionaries(str_keys, ints, max_size=5))
def test_lax_coerces_values_like_dict(d: dict[str, int]) -> None:
    as_text = Map({k: str(v) for k, v in d.items()})
    out = Leaves.model_validate({"ints": as_text, "strs": {}, "opts": {}, "by_int": {}})
    assert out.ints == Map(d)
    assert isinstance(out.ints, Map)


# strictness ------------------------------------------------------------------


@st.composite
def leaves_with_bad_value(draw: st.DrawFn) -> tuple[dict[str, Any], str, Any]:
    """Leaves fields with one wrong-typed value in field ``name`` at key ``key``."""
    m = draw(leaves_models())
    fields = field_maps(m)
    name = draw(st.sampled_from(["ints", "strs", "opts", "by_int"]))
    bad = draw({"ints": NOT_INT, "opts": NOT_INT.filter(lambda x: x is not None), "strs": NOT_STR, "by_int": NOT_STR}[name])
    key = draw(int_keys if name == "by_int" else str_keys)
    fields[name] = fields[name].set(key, bad)
    return fields, name, key


@given(leaves_with_bad_value())
def test_strict_rejects_wrong_value_type(case: tuple[dict[str, Any], str, Any]) -> None:
    fields, name, key = case
    for model, strict in ((Leaves, True), (StrictLeaves, None)):
        with pytest.raises(ValidationError) as exc:
            model.model_validate(fields, strict=strict)
        assert [loc for _, loc in errors(exc)] == [(name, key)]


@given(leaves_models(), NON_STR_KEYS, st.sampled_from(["ints", "strs", "opts"]), st.booleans())
def test_non_str_keys_rejected(m: Leaves, key: Any, name: str, strict: bool) -> None:
    """A non-str key in a ``Map[str, X]`` fails in strict and lax mode alike."""
    fields = field_maps(m)
    good_value = {"ints": 0, "strs": "", "opts": None}[name]
    fields[name] = fields[name].set(key, good_value)
    with pytest.raises(ValidationError) as exc:
        Leaves.model_validate(fields, strict=strict)
    assert errors(exc) == [("string_type", (name, loc_key(key), "[key]"))]


@given(leaves_models(), NOT_INT_KEYS, strs)
def test_strict_rejects_wrong_key_type(m: Leaves, key: Any, value: str) -> None:
    assume(key not in m.by_int)  # 0.0 == False == 0: an equal key just replaces the value
    fields = field_maps(m)
    fields["by_int"] = m.by_int.set(key, value)
    with pytest.raises(ValidationError) as exc:
        Leaves.model_validate(fields, strict=True)
    assert errors(exc) == [("int_type", ("by_int", loc_key(key), "[key]"))]


@given(leaves_models(), st.sampled_from(["ints", "strs", "opts", "by_int"]))
def test_strict_rejects_plain_dict_field(m: Leaves, name: str) -> None:
    fields = field_maps(m)
    fields[name] = dict(fields[name].items())
    with pytest.raises(ValidationError) as exc:
        Leaves.model_validate(fields, strict=True)
    assert errors(exc) == [("is_instance_of", (name,))]
    assert Leaves.model_validate(fields) == m  # lax: the dict is fine


@given(nested_models(), str_keys, str_keys, NOT_INT)
def test_strict_rejects_nested_bad_value(m: Nested, k1: str, k2: str, bad: Any) -> None:
    fields = field_maps(m)
    fields["nested"] = m.nested.set(k1, m.nested.get(k1, Map()).set(k2, bad))
    with pytest.raises(ValidationError) as exc:
        Nested.model_validate(fields, strict=True)
    assert [loc for _, loc in errors(exc)] == [("nested", k1, k2)]


@given(nested_models(), str_keys)
def test_strict_rejects_nested_plain_dict(m: Nested, k1: str) -> None:
    fields = field_maps(m)
    inner = m.nested.get(k1, Map())
    nested_any: Map[str, Any] = m.nested
    fields["nested"] = nested_any.set(k1, dict(inner.items()))
    with pytest.raises(ValidationError) as exc:
        Nested.model_validate(fields, strict=True)
    assert errors(exc) == [("is_instance_of", ("nested", k1))]
    lax = Nested.model_validate(fields)
    assert lax == m.model_copy(update={"nested": m.nested.set(k1, inner)})
    assert isinstance(lax.nested[k1], Map)
