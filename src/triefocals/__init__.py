"""pydash-style lenses and deep persistent updates for immutables.Map."""

from triefocals._api import PathLike, at, get, has, has_all, path, pop, set_, unset, update
from triefocals._containers import int_key_fallback, set_int_key_fallback
from triefocals._focus import Focus
from triefocals._merge import merge, merge_with
from triefocals._omit import omit, omit_by
from triefocals._pretty import pformat, pprint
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
    "int_key_fallback",
    "merge",
    "merge_with",
    "omit",
    "omit_by",
    "path",
    "pformat",
    "pop",
    "pprint",
    "set_int_key_fallback",
    "set_",
    "unset",
    "update",
]
