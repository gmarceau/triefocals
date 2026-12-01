import importlib

import pytest

MODULES = [
    "triefocals",
    "triefocals._sentinel",
    "triefocals._typedict",
    "triefocals._containers",
    "triefocals._paths",
    "triefocals._steps",
    "triefocals._engine",
    "triefocals._record",
    "triefocals._pydantic",
    "triefocals._repr",
    "triefocals._optics",
    "triefocals._api",
    "triefocals.patch",
    "triefocals.testing",
]


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name: str) -> None:
    importlib.import_module(name)
