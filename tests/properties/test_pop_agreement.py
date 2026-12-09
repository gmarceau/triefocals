"""``pop`` == ``(get, unset)`` over generated data (triefocals-4az.60).

``pop`` is one engine walk, but its contract is the two ops it combines: for every
container, path and spelling (raw token list, every raw string form, the lens method,
the free function on a lens, the bound ``Focus``),

* present focus: ``pop(s, p) == (get(s, p), unset(s, p))``, or the exception
  ``unset`` raises (an unremovable record field, a write into ``str``, the removal
  rule's refusals; those come first, present focus or not, default or not);
* missing focus (``get`` raises ``KeyError``): ``pop`` raises ``KeyError``, and with a
  default returns ``(default, s)`` with ``s`` itself;
* the empty path: ``TypeError``, as ``unset``.

Data and paths come from the PT-L6 strategies (``test_lens_path_equivalence.cases``).
"""

from typing import Any

from hypothesis import event, given
from hypothesis import strategies as st

from strategies.paths import Token, spellings
from test_focus_agreement import bound_focus
from test_lens_path_equivalence import DEFAULT, RAW_SPELLINGS, Outcome, cases, outcome, tag
from triefocals import Lens, get, pop, unset


def expected(s: Any, toks: list[Token], with_default: bool) -> Outcome:
    got = outcome(lambda: get(s, list(toks)))
    removed = outcome(lambda: unset(s, list(toks)))
    if got[0] == "raise" and got[1] != "KeyError":
        event(f"pop: get raises {got[1]}")
        return got
    if removed[0] == "raise":  # the removal rule is decided before the read, default or not
        event(f"pop: unset raises {removed[1]}")
        return removed
    if got == ("raise", "KeyError"):
        event("pop: missing")
        return ("ok", tag((DEFAULT, s))) if with_default else got
    event("pop: present")
    return ("ok", ("tuple", (got[1], removed[1])))


@given(st.data(), st.booleans())
def test_pop_is_get_then_unset(data: st.DataObject, with_default: bool) -> None:
    s, toks = data.draw(cases())
    want = expected(s, toks, with_default)
    sp = spellings(toks, s)
    lens = sp["lens"]
    assert isinstance(lens, Lens)
    extra = {"default": DEFAULT} if with_default else {}
    calls: dict[str, Any] = {
        "tokens": lambda: pop(s, list(toks), **extra),
        "lens method": lambda: lens.pop(s, **extra),
        "lens free": lambda: pop(s, lens, **extra),
        "focus": lambda: bound_focus(s, toks, slash=False).pop(**extra),
    }
    for name in RAW_SPELLINGS:
        if name in sp:
            raw = sp[name]
            calls[name] = lambda raw=raw: pop(s, raw, **extra)
    for name, call in calls.items():
        assert outcome(call) == want, name


@given(st.data())
def test_pop_missing_with_default_returns_the_root_itself(data: st.DataObject) -> None:
    s, toks = data.draw(cases())
    if outcome(lambda: get(s, list(toks)))[1] != "KeyError":
        return
    if outcome(lambda: unset(s, list(toks)))[0] == "raise":
        return  # refused by the removal rule: pop raises too (test above)
    value, root = pop(s, list(toks), default=DEFAULT)
    assert value is DEFAULT and root is s
