use super::*;

fn proposals(text: &str) -> Vec<String> {
    let src = Source::snapshot("subject.py", text).unwrap();
    ["expression_statement", "if_statement", "raise_statement"]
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
    super::super::validate(&before, &after, &change, "").unwrap();
    let mut corrupted = change.clone();
    let Some(Binding::Invariant {
        ref mut supports, ..
    }) = corrupted.binding.as_deref_mut()
    else {
        panic!()
    };
    supports[0].1 += 1;
    assert!(super::super::validate(&before, &after, &corrupted, "").is_err());
    change.replacement.push_str("\n        break");
    assert!(super::super::validate(&before, &after, &change, "").is_err());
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
