"""Sentinel values shared by the engine and the public API.

They are members of one enum so that they pickle, have a stable repr, and narrow
under mypy: inside ``if v is not MISSING: ...`` mypy knows ``v`` is no longer
``Missing``. Always compare them with ``is``; their truthiness means nothing.
"""

import enum
from typing import Final, Literal


class Sentinel(enum.Enum):
    """The three triefocals sentinels. Use the module-level aliases, not the members."""

    MISSING = enum.auto()
    NO_DEFAULT = enum.auto()
    DELETE = enum.auto()

    def __repr__(self) -> str:
        return self.name


MISSING: Final = Sentinel.MISSING
"""No value at this position (absent key, index past the end, or a missing/None
parent on reads). Internal: never returned by the public API, which turns it into
a default, ``None``, ``KeyError`` or "skip" depending on the op."""

NO_DEFAULT: Final = Sentinel.NO_DEFAULT
"""The caller passed no ``default=``. Distinct from ``None``, which is a real default."""

DELETE: Final = Sentinel.DELETE
"""Returned by a write-engine leaf to mean "remove this focus from its parent".
This is how ``unset`` runs through the same write engine as ``set``/``update``."""

type Missing = Literal[Sentinel.MISSING]
type NoDefault = Literal[Sentinel.NO_DEFAULT]
type Delete = Literal[Sentinel.DELETE]
