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
        priority,
        labels,
        default,
        group,
        first,
        second,
        kind,
        category,
        status,
        pending,
        allowed,
        blocked,
    } = policy;
    let levels = labels
        .iter()
        .map(|s| format!("'{s}'"))
        .collect::<Vec<_>>()
        .join(", ");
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
    ranked = []
    for row in {rows}:
        if (type(row) is not dict
                or row.get('{kind}') != '{category}' or row.get('{status}') != '{pending}'
                or row.get('{allowed}') is not True or row.get('{blocked}') is not False):
            continue
        if any(type(row.get(key)) is not str or not row[key].strip()
               for key in ('{group}', '{first}', '{second}')):
            continue
        if row['{group}'] not in allowed:
            continue
        priority = row.get('{priority}')
        if priority is None:
            priority = '{default}'
        if type(priority) is not str or priority not in order:
            continue"#
            ),
        ),
        Stage(
            "order rows",
            &["all eligible rows"],
            format!(
                r#"        score = (order[priority], row['{group}'], row['{first}'], row['{second}'])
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
        result.append(dict(row))"#
            ),
        ),
        Stage(
            "apply limit",
            &["one per key", "validate inputs"],
            format!(
                r#"        if len(result) == {slots}:
            break
    return tuple(result)"#
            ),
        ),
    ]
}
