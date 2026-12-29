//! Independent consumers of a common frontier. The graph places each
//! fragment after the checks and data it requires.
use super::*;

pub(super) fn steps(inputs: &Interface, rules: &Rules, policy: &Policy) -> Vec<Stage<'static>> {
    let Interface {
        ready,
        rank,
        heads,
        requirements,
        verified,
        slots,
        rows,
        ..
    } = inputs;
    let Rules {
        capacity, width, ..
    } = rules;
    let helper = inputs.helper();
    let Policy {
        labels,
        group,
        first,
        second,
        date,
        ..
    } = policy;
    let levels = labels
        .iter()
        .map(|s| format!("'{s}'"))
        .collect::<Vec<_>>()
        .join(", ");
    let checks = row_checks(inputs, policy);
    let tie = if date.is_some() {
        "deadline is None, deadline, "
    } else {
        ""
    };
    let append = if policy.originals { "row" } else { "dict(row)" };
    let result = if policy.originals {
        "result"
    } else {
        "tuple(result)"
    };
    vec![
        Stage(
            "validate inputs",
            &[],
            format!(
                r#"def {helper}({heads}, {requirements}, {verified}, {slots}):
    """Check the entire dependency graph before returning eligible keys."""
    if type({slots}) is not int or not 1 <= {slots} <= {capacity}:
        raise ValueError('{slots} must be an integer in 1..{capacity}.')
    if any(type(value) is not dict for value in ({heads}, {requirements}, {verified})):
        raise ValueError('Expected dictionaries for revisions, prerequisites and verifications.')
    if {heads}.keys() != {requirements}.keys() or not {verified}.keys() <= {heads}.keys():
        raise ValueError('Inconsistent dependency keys.')"#
            ),
        ),
        Stage(
            "match revisions",
            &["validate inputs"],
            format!(
                r#"    for key, pin in {heads}.items():
        if type(key) is not str or not key.strip() or key != key.strip():
            raise ValueError('Expected nonempty names without surrounding whitespace.')
        if type(pin) is not str or not re.fullmatch('[0-9a-f]{{{width}}}', pin):
            raise ValueError('Expected a lowercase hexadecimal revision of length {width}.')
        if key in {verified} and (type({verified}[key]) is not str or {verified}[key] != pin):
            raise ValueError('Verification does not match the pinned revision.')"#
            ),
        ),
        Stage(
            "verify prerequisites",
            &["match revisions"],
            format!(
                r#"    remaining = {{}}
    following = {{key: [] for key in {heads}}}
    for key, parents in {requirements}.items():
        if (type(parents) is not tuple
                or any(type(node) is not str or node not in {heads} for node in parents)
                or len(set(parents)) != len(parents)):
            raise ValueError('Expected a tuple of distinct known prerequisites.')
        if key in {verified} and any(node not in {verified} for node in parents):
            raise ValueError('A verification is missing a verified prerequisite.')
        remaining[key] = len(parents)
        for node in parents:
            following[node].append(key)"#
            ),
        ),
        Stage(
            "check cycles",
            &["verify prerequisites"],
            format!(
                r#"    frontier = [key for key in {heads} if not remaining[key]]
    visited = 0
    while frontier:
        key = frontier.pop()
        visited += 1
        for dependent in following[key]:
            remaining[dependent] -= 1
            if not remaining[dependent]:
                frontier.append(dependent)
    if visited != len({heads}):
        raise ValueError('Cyclic prerequisites.')"#
            ),
        ),
        Stage(
            "eligible keys",
            &["check cycles", "match revisions"],
            format!(
                r#"    return {{key for key, parents in {requirements}.items()
            if key not in {verified} and all(node in {verified} for node in parents)}}"#
            ),
        ),
        Stage(
            "lexical selection",
            &["eligible keys"],
            format!(
                r#"

def {ready}({heads}, {requirements}, {verified}, *, {slots}={capacity}):
    """Return unverified, ready names in lexical order, up to the requested limit."""
    allowed = {helper}({heads}, {requirements}, {verified}, {slots})
    return tuple(sorted(allowed)[:{slots}])"#
            ),
        ),
        Stage(
            "all eligible rows",
            &["eligible keys", "lexical selection"],
            format!(
                r#"

def {rank}({rows}, *, {heads}, {requirements}, {verified}, {slots}={capacity}):
    """Preview one eligible row per name. Rank the full frontier before truncating."""
    allowed = {helper}({heads}, {requirements}, {verified}, {slots})
    if type({rows}) not in (list, tuple):
        raise ValueError('Expected a list or tuple of rows.')
    order = {{name: index for index, name in enumerate(({levels}))}}
{checks}"#
            ),
        ),
        Stage(
            "order rows",
            &["all eligible rows"],
            format!(
                r#"        score = (order[priority], {tie}row['{group}'], row['{first}'], row['{second}'])
        ranked.append((score, row))
    ranked.sort(key=lambda entry: entry[0])"#
            ),
        ),
        Stage(
            "one per key",
            &["order rows"],
            format!(
                r#"    result = []
    chosen = set()
    for score, row in ranked:
        key = row['{group}']
        if key in chosen:
            continue
        chosen.add(key)
        result.append({append})"#
            ),
        ),
        Stage(
            "apply limit",
            &["one per key", "validate inputs"],
            format!(
                r#"        if len(result) == {slots}:
            break
    return {result}"#
            ),
        ),
    ]
}

