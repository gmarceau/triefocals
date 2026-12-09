"""The int-key fallback switch: ``tf.set_int_key_fallback`` / ``tf.int_key_fallback``.

on (default): pydash parity, an absent string key is retried as ``int(key)`` and
writes go to the slot the read hit. off: exact keys, writes go to the parsed key.
"""

import asyncio
import threading
from collections.abc import Iterator
from typing import Any, NamedTuple

import pytest
from immutables import Map

import triefocals as tf
import triefocals.patch  # noqa: F401  (Map.*_path)
from triefocals import at
from triefocals._containers import int_key_fallback_enabled


class P(NamedTuple):
    x: int
    y: int


@pytest.fixture(autouse=True)
def _restore_default() -> Iterator[None]:
    yield
    tf.set_int_key_fallback(True)


def off() -> Any:
    return tf.int_key_fallback(False)


# --- default and switching ---------------------------------------------------


def test_default_is_on() -> None:
    assert int_key_fallback_enabled()
    assert tf.get(Map({7: "x"}), ["7"]) == "x"


def test_global_setter() -> None:
    tf.set_int_key_fallback(False)
    assert tf.get(Map({7: "x"}), ["7"], default=None) is None
    tf.set_int_key_fallback(True)
    assert tf.get(Map({7: "x"}), ["7"]) == "x"


def test_context_manager_nests_and_restores() -> None:
    m = Map({7: "x"})
    with off():
        assert not tf.has(m, ["7"])
        with tf.int_key_fallback(True):
            assert tf.has(m, ["7"])
        assert not tf.has(m, ["7"])
    assert tf.has(m, ["7"])


def test_context_manager_restores_on_exception() -> None:
    with pytest.raises(RuntimeError), off():
        raise RuntimeError
    assert int_key_fallback_enabled()


def test_override_beats_global_default() -> None:
    tf.set_int_key_fallback(False)
    with tf.int_key_fallback(True):
        assert tf.has(Map({7: "x"}), ["7"])
    assert not tf.has(Map({7: "x"}), ["7"])


# --- reads: get / has ----------------------------------------------------------


@pytest.mark.parametrize("obj", [Map({0: "x"}), {0: "x"}, ["x"], ("x",)])
def test_reads_by_mode(obj: object) -> None:
    assert tf.get(obj, ["0"]) == "x"
    assert tf.has(obj, "0")
    with off():
        assert tf.get(obj, ["0"], default="d") == "d"
        assert not tf.has(obj, "0")
        assert tf.get(obj, [0]) == "x"  # int keys/indexes are unaffected


def test_off_still_reads_the_string_key() -> None:
    with off():
        assert tf.get(Map({"0": "s", 0: "i"}), "0") == "s"
        assert tf.get(Map(a=Map({"7": 1})), "a.7") == 1


def test_off_keeps_the_other_pydash_rules() -> None:
    with off():
        assert tf.get(P(1, 2), "y") == 2  # getattr on a namedtuple
        assert tf.get(P(1, 2), [1]) == 2  # int index
        assert tf.get(P(1, 2), ["1"], default=None) is None  # no int fallback
        assert tf.get(["a", "b"], [-1]) == "b"
        assert tf.get(["a"], [5], default=None) is None
        with pytest.raises(KeyError):
            tf.get(P(1, 2), "__class__")  # restricted dunder
        assert tf.get(Map(a=[Map(b=1)]), "a[0].b") == 1


# --- writes: set_ / update / unset --------------------------------------------


