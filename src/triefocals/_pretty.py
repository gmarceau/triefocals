"""Pretty-printer for nested persistent data (V9): ``pformat`` / ``pprint``.

Skeleton (triefocals-4az.14.3): bodies raise ``NotImplementedError`` and are
filled in by triefocals-4az.14.5.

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
from typing import IO, Any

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
    """``obj`` formatted like ``pprint.pformat``, with ``Map`` printed as ``Map({...})``.

    The options mean what they mean in ``pprint.pformat`` (keyword-only here).
    ``sort_dicts`` sorts ``Map`` keys too, which is what makes the output stable:
    a ``Map``'s iteration order follows key hashes, and ``str`` hashes change per
    process. Keys that don't compare are ordered as stdlib ``pprint`` orders them.

    Round trip: ``eval(pformat(x), {'Map': Map}) == x`` (with ``from immutables
    import Map``) whenever every leaf's own ``repr`` evaluates back to an equal
    value (numbers, strings, bytes, ``None``, bools...) and ``depth`` is ``None``
    (a cut-off level prints as ``...``). Containers keep their kind: ``Map`` ->
    ``Map``, ``tuple`` -> ``tuple``, ``dict`` -> ``dict``, ``list`` -> ``list``. Other
    objects (dataclasses, namedtuples, sets) print as stdlib ``pprint`` prints them.
    """
    raise NotImplementedError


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
    """Write :func:`pformat` of ``obj`` and a newline to ``stream`` (default
    ``sys.stdout``), like ``pprint.pprint``."""
    raise NotImplementedError


class _PrettyPrinter(_pprint.PrettyPrinter):
    """A stdlib ``PrettyPrinter`` that also lays out ``immutables.Map``.

    ``Map`` gets the same treatment as ``dict`` (one ``key: value`` per line when
    wrapping, ``sort_dicts`` honoured) inside ``Map({`` ... ``})``, and a one-line
    ``Map({...})`` (``Map()`` when empty) when it fits. Everything else is the
    stdlib's behaviour.
    """

    def format(
        self, object: Any, context: dict[int, int], maxlevels: int, level: int
    ) -> tuple[str, bool, bool]:
        """The one-line form (stdlib ``PrettyPrinter.format`` contract), with ``Map``
        rendered as ``Map({...})`` at any depth, including inside other containers.
        A level cut by ``maxlevels`` prints ``Map({...})``. ``_repr.render_value``
        reuses it for ``Focus`` values."""
        raise NotImplementedError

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
        raise NotImplementedError
