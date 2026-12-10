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
r"""The type of a raw path: a `str`, an `int`, or a `list`.

A *raw path* is a pydash path, and triefocals parses it with pydash's own parser.

- A `str`, such as `"a.b[0].c"`. A `.` separates keys, `[0]` is an index into a
  sequence, and `\.` is a dot inside a key.
- An `int`, such as `5`: a path of one step. It reads element `5` of a `list` or a
  `tuple`, or the int key `5` of a mapping, whichever `obj` is.
- A `list`, such as `["a", 0, ("x", 1)]`: one step per element. A dot is not split, so
  `["a.b"]` is the one key `"a.b"`. An `int` element is an index. Any other element is
  one key, as it is, with two exceptions that pydash makes: a string that is one
  bracketed integer, such as `"[0]"`, is read as the index `0`, and a backslash escape
  is undone, so the element `a\.b` is the key `a.b`.

A string segment made of digits, as in `"a.0"`, looks up the string key `"0"` first and
then falls back to the int key `0`, or to element `0` of a sequence. A write goes to the
slot the read found. [`set_int_key_fallback`][triefocals.set_int_key_fallback] turns the
fallback off.

In a raw path, `[3]` and a list element `3` are always indexes, so a missing level
created through one is a `tuple`. To create a `Map` with an int key, write
`at().key(3)`.

A `tuple` is left out on purpose: `("A", "B")` could mean the path `A.B` or the one key
`("A", "B")`, and mypy rejects it. Write `["A", "B"]` for the path, and
`at / ("A", "B")` or `[("A", "B")]` for the key.

Because a raw path is parsed, a key that comes from your data never goes into one: a
station named `"[0]"` would be read as an index. Write `at / k`, which takes any key as
it is.

Guide: [Raw paths and data keys](guide/02-paths.md#raw-paths-and-data-keys).
"""
# The grammar in full, for maintainers. It is what pydash.utilities.to_path_tokens
# splits.
#
# * str: "a.0" is the *string* key '0'; "a[0]" is the index 0. On reads the two
#   mostly agree, because pydash's base_get falls back from a string key to int: it
#   looks '0' up first and, only if that is absent, int('0'). A dict holding both
#   '0' and 0 answers with the '0' value. The fallback goes one way only: "a[0]"
#   looks up 0 and never tries '0'. Writes go to the slot the read hit
#   (_containers.resolve_key); pydash writes a second key '0' next to 0, and its
#   unset does nothing. A key that isn't there is written as parsed:
#   set_(Map(), "a.0", 1) creates Map(a=Map({'0': 1})) and "a[0]" creates
#   Map(a=(1,)). With the fallback off, set_(Map({7: 'x'}), "7", 1) adds a key '7';
#   this applies to every key, also those of lens / k and .key(k).
# * int: pydash parses it as a *key* token (dict default_factory), not an index.
#   That rarely matters: the token kind only decides what container a *missing*
#   parent becomes, and a one-segment path has no parent to create.
# * list: an int element is a sequence *index* token, and that includes bool:
#   [True] is the index token True. It still stores the key True on an existing
#   Map, but a missing parent built from it is a tuple. A string element that is
#   exactly one bracketed integer ("[0]", "[-1]", "[00]", "[-0]") becomes an int
#   index token (a documented pydash feature), so ["a", "[0]"], ["a", 0] and
#   "a[0]" give the same steps. Other elements with brackets stay literal keys:
#   "[+5]", "[0 ]", "[x]", "a[0]", "[0][1]". Backslash escapes are unescaped in
#   list elements too (two backslashes become one, then backslash-dot becomes a
#   dot), so the elements a-backslash-dot-b and a-backslash-backslash-dot-b both
#   give the key a.b; the literal key a-backslash-dot-b takes four backslashes as
#   a list element and three in the string form. Any other element (None, 3.5,
#   bytes, a tuple) is one key, verbatim: set_(Map(), [None], 1) == Map({None: 1}).
# * A negative bracket can't create anything: set_(Map(), "a[-1]", 1) raises
#   IndexError, because it indexes into a freshly built empty tuple. pydash raises
#   the same error.
# * At runtime the free functions still read a bare tuple as one key (pydash
#   parity); that is untyped and not part of the typed contract. lens // ("A", "B")
#   raises TypeError.
# * With m = Map({45: Map(t="x")}): get(m, "45.t") == "x" reaches the int key 45
#   only because there is no '45' key; set_(m, "45.t", 1) changes the int key 45;
#   set_(Map(), "45.t", 1) creates the *string* key '45'. When both exist, the
#   string key wins for reads and writes.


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
