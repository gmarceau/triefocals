"""pydash-style lenses and deep persistent updates for immutables.Map."""

from triefocals._api import PathLike, at, get, has, has_all, path, set_, unset, update
from triefocals._focus import Focus
from triefocals._merge import merge, merge_with
from triefocals._optics import Lens
from triefocals._pydantic import install_map_schema
from triefocals._record import FieldRecordError

install_map_schema()  # immutables.Map[K, V] becomes a pydantic type (CPython only, process-wide)

__all__ = [
    "FieldRecordError",
    "Focus",
    "Lens",
    "PathLike",
    "at",
    "get",
    "has",
    "has_all",
    "merge",
    "merge_with",
    "path",
    "set_",
    "unset",
    "update",
]
