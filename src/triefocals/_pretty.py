"""Pretty-printer for nested persistent data (V9): ``pformat`` / ``pprint``.

Writes build ``immutables.Map`` and ``tuple`` containers, and the default repr of
deep data is one long line
(``immutables.Map({'a': immutables.Map({'b': (None, immutables.Map({'c': 1}))})})``).
These functions print it the way ``pprint`` prints ``dict``/``list`` data: ``Map``
compactly as ``Map({...})`` (``Map()`` when empty), wrapped and indented when a
line exceeds ``width``, nested at any depth and mixed with ``tuple``, ``dict``,
``list`` and scalars. A one-element tuple prints ``(x,)``.

Nothing global changes: ``Map.__repr__`` is untouched, and there is no hook to
make ``Map`` print this way (V9 review, Q1): call :func:`pformat` / :func:`pprint`.
The one-line form (:meth:`_PrettyPrinter.format`) is also what ``Focus`` prints
its value with (``_repr.render_value``). The implementation reuses stdlib ``pprint`` (:class:`_PrettyPrinter`, a
``pprint.PrettyPrinter`` that knows ``Map``) rather than a layout engine of its
own.
"""

from __future__ import annotations

import pprint as _pprint
from collections.abc import Callable, Iterable
from typing import IO, Any, ClassVar

from immutables import Map

__all__ = ["pformat", "pprint"]


def pformat(
    obj: object,
    *,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    compact: bool = False,
    sort_dicts: bool = True,
) -> str:
    """Format nested data like `pprint.pformat`, with `Map` shown as `Map({...})`.

    The default repr of a deep `Map` is one long line of `immutables.Map(...)`.
    `pformat` lays it out the way the standard library lays out a `dict`: on one line
    when it fits, wrapped and indented when it does not. A `tuple`, a `dict`, a `list`,
    and any other value inside are printed as `pprint` prints them.

    With `from immutables import Map` in scope, the output evaluates back to an equal
    value, as long as every value inside has a repr that does.

    Guide: [Printing nested data: `pformat` and
    `pprint`](guide/06-debugging.md#printing-nested-data-pformat-and-pprint).

    Args:
        obj: The value to format.
        indent: As in `pprint.pformat`.
        width: As in `pprint.pformat`: the line length to wrap at.
        depth: As in `pprint.pformat`: a level deeper than this prints as `...`.
        compact: As in `pprint.pformat`.
        sort_dicts: Sort the keys of each `dict`, and of each `Map` too. Leave it on for
            output that is the same from run to run: a `Map` iterates in the order of
            its key hashes, and the hash of a `str` changes with each process.

    Returns:
        The formatted text.

    Example:
        ```python
        from immutables import Map

        from triefocals import pformat

        m = Map(a=Map(b=(1, 2)), c=None)
        assert pformat(m) == "Map({'a': Map({'b': (1, 2)}), 'c': None})"
        assert pformat(m, width=20).splitlines() == [
            "Map({'a': Map({'b': (1,",
            "                     2)}),",
            "     'c': None})",
        ]
        ```
    """
    return _PrettyPrinter(
        indent=indent, width=width, depth=depth, compact=compact, sort_dicts=sort_dicts
    ).pformat(obj)


def pprint(
    obj: object,
    stream: IO[str] | None = None,
    *,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    compact: bool = False,
    sort_dicts: bool = True,
) -> None:
    """Print nested data like `pprint.pprint`, with `Map` shown as `Map({...})`.

    Writes [`pformat(obj)`][triefocals.pformat] and a newline.

    Guide: [Printing nested data: `pformat` and
    `pprint`](guide/06-debugging.md#printing-nested-data-pformat-and-pprint).

    Args:
        obj: The value to print.
        stream: Where to write. The default is `sys.stdout`.
        indent: As in [`pformat`][triefocals.pformat].
        width: As in [`pformat`][triefocals.pformat].
        depth: As in [`pformat`][triefocals.pformat].
        compact: As in [`pformat`][triefocals.pformat].
        sort_dicts: As in [`pformat`][triefocals.pformat].
    """
    _PrettyPrinter(
        stream=stream, indent=indent, width=width, depth=depth, compact=compact, sort_dicts=sort_dicts
    ).pprint(obj)


