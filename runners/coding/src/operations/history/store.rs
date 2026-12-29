//! A visit has one value and one completion time. Form public transitions
//! only on a read. Removing a value invalidates the prefix through its
//! last visit. Generations prevent a suspended task from restoring old data.
use super::*;

/// Keep generated locals independent of names bound in the test.
fn module(g: &Goal, c: &Contract) -> String {
    let Contract {
        class,
        bound,
        reader,
        visible,
        active,
        from,
        to,
        time,
        label,
        event,
        ..
    } = c;
    let Goal {
        actor,
        limit,
        width,
        ..
    } = g;
    let repeat = if g.policy.retain_on_repeat {
        "        if target == current:\n            owner = self._owner\n"
    } else {
        ""
    };
    let validation = if g.policy.printable {
        format!("and owner.isprintable() and type(target) is str and 0 < len(target) <= {width}\n                 and target.isprintable() and target == target.strip()")
    } else {
        "and type(target) is str".to_owned()
    };
    format!(
        r#""""Bounded history of completed changes for the current owner."""

from collections import deque
from collections.abc import Callable
from time import time

{bound} = {limit}


class {class}:
    def __init__(self) -> None:
        self._visits: deque[tuple[str, float]] = deque(maxlen={bound} + 1)
        self._owner: str | None = None
        self._generation = 0

    def begin(self, current: str | None, target: str, owner: str | None) -> Callable[[], None]:
        """Hide the chain until this change completes. An interruption leaves it hidden."""
{repeat}        valid = (type(owner) is str and 0 < len(owner) <= {width} and owner == owner.strip()
                 {validation})
        if not valid or owner != self._owner or (self._visits and self._visits[-1][0] != current):
            self._visits.clear()
        self._owner = None
        self._generation += 1
        generation = self._generation

        def complete() -> None:
            if generation != self._generation or not valid:
                return
            if not self._visits or self._visits[-1][0] != target:
                self._visits.append((target, time()))
            self._owner = owner

        return complete

    def discard(self, value: str, current: str | None) -> None:
        """Keep only visits after the last occurrence of a removed item."""
        if value == current:
            self._generation += 1
            self._owner = None
            self._visits.clear()
            return
        for index, (item, _) in enumerate(reversed(self._visits)):
            if item == value:
                for _ in range(len(self._visits) - index):
                    self._visits.popleft()
                break

    def {reader}(
        self, *, {actor}: str | None, {visible}: set[str] | frozenset[str] | None,
        {active}: str | None,
    ) -> list[dict[str, str | float]]:
        """Return the newest visible changes up to the first gap."""
        if (type({actor}) is not str or {actor} != self._owner
                or type({visible}) not in (set, frozenset) or not self._visits
                or type({active}) is not str or {active} != self._visits[-1][0]):
            return []
        items = reversed(self._visits)
        later, stamp = next(items)
        out: list[dict[str, str | float]] = []
        for previous, entry in items:
            if previous not in {visible} or later not in {visible}:
                break
            out.append({{
                "{label}": "{event}",
                "{from}": previous,
                "{to}": later,
                "{time}": stamp,
            }})
            later, stamp = previous, entry
        return out
"#
    )
}

pub(super) fn bind(
    goal: &Goal,
    c: &Contract,
    header: &str,
    s: &Source<'_>,
    g: &mut Evidence,
    installed: bool,
) -> Result<Vec<Edit>> {
    let expected = format!("{header}{}", module(goal, c));
    let digest = sha(&expected);
    g.operands(&digest, None)?;
    if !installed {
        if !s.text.is_empty() {
            return Err("occupied history output".into());
        }
        return Ok(vec![Edit::insert(0, expected)]);
    }
    if s.text != expected {
        return Err("the history module is occupied or differs from the requested contract".into());
    }
    let holder = tail::owner(s, g, &c.class)?;
    for method in ["__init__", "begin", "discard", &c.reader] {
        tail::method(s, g, holder, method)?;
    }
    g.observe(
        "CodeVisitStore",
        &[
            ("type", &c.class),
            ("bound", &c.bound),
            ("ordering", "newest first"),
            ("continuity", "visible suffix"),
        ],
    )?;
    Ok(vec![])
}
