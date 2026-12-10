# API reference

This page is generated from the docstrings in the source. For the same names
grouped by what you are doing, with a link to where the guide teaches each one,
see the [quick reference](reference.md).

Every name here is imported from `triefocals`, except the two that say
otherwise in their heading: `triefocals.testing` and `triefocals.patch`.

Some signatures mention `Traversal`. A traversal is a lens with many focuses;
it is planned, and nothing builds one yet. See
[Planned](reference.md#planned).

## Functions on paths

::: triefocals.get

::: triefocals.has

::: triefocals.has_all

::: triefocals.set_

::: triefocals.update

::: triefocals.unset

::: triefocals.pop

## Merge and omit

::: triefocals.merge

::: triefocals.merge_with

::: triefocals.omit

::: triefocals.omit_by

## Raw paths

::: triefocals.PathLike

::: triefocals.set_int_key_fallback

::: triefocals.int_key_fallback

## Lenses

::: triefocals._api._At
    options:
      heading: at
      toc_label: at

::: triefocals.path

::: triefocals.Lens

::: triefocals.FieldRecordError

## A lens with its value attached

::: triefocals.Focus

## Printing

::: triefocals.pformat

::: triefocals.pprint

## `triefocals.testing`

::: triefocals.testing
    options:
      show_root_heading: false
      show_root_toc_entry: false

## `triefocals.patch`

::: triefocals.patch
    options:
      show_root_heading: false
      show_root_toc_entry: false
      members:
        - get_path
        - has_path
        - set_path
        - update_path
        - unset_path
