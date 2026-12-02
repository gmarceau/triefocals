"""V3 skeleton: static types of the pydantic helpers (as_adapter, the Map schema hook).

The typing checks live in a never-called function: mypy checks them, pytest
never executes them (the bodies still raise NotImplementedError). Negative checks
rely on ``warn_unused_ignores`` (on under ``strict``).
"""

from typing import Any, assert_type

from immutables import Map
from pydantic import GetCoreSchemaHandler, TypeAdapter
from pydantic_core import CoreSchema

from triefocals import _pydantic
from triefocals._pydantic import as_adapter, install_map_schema, map_core_schema


def _typing_checks(handler: GetCoreSchemaHandler) -> None:  # pragma: no cover - mypy only
    assert_type(as_adapter(int), TypeAdapter[int])
    assert_type(as_adapter(Map), TypeAdapter[Map[Any, Any]])
    assert_type(as_adapter(TypeAdapter(int | None)), TypeAdapter[int | None])
    ta: TypeAdapter[Map[str, int]] = TypeAdapter(Map[str, int])
    assert_type(as_adapter(ta), TypeAdapter[Map[str, int]])
    assert_type(as_adapter(int).validate_python(1, strict=True), int)

    assert_type(map_core_schema(Map, Map[str, int], handler), CoreSchema)
    assert_type(install_map_schema(), None)

    # negatives
    as_adapter(int | None)  # type: ignore[arg-type]  # unions: wrap in TypeAdapter
    as_adapter("int")  # type: ignore[call-overload]  # no string forward refs
    as_adapter()  # type: ignore[call-overload]
    map_core_schema(Map, Map)  # type: ignore[call-arg]


def test_pydantic_exports() -> None:
    assert set(_pydantic.__all__) == {"SCHEMA_HOOK", "as_adapter", "install_map_schema", "map_core_schema"}
    assert _pydantic.SCHEMA_HOOK == "__get_pydantic_core_schema__"
