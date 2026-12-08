"""Raw pydash paths -> steps.

The only module that imports ``pydash.utilities``. Raw paths (strings, ints and
lists) are parsed with pydash's ``to_path_tokens`` into ``Prop`` steps and then run
through the same engine as lenses; there is no second code path.
"""

import functools
from typing import Any

from pydash.utilities import to_path_tokens

from triefocals._steps import Prop

type PathLike = str | int | list[Any]
"""A raw pydash path, exactly what ``pydash.utilities.to_path_tokens`` splits:

* ``str``: ``"a.b[0].c"``. ``.`` separates keys, ``[i]`` is a sequence index,
  ``\\.`` escapes a dot. ``"a.0"`` is the *string* key ``'0'``; ``"a[0]"`` is the
  index ``0``. On reads the two mostly agree, because pydash's ``base_get`` falls
  back from a string key to ``int``: it looks ``'0'`` up first and, only if that is
  absent, ``int('0')``. So ``"a.0"`` also reads the int key ``0`` of a dict/Map
  and element ``0`` of a list/tuple, and a dict holding both ``'0'`` and ``0``
  answers with the ``'0'`` value. The fallback goes one way only: ``"a[0]"`` looks
  up ``0`` and never tries ``'0'``. Writes go to the slot the read hit
  (``_containers.resolve_key``), so ``set_``/``update``/``unset`` on ``"a.0"`` change
  an existing int key ``0``. pydash differs here: it writes a second key
  ``'0'`` next to ``0``, and its ``unset`` does nothing. A key that isn't there is
  written as parsed: ``set_(Map(), "a.0", 1)`` creates ``Map(a=Map({'0': 1}))`` and
  ``"a[0]"`` creates ``Map(a=(1,))``.

  That fallback is a switch, on by default (pydash/lodash parity). Turn it off
  with ``tf.set_int_key_fallback(False)`` (process-wide) or ``with
  tf.int_key_fallback(False): ...`` (scoped, per thread / asyncio task) for
  discipline: a string key then looks up only that string key, so ``"7"`` never
  reaches int key ``7`` and ``"a.0"`` never reaches element ``0`` (spell it
  ``"a[0]"``). Writes go to the parsed key: ``set_(Map({7: 'x'}), "7", 1)`` adds a
  key ``'7'``, and writing ``"a.0"`` into an existing list/tuple raises
  ``TypeError``. This applies to every key, also those of ``lens / k`` and
  ``.key(k)``.
* ``int``: a one-segment path, ``5``. pydash parses it as a *key* token (dict
  ``default_factory``), not an index. That rarely matters: the token kind only
  decides what container a *missing* parent becomes, and a one-segment path has
  no parent to create. So ``5`` reads and writes element ``5`` of a list/tuple
  or the int key ``5`` of a dict/Map, whichever ``obj`` is.
* ``list``: one token per element, ``["a", 0, ("x", 1)]``. Dots are never split
  in a list element, so ``["a.b"]`` is the one key ``'a.b'``. Elements are taken
  verbatim except for three pydash rules:

  - An ``int`` element is a sequence *index* token, and that includes ``bool``:
    ``[True]`` is the index token ``True``. It still stores the key ``True`` on an
    existing Map, but a missing parent built from it is a tuple.
  - A string element that is exactly one bracketed integer (``"[0]"``, ``"[-1]"``,
    ``"[00]"``, ``"[-0]"``) becomes an int index token. This is a documented
    pydash feature, so ``["a", "[0]"]``, ``["a", 0]`` and ``"a[0]"`` give the same
    steps. Other elements with brackets stay literal keys: ``"[+5]"``, ``"[0 ]"``,
    ``"[x]"``, ``"a[0]"``, ``"[0][1]"``.
  - Backslash escapes are unescaped in list elements too (``\\\\`` becomes
    ``\\``, then ``\\.`` becomes ``.``). The elements ``a\\.b`` (one
    backslash) and ``a\\\\.b`` (two backslashes) both give the key ``a.b``.
    The literal key ``a\\.b`` takes four backslashes as a list element and
    three in the string form.

  Any other element (``None``, ``3.5``, ``bytes``, a tuple) is one key, verbatim:
  ``set_(Map(), [None], 1) == Map({None: 1})``.

  A negative bracket can't create anything: ``set_(Map(), "a[-1]", 1)`` raises
  ``IndexError``, because it indexes into a freshly built empty tuple. pydash
  raises the same error.

* A bare ``tuple`` is *not* a ``PathLike``, on purpose. A raw-path argument has
  to be guessed at, and ``("A", "B")`` is ambiguous: the path ``"A.B"`` or the
  single key ``("A", "B")``. So the static type leaves tuples out and mypy rejects
  ``set_(m, ("A", "B"), 1)``. Spell the path ``["A", "B"]`` and the key
  ``lens / ("A", "B")`` or ``[("A", "B")]`` (a list path whose one token is the
  tuple). ``/`` takes exactly one key, never a path, so it has nothing to guess
  and a tuple there is a key. ``lens // ("A", "B")`` raises ``TypeError``,
  because ``//`` takes only ``str``/``int``/``list``. At runtime the free
  functions still read a bare tuple as one key (pydash parity: pydash treats it
  as one token); that is untyped and not part of the typed contract.

The ``int(key)`` fallback in full, with ``m = Map({45: Map(t="x")})``. A read goes
one way: ``get(m, "45.t") == "x"`` reaches the int key ``45`` only because there
is no ``'45'`` key. A write goes to the slot the read hit, so ``set_(m, "45.t", 1)``
changes the int key ``45``. A missing slot is written as parsed:
``set_(Map(), "45.t", 1)`` creates the *string* key ``'45'``. So the same path
string can address two different keys, depending on the data it runs on. When
both ``'45'`` and ``45`` exist, the string key wins for reads and writes.

Data keys: build the lens with ``.key(k)``, and never put a data key inside a raw
path string. Bracketed integers, backslashes, dots and int Map keys all get
reinterpreted by the grammar above. A station named ``"[0]"`` written via
``["[0]", "checkins"]`` lands on the int key ``0``, a second branch, and reads
back the same way, so a round-trip test won't catch it. The exact spellings are:

* ``.key(k)`` (or ``lens / k``) takes *any* hashable key literally: ``"[0]"``,
  ``a\\.b``, ``("A", "B")``, ``"St. Pancras"``. It is also the only way to spell an
  int Map key whose Map doesn't exist yet: ``set_(Map(), ["a", 3], 1)`` creates
  ``a`` as a tuple, ``at().key("a").key(3)`` creates ``Map({3: 1})``.
* ``.index(i)`` is a sequence index.
* ``.attr(name)`` is an attribute of a record (``.field`` on typed records).
* In a raw list path, a tuple element ``[t]`` is one tuple key.
"""


def parse(path: PathLike) -> tuple[Prop, ...]:
    """Split a raw path into ``Prop`` steps, one per pydash ``PathToken``.

    ``PathToken(key, default_factory)`` maps to ``Prop(key, seq=default_factory is list,
    raw=True)``: raw tokens create by pydash rules and pad (``Prop.raw``).
    String paths are parsed through an LRU cache (paths are usually literals reused
    in a loop); list and int paths are parsed every time (lists aren't hashable).

    Integer Map keys: pydash paths cannot spell an int *dict key* — ``[3]`` and a
    list element ``3`` are always sequence indexes — so a missing parent created via
    such a path becomes a tuple. Reads are unaffected (they dispatch on the runtime
    container). With lenses (V4), ``.key(3)`` spells an int Map key.
    """
    if isinstance(path, str):
        return _parse_str(path)
    return _tokens(path)


@functools.lru_cache(maxsize=1024)
def _parse_str(path: str) -> tuple[Prop, ...]:
    """Cached string branch of :func:`parse`."""
    return _tokens(path)


def _tokens(path: object) -> tuple[Prop, ...]:
    return tuple(Prop(t.key, seq=t.default_factory is list, raw=True) for t in to_path_tokens(path))
