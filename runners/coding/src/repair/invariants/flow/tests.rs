use super::*;

fn proposals(text: &str) -> Vec<String> {
    let src = Source::snapshot("subject.py", text).unwrap();
    [
        "expression_statement",
        "if_statement",
        "raise_statement",
        "for_statement",
        "while_statement",
        "return_statement",
    ]
    .into_iter()
    .flat_map(|k| nodes(src.root(), k))
    .filter_map(|stmt| derive(&src, stmt))
    .map(|rule| src.rewrite(rule.edits).unwrap())
    .collect()
}

const ADVANCE: &str =
    "def repeat(fn, item):\n    while True:\n        yield item\n        item = fn(item)\n";

#[test]
fn protect_only_the_advance() {
    let result = proposals(ADVANCE);
    assert_eq!(
        result,
        [ADVANCE.replace(
            "item = fn(item)",
            "try:\n            item = fn(item)\n        except StopIteration:\n            break"
        )]
    );
    for bad in [
        ADVANCE.replace("fn(item)", "fn(convert(item))"),
        ADVANCE.replace("yield item", "yield fn(item)"),
        ADVANCE.replace("item = fn", "item: int = fn"),
        ADVANCE.replace("True", "flag"),
        ADVANCE.replace("item = fn(item)", "item = fn(item)  # preserve"),
        format!("StopIteration = ValueError\n{ADVANCE}"),
        format!("{ADVANCE}    return 1\n"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn verify_both_replacement_and_support() {
    let before = Source::snapshot("subject.py", ADVANCE).unwrap();
    let stmt = nodes(before.root(), "expression_statement").last().unwrap();
    let mut change = offer(
        &before,
        stmt,
        derive(&before, stmt).unwrap(),
        "subject.py",
        1,
    )
    .unwrap();
    let text = proposals(ADVANCE).pop().unwrap();
    let after = Source::snapshot("subject.py", &text).unwrap();
    super::super::validate(&before, &after, &change, None).unwrap();
    let mut corrupted = change.clone();
    let Some(Binding::Invariant {
        ref mut supports, ..
    }) = corrupted.binding.as_deref_mut()
    else {
        panic!()
    };
    supports[0].1 += 1;
    assert!(super::super::validate(&before, &after, &corrupted, None).is_err());
    change.replacement.push_str("\n        break");
    assert!(super::super::validate(&before, &after, &change, None).is_err());
}

const LAZY: &str = "class Tape:
    def __init__(self):
        self.marker = None
        self.samples = []
    def jump(self, pos):
        self.marker = pos
    def step(self, amount):
        start = len(self.samples)
        self.jump(start + amount)
    def remaining(self):
        if self.marker is None:
            self.marker = len(self.samples)
        return len(self.samples) - self.marker
";

#[test]
fn recover_the_same_state_and_initializer_or_decline() {
    let expected = LAZY
        .replace(
            "start = len(self.samples)",
            "if self.marker is None:\n            self.marker = len(self.samples)",
        )
        .replace("self.jump(start", "self.jump(self.marker");
    assert_eq!(
        proposals(&LAZY.replace('\n', "\r\n")),
        [expected.replace('\n', "\r\n")]
    );
    for bad in [
        LAZY.replace("marker = pos","offset = pos"),
        LAZY.replace("self.jump(start + amount)","self.jump(start + adjust(amount))"),
        LAZY.replace("marker = len(self.samples)","marker = len(self.outputs)"),
        LAZY.replace("start = len", "start = sum"),
        LAZY.replace("self.marker = None", "self.marker = 1"),
        LAZY.replace("def jump", "@staticmethod\n    def jump"),
        LAZY.replace("self.jump(start", "print(start)\n        self.jump(start"),
        format!("{LAZY}    def other(self):\n        if self.marker is None:\n            self.marker = len(self.samples)\n"),
        format!("{LAZY}    jump = another\n")
    ] {assert!(proposals(&bad).is_empty(),"{bad}");}
}

const PAIR: &str = "def align(inputs, outputs):
    left = tuple(inputs)
    right = list(outputs)
    if len(inputs) != len(outputs):
        return None
    return zip(left, right)
";

#[test]
fn require_two_stable_collections_and_a_paired_use() {
    assert_eq!(
        proposals(PAIR),
        [PAIR.replace("len(inputs) != len(outputs)", "len(left) != len(right)")]
    );
    for bad in [
        PAIR.replace("left, right", "right, left"),
        PAIR.replace("list(outputs)", "list(filter(str, outputs))"),
        PAIR.replace("zip(left, right)", "zip(inputs, outputs)"),
        PAIR.replace("return zip", "left = []\n    return zip"),
        format!("zip = my_zip\n{PAIR}"),
        PAIR.replace("if len", "run()\n    if len"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

const POP: &str = "from collections import deque
def drain(values):
    pool = deque(values)
    for i in range(len(pool)):
        current = pool.popleft()
        if i % 3 == 0:
            yield current
";

#[test]
fn do_not_move_an_effect_across_an_observing_predicate() {
    assert_eq!(proposals(POP).len(), 1);
    for bad in [
        POP.replace("if i % 3 == 0", "if pool"),
        POP.replace("if i % 3 == 0", "if wanted(i)"),
        POP.replace("deque(values)", "Custom(values)"),
        POP.replace("yield current", "yield current  # keep"),
        POP.replace("yield current", "yield current\n        report(current)"),
        POP.replace(
            "yield current",
            "yield current\n        else:\n            break",
        ),
        POP.replace("current =", "current: str ="),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

const GROUPS: &str = "def groups(parts, end):
    output = []
    stream = iter(parts)
    for part in stream:
        output.append(part)
        if part == end:
            yield output
            if end:
                yield list(stream)
                return
            output = []
    if output:
        yield output
";

#[test]
fn a_tail_must_exit_the_same_way_as_the_normal_path() {
    assert_eq!(proposals(GROUPS).len(), 1);
    for bad in [
        GROUPS.replace("return", "break"),
        GROUPS.replace("list(stream)", "list(parts)"),
        GROUPS.replace("if output:", "if True:"),
        GROUPS.replace("return", "return output"),
        GROUPS.replace("iter(parts)", "parts"),
        GROUPS.replace("if end:", "if end:\n                output = []"),
        format!("{GROUPS}    yield output\n"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn inequalities_must_describe_the_same_two_endpoints_and_variable() {
    let code="def run(level):\n    if level <= 5 or level > 10:\n        raise ValueError('need 5 < level < 10')\n    return level\n";
    assert_eq!(proposals(code), [code.replace("level < 10", "level <= 10")]);
    for bad in [
        code.replace(" or ", " and "),
        code.replace("level < 10", "level < 100"),
        code.replace("5 < level", "25 < level"),
        code.replace("5 < level", "-5 < level"),
        code.replace("level < 10", "level < 10.5"),
        code.replace("level < 10", "width < 10"),
        code.replace("5 < level", "5 <= level"),
        code.replace("level >", "size >"),
        code.replace("ValueError(", "OtherError("),
        code.replace("level <= 5", "level <= minimum()"),
        format!("ValueError = Wrong\n{code}"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn subtract_only_finished_source_intervals() {
    let code="def offset(point, ranges):\n    shifted = point\n    for low, high in ranges:\n        if shifted < low:\n            break\n        shifted -= high - low\n    return shifted\n";
    assert_eq!(
        proposals(code),
        [code.replace("shifted < low", "point < low")]
    );
    for bad in [
        code.replace("-=", "+="),
        code.replace("high - low", "low - high"),
        code.replace("break", "continue"),
        code.replace("shifted < low", "shifted < high"),
        code.replace("point\n", "correct(point)\n"),
        code.replace("for low", "for point")
            .replace("< low", "< point")
            .replace("- low", "- point"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn negative_subscripts_require_the_real_length_and_the_index_protocol() {
    let code="class Group:\n    def __len__(self):\n        return self.limit\n    def __getitem__(self, offset):\n        if offset >= self.limit:\n            raise IndexError\n        return offset + 1\n";
    assert_eq!(proposals(code).len(), 1);
    for bad in [
        code.replace("__getitem__", "adjust"),
        code.replace("return self.limit", "return self.count"),
        code.replace("IndexError", "ValueError"),
        code.replace("offset + 1", "42"),
        code.replace(">= self.limit", ">= self.report()"),
        code.replace("getitem__(self", "getitem__(other"),
        code.replace("len__(self", "len__(self, arg"),
        format!("{code}    __getitem__ = calculate\n"),
        format!("{code}    __len__ = size\n"),
        code.replace("class Group:", "if flag:"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn unsplit_materialization_requires_a_group_of_the_same_input() {
    let code="def lines(stream, count):\n    if count == 0:\n        yield [stream]\n        return\n    line = []\n    for item in stream:\n        line.append(item)\n        yield line\n";
    assert_eq!(proposals(code), [code.replace("[stream]", "list(stream)")]);
    for bad in [
        code.replace("count == 0", "count == 0 < limit"),
        code.replace("count == 0", "stream == 0"),
        code.replace("[stream]", "[stream, count]"),
        code.replace("yield line", "yield item"),
        code.replace("in stream", "in other"),
        code.replace("append(item)", "append(convert(item))"),
        format!("list = set\n{code}"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn only_removing_by_original_descending_positions_justifies_deduplication() {
    let code =
        "def erase(seq, keys):\n    for pos in sorted(keys, reverse=True):\n        del seq[pos]\n";
    assert_eq!(
        proposals(code),
        [code.replace("sorted(keys,", "sorted(set(keys),")]
    );
    for bad in [
        code.replace("True", "False"),
        code.replace("pos]", "pos + 1]"),
        code.replace("del seq[pos]", "use(seq[pos])"),
        code.replace("del seq[pos]", "log(pos)\n        del seq[pos]"),
        code.replace("sorted(keys,", "sorted(keys, key=by_row,"),
        format!("set = ordered\n{code}"),
        code.replace("in sorted(keys, reverse=True)", "in keys"),
        code.replace("del seq[pos]", "del seq[pos], seq[0]"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn a_backwards_search_needs_a_decrease_and_zero_based_access() {
    let code="def locate(xs, value):\n    i = len(xs) - 1\n    while i:\n        if xs[i] == value:\n            return i\n        i -= 1\n    return -1\n";
    assert_eq!(proposals(code).len(), 1);
    for bad in [
        code.replace("-= 1", "+= 1"),
        code.replace("xs[i]", "xs[i - 1]"),
        code.replace("return i", "return value"),
        code.replace("return -1", "return 0"),
        code.replace("len(xs) - 1", "len(xs)"),
        code.replace("i -= 1", "i -= step"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn count_the_argument_being_aggregated_and_read_the_policy_from_the_ticket() {
    let code = "def avg(values):\n    return sum(values) / len(values)\n";
    assert_eq!(proposals(code).len(), 1);
    for bad in [
        code.replace("sum(values)", "sum(other)"),
        code.replace("len(values)", "len(clean(values))"),
        code.replace("avg(values)", "avg(values, length)"),
        format!("float = number\n{code}"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
    let rule = "empty_mean_is_nan";
    assert!(authorized(rule, "Use NaN for empty mean"));
    for ticket in [
        "Do not return NaN for an empty mean",
        "Empty mean should be zero",
        "Counterexample\nReturn NaN for empty mean",
        "Empty mean was NaN",
        "Return NaN for empty maximum",
    ] {
        assert!(!authorized(rule, ticket));
    }
}

#[test]
fn normalize_only_opposite_comparisons_on_the_same_arguments() {
    let code = "def compare(a,b):\n    return (a > b) - (a < b)\n";
    assert_eq!(proposals(code).len(), 1);
    for bad in [
        code.replace("a < b", "b < a"),
        code.replace("a < b", "a <= b"),
        code.replace("a < b", "a < fn(b)"),
        code.replace("a > b", "c > b"),
        code.replace(" - ", " + "),
        format!("bool = int\n{code}"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

const CALLBACK: &str = "def visit(tree, apply, deep):\n    for name, kid in children(tree):\n        copy = apply(kid, name, kid if deep else tree)\n        emit(copy)\n";

#[test]
fn parent_at_the_callback_boundary() {
    let original = "kid if deep else tree";
    assert_eq!(proposals(CALLBACK), [CALLBACK.replace(original, "tree")]);
    for bad in [
        CALLBACK.replace(original, "kid if deep else name"),
        CALLBACK.replace(original, "kid if deep() else tree"),
        CALLBACK.replace("children(tree)", "children(other)"),
        CALLBACK.replace("name, kid in", "kid, name in"),
        CALLBACK.replace("copy =", "name = 5\n        copy ="),
        CALLBACK.replace("copy =", "apply = other\n        copy ="),
        CALLBACK.replace("apply(kid", "obj.apply(kid"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
    for wrong in [
        "Do not pass the parent to callbacks",
        "Fix the visitor",
        "Pass the child to callbacks",
    ] {
        assert!(!authorized("pass_callback_parent", wrong));
    }
}

const PREDICATE: &str = r#"import re

def group(name, rules):
    def matches(row, parts):
        if row in [p for p in parts]:
            return True
        return re.search("|".join(parts), row, re.I)
    if rules and matches(name, rules):
        return 'ready'
"#;

#[test]
fn only_split_patterns_in_a_local_predicate() {
    let expected = PREDICATE.replace(
        "re.search(\"|\".join(parts), row, re.I)",
        "any(re.search(p, row, re.I) for p in parts)",
    );
    assert_eq!(proposals(PREDICATE), [expected]);
    for bad in [
        PREDICATE.replace(
            "if rules and matches(name, rules):",
            "if matches(name, rules).group(0):",
        ),
        PREDICATE
            .replace("rules and matches", "external or nested(matches")
            .replace(
                "rules):\n        return 'ready'",
                "rules)):\n        return 'ready'",
            ),
        PREDICATE.replace("import re", "import expressions as re"),
        PREDICATE.replace("re.I", "flags()"),
        PREDICATE.replace("join(parts)", "join(modify(parts))"),
        PREDICATE.replace("for p in parts", "for p in rules"),
        PREDICATE.replace("row, parts", "row, parts, any"),
        format!("{PREDICATE}    return matches(name, rules)\n"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
    assert!(!authorized(
        "independent_pattern_checks",
        "Never match patterns independently"
    ));
}

const DISTINCT: &str = r#"def filter_many(items, filters, equals=None):
    for group in filters:
        items = list(retain(items, group, equals=equals))
        if not items:
            break
    return items

def aggregate(sources, equals):
    return distinct_by(merge(sources), equals=equals)

def distinct_by(values, equals=None):
    return list(unique(values, equals=equals))
"#;

#[test]
fn reuse_comparison_for_the_final_result() {
    let end = "return distinct_by(items, equals) if equals is not None else items";
    assert_eq!(proposals(DISTINCT), [DISTINCT.replace("return items", end)]);
    for bad in [
        DISTINCT.replace("group, equals=equals", "group, equals=other"),
        DISTINCT.replace("values, equals=None", "values, *, equals=None"),
        DISTINCT.replace(
            "merge(sources), equals=equals",
            "merge(sources), equals=other",
        ),
        DISTINCT.replace("if not items:", "if urgent:"),
        DISTINCT.replace("list(unique", "list(reverse"),
        DISTINCT.replace("    for group", "    distinct_by = sorted\n    for group"),
    ] {
        assert!(proposals(&bad).is_empty(), "{bad}");
    }
}

#[test]
fn mapping_average_requires_a_common_lookup_and_unshadowed_operations() {
    let source = "def rate(items=None):
    if items is not None:
        rate = sum(items) / len(items)
    else:
        items = {'a': 1}
        rate = 1
    for n in items:
        save(n, items[n])
    return rate
";
    assert_eq!(
        proposals(source),
        [source.replace("sum(items)", "sum(items.values())")]
    );
    for other in [
        source.replace("items[n]", "other[n]"),
        source.replace("in items:", "in other:"),
        source.replace("{'a': 1}", "[1]"),
        source.replace("len(items)", "len(other)"),
        source.replace("if items", "if other"),
        format!("sum=custom\n{source}"),
        source.replace("rate = sum", "items = []\n        rate = sum"),
    ] {
        assert!(proposals(&other).is_empty(), "{other}");
    }
}

#[test]
fn require_matching_writer_keywords_and_subscript_order() {
    let source = "def record(now, rows, amount):
    for x, y, current in rows:
        if not now.has_pair(x, y):
            now.add_pair(x, y, amount=current)
        else:
            v = min(current, now[x][y][amount])
            now.add_pair(x, y, amount=v)
    return now
";
    assert_eq!(
        proposals(source),
        [source.replace("[amount]", r#"["amount"]"#)]
    );
    for other in [
        source.replace("amount=v", "tax=v"),
        source.replace("amount=current", "fee=current"),
        source.replace("amount=v", "amount=total"),
        source.replace("has_pair", "has_row"),
        source.replace("now[x][y]", "now[y][x]"),
        source.replace("now[x][y]", "previous[x][y]"),
        source.replace("now[x][y]", "now[choose(x)][y]"),
        source.replace("    for x", "    amount = 'field'\n    for x"),
        source.replace("if not now", "if not previous"),
        source.replace("min(", "roll("),
        source.replace("rows, amount", "rows, amount, min"),
    ] {
        assert!(proposals(&other).is_empty(), "{other}");
    }
}

#[test]
fn distinguish_default_marker_from_boolean_aggregation() {
    let source = "def configure(bound=None, *, before=None, after=None):
    if bound is not None and any([before, after]):
        raise ValueError()
";
    assert_eq!(
        proposals(source),
        [source.replace("[before, after]", "(before is not None, after is not None)")]
    );
    for other in [
        source.replace("bound is not None", "bound"),
        source.replace("after=None", "after=0"),
        source.replace("bound=None", "bound=False"),
        source.replace("before, after", "before, before"),
        source.replace("and any", "or any"),
        source.replace("after=None", "after=None, any=None"),
        source.replace("raise ValueError()", "return False"),
    ] {
        assert!(proposals(&other).is_empty(), "{other}");
    }
    assert!(authorized(
        "check_optional_group",
        "Reject mixed values including 0"
    ));
    assert!(!authorized("check_optional_group", "Do not reject zero"));
    assert!(!authorized("check_optional_group", "Reject large sizes"));
}

#[test]
fn callback_is_bound_by_a_reached_helper_using_matching_roles() {
    let source = "def walk(db, record, f):
    for attr, entry in db[record].items():
        f(record, attr, entry)

def read(rows, row, col, accept):
    walk(rows, row, accept)
    if col in rows[row] and accept(rows, row, col):
        return True
    return False
";
    assert_eq!(
        proposals(source),
        [source.replace("accept(rows, row, col)", "accept(row, col, rows[row][col])")]
    );
    for other in [
        source.replace("attr, entry in", "entry, attr in"),
        source.replace("db[record]", "other[record]"),
        source.replace("db[record]", "db[another]"),
        source.replace("f(record, attr, entry)", "f(attr, record, entry)"),
        source.replace("        f(", "        attr = 1\n        f("),
        source.replace("if col", "accept = resolve()\n    if col"),
        source.replace("if col", "if row"),
        source.replace("walk(rows, row, accept)", "walk(rows, row, alternate)"),
        source.replace("if col", "walk(rows, row, accept)\n    if col"),
        source.replace("def read", "walk = other\ndef read"),
        source.replace("items()", "values()"),
        source.replace("and accept", "or accept"),
        source.replace("row, accept)", "row, *others, accept)"),
        source.replace(
            "def read(rows, row, col, accept)",
            "def read(rows, row, col, accept, walk)",
        ),
    ] {
        assert!(proposals(&other).is_empty(), "{other}");
    }
}

#[test]
fn predicate_order_and_arguments_are_bound_to_the_same_flag() {
    let source = "def active(x, policy, level):
    if level == 5:
        return policy.ready(x)
    elif level == 6:
        return not policy.closed(x)
    return False
";
    assert_eq!(
        proposals(source),
        [source.replace("return not", "return policy.ready(x) and not")]
    );
    for other in [
        source.replace("closed(x)", "closed(y)"),
        source.replace("policy.closed", "other.closed"),
        source.replace("level == 6", "kind == 6"),
        source.replace("level == 6", "level == 8"),
        source.replace("ready(x)", "ready(next(x))"),
        source.replace("elif", "if"),
        source.replace("return not", "return"),
    ] {
        assert!(proposals(&other).is_empty(), "{other}");
    }
    let roles = "ready closed";
    assert!(branch::requested(roles, "Use ready in addition to closed"));
    for no in [
        "Use ready in addition to delayed",
        "Do not check both ready and closed",
        "Skip the ready check and use closed",
        "Check both ready and closed. Never include ready",
        "Ready",
    ] {
        assert!(!branch::requested(roles, no));
    }
}

#[test]
fn only_remove_a_duplicate_before_shared_iterator_dispatch() {
    let source = "def show(items, swap, wrap):
    out = []
    if swap:
        if wrap:
            values = iter(items)
        else:
            values = iter(reversed(items))
        for value in values:
            out.append(value)
    else:
        values = iter(items)
    if wrap:
        for value in values:
            out.append([value])
    else:
        for value in values:
            out.append(value)
    return out
";
    assert_eq!(
        proposals(source),
        [source.replacen(
            "        for value in values:\n            out.append(value)\n",
            "",
            1
        )]
    );
    for other in [
        source.replace("iter(items)", "list(items)"),
        source.replace(
            "for value in values:\n            out.append([value])",
            "for value in other:\n            out.append([value])",
        ),
        source.replacen("out.append(value)", "out.append(2 * value)", 1),
        source.replacen("out.append(value)", "out.append(value)  # keep note", 1),
        source.replace("return out", "return out, value"),
        source.replace("return out", "return out, values"),
        source.replace("iter(reversed(items))", "other(items)"),
        source.replace(
            "if wrap:\n        for",
            "if wrap:\n        values = iter(out)\n        for",
        ),
    ] {
        assert!(proposals(&other).is_empty(), "{other}");
    }
    assert!(branch::remove_duplicate("Remove premature iteration"));
    assert!(!branch::remove_duplicate(
        "Do not remove premature iteration"
    ));
}

#[test]
fn ignore_empty_padding_only_for_an_unindexed_counted_result() {
    let source = "class Labels:
    def collect(self, pairs, labels):
        self.groups, self.bins, self.matched = self.parts(pairs, labels)

    def parts(self, rows, labels):
        groups = list(rows)
        bins = list(rows)
        matched = len(groups)
        if matched < len(labels):
            extras = [name for name in labels[matched:]]
            bins = list(bins) + extras
            groups = list(groups) + [()] * len(extras)
        return groups, bins, matched

    def permitted(self):
        if len(self.groups) > self.matched:
            return False
        return True
";
    assert_eq!(
        proposals(source),
        [source.replace(
            "            groups = list(groups) + [()] * len(extras)\n",
            ""
        )]
    );
    for other in [
        source.replace("groups = list(rows)", "groups = rows"),
        source.replace("[()]", "[('k',)]"),
        source.replace("len(extras)", "len(rows)"),
        source.replace("return groups, bins", "return bins, groups"),
        source.replace("self.matched:", "self.count:"),
        source.replace(
            "groups = list(rows)",
            "groups = list(rows)\n        alias = groups",
        ),
        source.replace("return True", "return self.groups[-1]"),
        source.replace("return True", "return len(self.bins) > self.matched"),
        source.replace("len(self.groups)", "len(self.other)"),
        source.replace(
            "extras\n",
            "extras\n            groups = transform(groups)\n",
        ),
    ] {
        assert!(proposals(&other).is_empty(), "{other}")
    }
    assert!(padding::requested("Ignore empty padding whenever possible"));
    assert!(!padding::requested("Never ignore empty padding"));
    assert!(!padding::requested(
        "Keep the empty padding. Ignore empty padding"
    ));
}

#[test]
fn translate_both_lookup_arguments_together() {
    let text = r#"def weights(index):
    size = len(index.items())
    labels = {i: v for i, v in enumerate(index.items())}
    slots = {labels[i]: i for i in range(size)}
    return {
        i: {
            k: index.cost(i, k).get('amount', 0)
            for k in [slots[v] for v in index.peers(labels[i])]
        }
        for i in range(size)
    }
"#;
    let source = Source::snapshot("charges.py", text).unwrap();
    let op = nodes(source.root(), "call")
        .find(|&c| source.is(c, "function", "index.cost"))
        .unwrap();
    let rule = derive(&source, op).unwrap();
    // The surrounding get() and the inner cost() start together.
    let call = enclosing(op, "call").unwrap();
    assert_eq!(op.start_byte(), call.start_byte());
    let change = offer(&source, op, derive(&source, op).unwrap(), "charges.py", 101).unwrap();
    let ctx = Context {
        ticket: "Use labels for cost",
        files: [("charges.py", text)].into(),
        corpus: "",
        protected: Default::default(),
        referenced_tests: Default::default(),
        records: None,
        assertions: None,
    };
    let edited = ctx
        .update(Source::snapshot("charges.py", text).unwrap(), &change)
        .unwrap();
    assert_eq!(
        edited,
        text.replace("index.cost(i, k)", "index.cost(labels[i], labels[k])")
    );
    let mut forged = change.clone();
    let Binding::Invariant { anchor_end, .. } = forged.binding.as_deref_mut().unwrap() else {
        panic!()
    };
    *anchor_end = call.end_byte();
    assert!(ctx
        .update(Source::snapshot("charges.py", text).unwrap(), &forged)
        .is_err());
    assert_eq!(
        source.rewrite(rule.edits).unwrap(),
        text.replace("index.cost(i, k)", "index.cost(labels[i], labels[k])")
    );
}

#[test]
fn the_last_import_use_must_be_derived_before_removal() {
    let code="import os\nfrom itertools import zip_longest\n\ndef rows(ids,labels):\n    pairs = zip_longest(ids, labels)\n    return ((x, y) for x, y in pairs)\n";
    let s = Source::snapshot("data.py", code).unwrap();
    let stmt = nodes(s.root(), "expression_statement").next().unwrap();
    let ctx = Context {
        ticket: "Fix extra rows when labels outnumber ids",
        files: [("data.py", code)].into(),
        corpus: "",
        protected: Default::default(),
        referenced_tests: Default::default(),
        records: None,
        assertions: None,
    };
    let mut candidate = scoped_offer(
        &s,
        stmt,
        derive(&s, stmt).unwrap(),
        "data.py",
        100,
        Some(&ctx),
    )
    .unwrap();
    let run = |proposal: &Change| ctx.update(Source::snapshot("data.py", code).unwrap(), proposal);
    let proposed = run(&candidate).unwrap();
    assert!(!proposed.contains("zip_longest") && proposed.starts_with("import os\n"));
    for wrong in [
        None,
        Some(Edit {
            range: 0..10,
            value: String::new(),
        }),
    ] {
        let Binding::Invariant { import_edit, .. } = candidate.binding.as_deref_mut().unwrap()
        else {
            panic!()
        };
        *import_edit = wrong;
        assert!(run(&candidate).is_err());
    }
}

#[test]
fn reconstruct_every_related_method_before_applying_either_change() {
    let code = r#"from collections import OrderedDict

class Store:
    def __init__(self):
        self.items = OrderedDict()
    def __contains__(self, k):
        return k in self.items
    def get(self, key, miss=None):
        value = self.items.get(key)
        if value is not None:
            self.items.move_to_end(key)
            return value
        return miss
    def __getitem__(self, index):
        item = self.get(index)
        if item is None:
            raise KeyError(index)
        return item
"#;
    let src = Source::snapshot("data.py", code).unwrap();
    let stmt = nodes(src.root(), "if_statement").last().unwrap();
    let mut ctx = Context {
        ticket: "Fix stored None treated as missing",
        files: [("data.py", code)].into(),
        corpus: "",
        protected: Default::default(),
        referenced_tests: Default::default(),
        records: None,
        assertions: None,
    };
    let edit = scoped_offer(
        &src,
        stmt,
        derive(&src, stmt).unwrap(),
        "data.py",
        100,
        Some(&ctx),
    )
    .unwrap();
    let run =
        |ctx: &Context, edit: &Change| ctx.update(Source::snapshot("data.py", code).unwrap(), edit);
    assert_eq!(
        run(&ctx, &edit).unwrap(),
        code.replace("value is not None", "key in self.items")
            .replace("item is None", "index not in self.items")
    );
    for i in 0..4 {
        let mut forged = edit.clone();
        let Binding::Invariant {
            related_methods, ..
        } = forged.binding.as_deref_mut().unwrap()
        else {
            panic!()
        };
        match i {
            0 => related_methods.clear(),
            1 => related_methods[0].value = "False".into(),
            2 => related_methods[0].range.start += 1,
            _ => related_methods.push(Edit {
                range: 0..0,
                value: "#".into(),
            }),
        }
        assert!(run(&ctx, &forged).is_err());
    }
    ctx.ticket = "Do not change how stored None values are read";
    assert!(run(&ctx, &edit).is_err());
}

#[test]
fn an_interface_request_cannot_introduce_a_different_import() {
    let text="from collections.abc import Mapping\n\ndef sample(x):\n    return hasattr(x, '__iter__')\n\ndef client(v):\n    return sample(v) and bool(v)\n";
    let ctx = Context {
        ticket: "Fix sample\nUse collections.abc.Sequence and exclude str.",
        files: [("gate.py", text)].into(),
        corpus: "",
        protected: Default::default(),
        referenced_tests: Default::default(),
        records: None,
        assertions: None,
    };
    let s = Source::snapshot("gate.py", text).unwrap();
    let ret = nodes(s.root(), "return_statement").next().unwrap();
    let rule = interface::parse(ctx.ticket)
        .unwrap()
        .derive(&s, ret)
        .unwrap();
    let edit = scoped_offer(&s, ret, rule, "gate.py", 10, Some(&ctx)).unwrap();
    let run = |edit: &Change| ctx.update(Source::snapshot("gate.py", text).unwrap(), edit);
    assert!(run(&edit)
        .unwrap()
        .starts_with("from collections.abc import Mapping, Sequence\n"));
    for trial in 0..3 {
        let mut forged = edit.clone();
        let Binding::Invariant { import_edit, .. } = forged.binding.as_deref_mut().unwrap() else {
            panic!()
        };
        match trial {
            0 => *import_edit = None,
            1 => import_edit.as_mut().unwrap().value = ", Iterable".into(),
            _ => import_edit.as_mut().unwrap().range = 0..0,
        }
        assert!(run(&forged).is_err());
    }
}
