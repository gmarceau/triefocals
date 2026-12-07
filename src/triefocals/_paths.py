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
* ``list``: one token per element, ``["a", 0, ("x", 1)]``; an ``int`` element is a
  sequence index, anything else is a key (so a tuple element is one tuple key).

A ``tuple`` is *not* a path: pydash treats ``("a", "b")`` as one key, and so do we.
"""


def parse(path: PathLike) -> tuple[Prop, ...]:
    """Split a raw path into ``Prop`` steps, one per pydash ``PathToken``.

    ``PathToken(key, default_factory)`` maps to ``Prop(key, seq=default_factory is list)``.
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
    return tuple(Prop(t.key, seq=t.default_factory is list) for t in to_path_tokens(path))