class _PrettyPrinter(_pprint.PrettyPrinter):
    """A stdlib ``PrettyPrinter`` that also lays out ``immutables.Map``.

    ``Map`` gets the same treatment as ``dict`` (one ``key: value`` per line when
    wrapping, ``sort_dicts`` honoured) inside ``Map({`` ... ``})``, and a one-line
    ``Map({...})`` (``Map()`` when empty) when it fits. Everything else is the
    stdlib's behaviour.
    """

    _dispatch: ClassVar[dict[Callable[..., str], Callable[..., None]]]

    def __init__(
        self,
        indent: int = 1,
        width: int = 80,
        depth: int | None = None,
        stream: IO[str] | None = None,
        *,
        compact: bool = False,
        sort_dicts: bool = True,
        safe: bool = False,
    ) -> None:
        super().__init__(
            indent=indent, width=width, depth=depth, stream=stream, compact=compact, sort_dicts=sort_dicts
        )
        self._indent = indent
        self._sort_maps = sort_dicts
        self._safe = safe

    def format(
        self, object: Any, context: dict[int, int], maxlevels: int, level: int
    ) -> tuple[str, bool, bool]:
        """The one-line form (stdlib ``PrettyPrinter.format`` contract), with ``Map``
        rendered as ``Map({...})`` at any depth, including inside other containers.
        A level cut by ``maxlevels`` prints ``Map({...})``. ``_repr.render_value``
        reuses it for ``Focus`` values.

        With ``safe=True`` (``render_value``), a leaf whose ``repr`` raises prints as
        ``<unrepresentable TYPE>`` instead of raising."""
        if not self._safe:
            return self._format_one(object, context, maxlevels, level)
        try:
            return self._format_one(object, context, maxlevels, level)
        except Exception:
            return f"<unrepresentable {type(object).__name__}>", False, False

    def _format_one(
        self, object: Any, context: dict[int, int], maxlevels: int, level: int
    ) -> tuple[str, bool, bool]:
        if not _is_plain_map(object):
            return super().format(object, context, maxlevels, level)
        if not object:
            return "Map()", True, False
        objid = id(object)
        if maxlevels and level >= maxlevels:
            return "Map({...})", False, objid in context
        if objid in context:  # pragma: no cover - a Map can't contain itself
            return _pprint.saferepr(object), False, True
        context[objid] = 1
        readable, recursive = True, False
        components = []
        for k, v in self._map_items(object):
            krepr, kreadable, krecur = self.format(k, context, maxlevels, level + 1)
            vrepr, vreadable, vrecur = self.format(v, context, maxlevels, level + 1)
            components.append(f"{krepr}: {vrepr}")
            readable = readable and kreadable and vreadable
            recursive = recursive or krecur or vrecur
        del context[objid]
        return "Map({" + ", ".join(components) + "})", readable, recursive

    def _pprint_map(
        self,
        object: Any,
        stream: IO[str],
        indent: int,
        allowance: int,
        context: dict[int, int],
        level: int,
    ) -> None:
        """The wrapped form of a ``Map`` that doesn't fit on one line (the stdlib's
        per-type ``_dispatch`` hook, as ``_pprint_dict`` is for ``dict``)."""
        write = stream.write
        if not object:  # reached only when even "Map()" overflows a narrow width
            write("Map()")
            return
        write("Map({")
        if self._indent > 1:
            write((self._indent - 1) * " ")
        # "Map({" is 4 columns wider than "{"; "})" closes 1 wider than "}".
        self._format_dict_items(self._map_items(object), stream, indent + 4, allowance + 2, context, level)
        write("})")

    def _map_items(self, m: Map[Any, Any]) -> list[tuple[object, object]]:
        items: Iterable[tuple[object, object]] = m.items()
        if self._sort_maps:
            return sorted(items, key=lambda kv: (_SafeKey(kv[0]), _SafeKey(kv[1])))
        return list(items)


_PrettyPrinter._dispatch = {
    **getattr(_pprint.PrettyPrinter, "_dispatch"),
    Map.__repr__: _PrettyPrinter._pprint_map,
}


def _is_plain_map(obj: object) -> bool:
    """A ``Map`` (or subclass) still using ``Map``'s own ``repr``."""
    return isinstance(obj, Map) and type(obj).__repr__ is Map.__repr__


class _SafeKey:
    """Sort key for keys that may not compare (stdlib ``pprint._safe_key``):
    falls back to ``(type name, id)``."""

    __slots__ = ("obj",)

    def __init__(self, obj: object) -> None:
        self.obj = obj

    def __lt__(self, other: _SafeKey) -> bool:
        try:
            return bool(self.obj < other.obj)  # type: ignore[operator]
        except TypeError:
            return (str(type(self.obj)), id(self.obj)) < (str(type(other.obj)), id(other.obj))
