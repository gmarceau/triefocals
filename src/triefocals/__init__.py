"""pydash-style lenses and deep persistent updates for immutables.Map."""

from triefocals._api import PathLike, at, get, has, has_all, path, pop, set_, unset, update
from triefocals._collections import (
    count_by,
    from_pairs,
    group_by,
    group_by_with,
    invert,
    invert_by,
    key_by,
    map_keys,
    map_values,
    max_by,
    min_by,
    nest,
    order_by,
    partition,
    pick,
    pick_by,
    pluck,
    sort_by,
    to_pairs,
    uniq_by,
    zip_object,
    zip_object_deep,
)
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
    "count_by",
    "from_pairs",
    "get",
    "group_by",
    "group_by_with",
    "has",
    "has_all",
    "int_key_fallback",
    "invert",
    "invert_by",
    "key_by",
    "map_keys",
    "map_values",
    "max_by",
    "merge",
    "merge_with",
    "min_by",
    "nest",
    "omit",
    "omit_by",
    "order_by",
    "partition",
    "path",
    "pformat",
    "pick",
    "pick_by",
    "pluck",
    "pop",
    "pprint",
    "set_int_key_fallback",
    "set_",
    "sort_by",
    "to_pairs",
    "uniq_by",
    "unset",
    "update",
    "zip_object",
    "zip_object_deep",
]
