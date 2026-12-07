"""V9: ``pformat`` / ``pprint`` for nested Map/tuple/dict/list data, and the
one-line ``render_value`` built on the same printer."""

import io
import subprocess
import sys
import textwrap

import pytest
from immutables import Map

from triefocals import pformat, pprint
from triefocals._repr import render_value


class _BadRepr:
    def __repr__(self) -> str:
        raise ValueError("no repr")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Map(), "Map()"),
        (Map(a=1), "Map({'a': 1})"),
        (Map(a=Map(b=(None, Map(c=1)))), "Map({'a': Map({'b': (None, Map({'c': 1}))})})"),
        ((1,), "(1,)"),
        ((Map(a=1),), "(Map({'a': 1}),)"),
        ((), "()"),
        ({"k": Map()}, "{'k': Map()}"),
        ([Map(a=(1,)), {"d": [Map()]}], "[Map({'a': (1,)}), {'d': [Map()]}]"),
        (Map({1: "x"}), "Map({1: 'x'})"),
        (Map(b=1, a=2, c=3), "Map({'a': 2, 'b': 1, 'c': 3})"),  # sort_dicts sorts Map keys
        (Map({1: "i", "s": "s"}), "Map({1: 'i', 's': 's'})"),  # keys that don't compare
        (42, "42"),
    ],
)
def test_pformat_one_line(value: object, expected: str) -> None:
    assert pformat(value) == expected


def test_pformat_wraps_at_width() -> None:
    value = Map(a=Map(b=(None, Map(c=1))), z=[1, (2,), {"k": Map()}])
    assert pformat(value, width=20) == textwrap.dedent(
        """\
        Map({'a': Map({'b': (None,
                             Map({'c': 1}))}),
             'z': [1,
                   (2,),
                   {'k': Map()}]})"""
    )


def test_pformat_wraps_long_flat_map() -> None:
    value = Map({f"key{i:02}": i for i in range(12)})
    lines = pformat(value).splitlines()
    assert lines[0] == "Map({'key00': 0,"
    assert lines[1] == "     'key01': 1,"
    assert lines[-1] == "     'key11': 11})"
    assert all(len(line) <= 80 for line in lines)


def test_pformat_indent() -> None:
    assert pformat(Map(a=1, b=2), width=10, indent=4) == "Map({   'a': 1,\n        'b': 2})"


def test_pformat_depth() -> None:
    assert pformat(Map(a=Map(b=Map(c=1)), d=1), depth=1) == "Map({'a': Map({...}), 'd': 1})"


def test_pformat_sort_dicts_false_keeps_iteration_order() -> None:
    value = Map(b=1, a=2, c=3)
    expected = "Map({" + ", ".join(f"{k!r}: {v!r}" for k, v in value.items()) + "})"
    assert pformat(value, sort_dicts=False) == expected


def test_pformat_other_objects_as_stdlib() -> None:
    assert pformat({1, 2}) == "{1, 2}"
    assert pformat(Map(s=frozenset())) == "Map({'s': frozenset()})"


@pytest.mark.parametrize(
    "value",
    [
        Map(),
        Map(a=Map(b=(None, Map(c=1)))),
        (Map(a=1),),
        [Map(x=(1, 2.5, b"b")), {"d": Map({1: (True, None)})}],
        Map({f"key{i:02}": Map(v=(i,), w=[i, {"n": Map()}]) for i in range(10)}),
    ],
)
@pytest.mark.parametrize("width", [1, 20, 80])
def test_pformat_round_trips(value: object, width: int) -> None:
    text = pformat(value, width=width)
    result = eval(text, {"Map": Map})
    assert result == value
    assert type(result) is type(value)


def test_pprint_writes_with_newline() -> None:
    stream = io.StringIO()
    pprint(Map(a=(1,)), stream)
    assert stream.getvalue() == "Map({'a': (1,)})\n"


def test_pprint_default_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    pprint(Map(a=1, b=2), width=10)
    assert capsys.readouterr().out == "Map({'a': 1,\n     'b': 2})\n"


def test_map_repr_unchanged_after_import() -> None:
    code = "import triefocals; from immutables import Map; print(repr(Map(a=Map())))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out == "immutables.Map({'a': immutables.Map({})})\n"


@pytest.mark.parametrize(
    ("value", "max_chars", "expected"),
    [
        (Map(a=Map(b=(1, Map(c=2)))), 200, "Map({'a': Map({'b': (1, Map({'c': 2}))})})"),
        (Map(a=Map(b=(1, Map(c="x" * 60))), b=1), 40, "Map({'a': Map({'b': (...)}), 'b': 1})"),
        (Map(a=Map(b="x" * 60), b=1), 40, "Map({'a': Map({...}), 'b': 1})"),
        (Map({i: i for i in range(100)}), 20, "Map({0: 0, 1: 1, ..."),
        ("x" * 300, 10, "'xxxxxx..."),
        ([1, _BadRepr()], 200, "[1, <unrepresentable _BadRepr>]"),
        (_BadRepr(), 200, "<unrepresentable _BadRepr>"),
    ],
)
def test_render_value(value: object, max_chars: int, expected: str) -> None:
    result = render_value(value, max_chars=max_chars)
    assert result == expected
    assert len(result) <= max_chars