/// Rejecting invalid input across an entire snapshot requires looking
/// at identities before filtering, including blocked or completed work.
fn row_checks(input: &Interface, p: &Policy) -> String {
    let Interface { rows, heads, .. } = input;
    let Policy {
        group,
        first,
        second,
        kind,
        category,
        status,
        pending,
        allowed,
        blocked,
        priority,
        default,
        ..
    } = p;
    let eligible = format!(
        r#"row.get('{kind}') != '{category}' or row.get('{status}') != '{pending}'
                or row.get('{allowed}') is not True or row.get('{blocked}') is not False"#
    );
    let valid = format!(
        r#"any(type(row.get(key)) is not str or not row[key].strip()
               for key in ('{group}', '{first}', '{second}'))"#
    );
    let label = format!(
        r#"        priority = row.get('{priority}')
        if priority is None:
            priority = '{default}'
        if type(priority) is not str or priority not in order:"#
    );
    let mut checks = if p.reject {
        format!(
            r#"    seen = set()
    ranked = []
    for row in {rows}:
        if type(row) is not dict or {valid}:
            raise ValueError('Expected a dictionary with a complete row identity.')
        identity = (row['{group}'], row['{first}'], row['{second}'])
        if row['{group}'] not in {heads} or identity in seen:
            raise ValueError('Unknown group or duplicate row identity.')
        seen.add(identity)
{label}
            raise ValueError('Unknown priority.')
        if ({eligible}):
            continue"#
        )
    } else {
        format!(
            r#"    ranked = []
    for row in {rows}:
        if (type(row) is not dict
                or {eligible}):
            continue
        if {valid}:
            continue
        if row['{group}'] not in allowed:
            continue
{label}
            continue"#
        )
    };
    if let Some(date) = &p.date {
        checks.insert_str(0, "    from datetime import date as _date\n");
        let validate = format!(
            r#"
        deadline = row.get('{date}')
        if deadline is not None and (type(deadline) is not str or len(deadline) != 10
                                     or _date.fromisoformat(deadline).isoformat() != deadline):
            raise ValueError('Expected a YYYY-MM-DD calendar date.')"#
        );
        if p.reject {
            checks.push_str(&validate);
        } else {
            checks.push_str("\n        try:");
            checks.push_str(&validate.replace('\n', "\n    "));
            checks.push_str("\n        except ValueError:\n            continue");
        }
    }
    if p.reject {
        checks.push_str(&format!(
            "\n        if row['{group}'] not in allowed:\n            continue"
        ));
    }
    checks
}
