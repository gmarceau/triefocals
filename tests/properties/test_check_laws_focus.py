"""PT-C3: ``check_laws`` on ``at``-built and ``Focus``-built lenses (triefocals-5l3.12).

``test_check_laws`` already covers ``at() // list`` and ``at().path(...)`` chains, and
``Focus.lens`` is a plain ``Lens``. This file adds only what is new:

* ``at[T]`` roots: ``at[T] / k / ...`` (and ``(at(s) / k / ...).lens``, whose root is
  ``type(s)``) pass ``check_laws`` for every ``T`` in a small set of type forms;
* ``int`` Map keys: every path holds at least one ``int`` key (never through the
  int-key fallback: ``"0"`` is not a generated key);
* a ``Lens.of`` step composed by ``/`` at any position of the chain (mid-chain
  included), the step mimicking ``.key(k)`` (``test_at_forms.of_key``).

A ``str`` key steps with ``/ k`` and an ``int`` key with the hinted ``.key(k)``
(:func:`step`): ``/`` with an int key can't tell a ``Map[int, V]`` from a tuple, so
without a form it refuses to create a missing parent (sound-creation.md Q1).

Data is ``test_at_forms``' Map trees with ``str`` and ``int`` keys, and ``/ k`` only
ever steps from a Map (or ``None``/missing) focus: ``/`` on tuple or record foci is
undecided (triefocals-4az.51). ``a`` and ``b`` are leaves distinct from each other
and from a present focus, as ``check_laws`` asks.
"""

from typing import Any

from hypothesis import assume, event, given
from hypothesis import strategies as st
from immutables import Map

from test_at_forms import KEYS, LEAVES, MAPS, Generic, Key, map_paths, node_at, of_key
from triefocals import Focus, Lens, at
from triefocals.testing import check_laws

# Plain (Map[str, int]) is left out: the drawn trees nest Maps where it declares int,
# and data that lies about its type makes typed creation refuse (triefocals-4az.76).
ROOTS: tuple[Any, ...] = (Any, Map, Map[str, Any], Map[Key, Any], Generic, Generic[int])
FOCUS_VALUES: st.SearchStrategy[Any] = st.one_of(
    st.integers(-20, 20), st.none(), st.dictionaries(KEYS, LEAVES, max_size=2).map(Map)
)
PAIRS: st.SearchStrategy[list[Any]] = st.lists(FOCUS_VALUES, min_size=2, max_size=2, unique_by=repr).filter(
    lambda ab: ab[0] != ab[1]
)


def step(x: Any, k: Key) -> Any:
    """``x / k`` for a ``str`` key, ``x.key(k)`` for an ``int`` Map key (Q1)."""
    return x.key(k) if isinstance(k, int) else x / k


@st.composite
def present_prefix(draw: st.DrawFn, s: Any, nonempty: bool) -> list[Key]:
    """A path of keys present along ``s`` ending on a Map node (``[]`` only when
    ``nonempty`` is false, or when ``s`` has no Map child)."""
    out: list[Key] = []
    node: object = s
    while (nonempty and not out) or draw(st.booleans()):
        assert isinstance(node, Map)
        maps = sorted((k for k, v in node.items() if isinstance(v, Map)), key=repr)
        if not maps:
            break
        k = draw(st.sampled_from(maps))
        out.append(k)
        node = node[k]
    return out


def present(s: Any, keys: list[Key]) -> bool:
    """Every key of ``keys`` exists along ``s`` (the focus is present)."""
    node: object = s
    for k in keys:
        if not (isinstance(node, Map) and k in node):
            return False
        node = node[k]
    return True


def run_check_laws(lens: Lens[Any, Any], s: Any, keys: list[Key], a: Any, b: Any) -> None:
    has = present(s, keys)
    assert lens.has(s) == has
    assert a != b
    if has:
        cur = lens.get(s)
        assert cur is node_at(s, keys)  # the lens focuses the drawn path
        assume(a != cur and b != cur)
    event("focus present" if has else "focus absent")
    check_laws(lens, s, a, b)


@given(st.data(), st.sampled_from(ROOTS), st.booleans(), PAIRS)
def test_check_laws_on_typed_roots(data: st.DataObject, t: Any, via_focus: bool, ab: list[Any]) -> None:
    """``at[T] / k ...`` or the ``.lens`` of ``at(s) / k ...`` (root ``type(s)``)."""
    s = data.draw(MAPS, label="s")
    keys = data.draw(map_paths(s), label="keys")
    if via_focus:
        f: Focus[Any, Any] = at(s)
        for k in keys:
            f = step(f, k)
        assert f.obj is s
        lens = f.lens
        assert lens.root is Map
    else:
        lens = at[t]
        for k in keys:
            lens = step(lens, k)
        assert lens.root is t
    run_check_laws(lens, s, keys, *ab)


@given(st.data(), PAIRS)
def test_check_laws_on_int_map_keys(data: st.DataObject, ab: list[Any]) -> None:
    s = data.draw(MAPS, label="s")
    keys = data.draw(map_paths(s), label="keys")
    if not any(isinstance(k, int) for k in keys):
        # add an int step where / is allowed (a Map or None focus), then go on
        below = node_at(s, keys)
        assume(below is None or isinstance(below, Map))
        i: Key = data.draw(st.sampled_from([0, 1]), label="int key")
        keys = [*keys, i, *data.draw(map_paths(node_at(below, [i])), label="rest")]
    lens = at()
    for k in keys:
        lens = step(lens, k)
    chain = at()
    for k in keys:
        chain = chain.key(k)
    assert lens == chain
    run_check_laws(lens, s, keys, *ab)


@given(st.data(), st.booleans(), PAIRS)
def test_check_laws_with_lens_of_step_by_slash(data: st.DataObject, via_focus: bool, ab: list[Any]) -> None:
    """A ``Lens.of`` step (mimicking ``.key(k)``) composed by ``/`` at position ``i``.

    A ``Lens.of`` step can't create its own source, so the node it reads must be a
    present Map; below it (``i`` not last) its key must be present too, so writes
    can descend through it.
    """
    where = data.draw(st.sampled_from(["first", "mid", "last"]), label="where")
    event(f"Lens.of {where}")
    s = data.draw(MAPS, label="s")
    prefix = [] if where == "first" else data.draw(present_prefix(s, where == "mid"), label="prefix")
    assume(prefix or where != "mid")
    node = node_at(s, prefix)
    assert isinstance(node, Map)
    if where == "last":
        rest = [data.draw(KEYS, label="of key")]  # focus present or absent
    else:
        # the Lens.of key is present (Map or None below it), with >= 1 step after it
        ks = sorted((k for k, v in node.items() if isinstance(v, Map | None)), key=repr)
        assume(ks)
        k = data.draw(st.sampled_from(ks), label="of key")
        k2 = data.draw(KEYS, label="next key")  # node[k] is a Map or None: / k2 is allowed
        rest = [k, k2, *data.draw(map_paths(node_at(node[k], [k2])), label="rest")]
    i = len(prefix)
    keys = [*prefix, *rest]
    of = of_key(keys[i])
    if via_focus:
        f: Focus[Any, Any] = at(s)
        for k in keys[:i]:
            f = step(f, k)
        f = f / of
        for k in keys[i + 1 :]:
            f = step(f, k)
        lens = f.lens
    else:
        lens = at()
        for k in keys[:i]:
            lens = step(lens, k)
        lens = lens / of
        for k in keys[i + 1 :]:
            lens = step(lens, k)
    run_check_laws(lens, s, keys, *ab)
