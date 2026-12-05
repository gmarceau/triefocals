"""Smoke property: proves the generate-assert-shrink wiring works."""

from hypothesis import given
from hypothesis import strategies as st
from immutables import Map


@given(st.text(alphabet="ab01", max_size=4), st.integers(-9, 9))
def test_map_singleton_lookup(k: str, v: int) -> None:
    assert Map({k: v})[k] == v