@pytest.mark.parametrize("mk", [Map, dict])
def test_mapping_writes_by_mode(mk: Any) -> None:
    m = mk({7: "x"})
    declared = at[dict[Any, Any]] if mk is dict else at()  # a raw dict refuses removal (86.20)
    assert tf.set_(m, ["7"], 1) == mk({7: 1})
    assert tf.update(m, ["7"], lambda v: v * 2) == mk({7: "xx"})
    assert tf.unset(m, declared // ["7"]) == mk()
    with off():
        assert tf.set_(m, ["7"], 1) == mk({7: "x", "7": 1})
        assert tf.update(m, ["7"], lambda v: v + 1, default=0) == mk({7: "x", "7": 1})
        with pytest.raises(KeyError):
            tf.update(m, ["7"], lambda v: v)
        assert tf.unset(m, declared // ["7"]) is m


@pytest.mark.parametrize("seq", [["x", "y"], ("x", "y")])
def test_sequence_writes_by_mode(seq: Any) -> None:
    t = type(seq)
    declared = at[tuple[Any, ...]] if t is tuple else at()  # a raw tuple refuses removal (86.20)
    assert tf.set_(seq, "1", "Y") == t(["x", "Y"])
    assert tf.update(seq, "0", str.upper) == t(["X", "y"])
    assert tf.unset(seq, declared // "0") == t(["y"])
    with off():
        with pytest.raises(TypeError, match="not an int index"):
            tf.set_(seq, "1", "Y")
        with pytest.raises(TypeError):
            tf.update(seq, "0", str.upper, default="")
        assert tf.unset(seq, declared // "0") is seq
        assert tf.set_(seq, [1], "Y") == t(["x", "Y"])
        assert tf.unset(seq, declared // [0]) == t(["y"])


def test_nested_dotted_path_off() -> None:
    m = Map(a=Map({0: "x"}))
    assert tf.set_(m, "a.0", 1) == Map(a=Map({0: 1}))
    with off():
        assert tf.set_(m, "a.0", 1) == Map(a=Map({0: "x", "0": 1}))
        assert tf.set_(Map(a=("x",)), "a[0]", 1) == Map(a=(1,))


def test_lens_focus_and_patch_obey_the_switch() -> None:
    m: Map[Any, Any] = Map({7: "x"})
    with off():
        assert tf.get(m, at / "7", default=None) is None
        assert tf.get(m, at().key("7"), default=None) is None
        assert tf.set_(m, at // "7", 1) == Map({7: "x", "7": 1})
        assert at(m).key("7").set(1) == Map({7: "x", "7": 1})
        assert m.get_path(["7"], default=None) is None  # type: ignore[attr-defined]
    assert tf.get(m, at / "7") == "x"
    assert m.get_path(["7"]) == "x"  # type: ignore[attr-defined]


def test_merge_is_exact_in_both_modes() -> None:
    m = Map({7: "x"})
    assert tf.merge(m, Map({"7": 1})) == Map({7: "x", "7": 1})
    with off():
        assert tf.merge(m, Map({"7": 1})) == Map({7: "x", "7": 1})


# --- isolation ---------------------------------------------------------------


def test_override_is_thread_local() -> None:
    seen: list[bool] = []
    entered, release = threading.Event(), threading.Event()

    def worker() -> None:
        entered.wait()
        seen.append(tf.has(Map({7: "x"}), ["7"]))  # no override here: default on
        release.set()

    t = threading.Thread(target=worker)
    t.start()
    with off():
        entered.set()
        release.wait()
        assert not tf.has(Map({7: "x"}), ["7"])
    t.join()
    assert seen == [True]


def test_global_default_reaches_new_threads() -> None:
    tf.set_int_key_fallback(False)
    seen: list[bool] = []
    t = threading.Thread(target=lambda: seen.append(tf.has(Map({7: "x"}), ["7"])))
    t.start()
    t.join()
    assert seen == [False]


def test_override_is_task_local() -> None:
    async def probe(enabled: bool, gate: asyncio.Event, other: asyncio.Event) -> bool:
        with tf.int_key_fallback(enabled):
            gate.set()
            await other.wait()  # both tasks are now inside their blocks
            return tf.has(Map({7: "x"}), ["7"])

    async def main() -> list[bool]:
        a, b = asyncio.Event(), asyncio.Event()
        return list(await asyncio.gather(probe(True, a, b), probe(False, b, a)))

    assert asyncio.run(main()) == [True, False]
