"""A second Rust buffer with different field names, counts and capacity."""
import shutil

import pytest

from domains import repository_coding as coding
from evaluation.repository_coding.behaviour import regions
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="requires native editor")
COMMAND = "Collect up to 2 patches from changed tiles in Sheet.paint"
SHEET = """\
struct Sheet {
    stored: Vec<u8>,
}

struct Report {
    area: (usize, usize, usize, usize),
}

impl Sheet {
    fn empty() -> Self {
        Self {
            stored: Vec::new(),
        }
    }

    fn paint(&mut self, next: &[u8], clip: (usize, usize, usize, usize)) -> Option<Report> {
        let (cols, rows, size) = (10usize, 6usize, 2usize);
        assert_eq!(next.len(), cols * rows);
        if self.stored.is_empty() {
            self.stored.extend_from_slice(next);
            return Some(Report {
                area: (0, 0, cols, rows),
            });
        }
        let (u, v, until_u, until_v) = clip;
        assert!(until_u <= cols && until_v <= rows);
        let (mut a, mut b, mut c, mut d) = (cols, rows, 0, 0);
        for j in (v / size * size..until_v).step_by(size) {
            let lower = (j + size).min(rows);
            let (sy, ey) = (j.max(v), lower.min(until_v));
            for i in (u / size * size..until_u).step_by(size) {
                let edge = (i + size).min(cols);
                let (sx, ex) = (i.max(u), edge.min(until_u));
                let mut modified = false;
                for row in sy..ey {
                    let span = row * cols + sx..row * cols + ex;
                    if next[span.clone()] != self.stored[span.clone()] {
                        self.stored[span.clone()].copy_from_slice(&next[span]);
                        modified = true;
                    }
                }
                if modified {
                    a = a.min(sx);
                    b = b.min(sy);
                    c = c.max(ex);
                    d = d.max(ey);
                }
            }
        }
        (a < c).then(|| Report {
            area: (a, b, c - a, d - b),
        })
    }
}
"""

BEHAVIOUR = """
#[test]
fn show_changed_blocks() {
    let mut sheet = Sheet::empty();
    let mut next = [0u8; 60];
    let crop = (1, 0, 10, 5);
    let first = sheet.paint(&next, crop).unwrap();
    assert_eq!(first.area, (0, 0, 10, 6));
    assert_eq!(sheet.patches(), &[first.area]);
    for key in [1, 2, 21, 22, 9] {
        next[key] = 1;
    }
    assert_eq!(sheet.paint(&next, crop).unwrap().area, (1, 0, 9, 4));
    assert_eq!(sheet.patches(), &[(1, 0, 3, 4), (8, 0, 2, 2)]);
    for key in [1, 4, 9] {
        next[key] ^= 1;
    }
    sheet.paint(&next, crop).unwrap();
    assert_eq!(sheet.patches(), &[(1, 0, 9, 2)]);
    assert!(sheet.paint(&next, crop).is_none());
    assert!(sheet.patches().is_empty());
}
"""


def proposed():
    files = {"view.rs": SHEET, "other.rs": "struct Sheet;\n", "other.py": "class Sheet: pass\n"}
    result = coding.discover("Expose the painted areas", files, instructions=COMMAND)
    assert result["status"] == "proposed", result.get("reason")
    one, = result["revisions"]
    assert one["path"] == "view.rs"
    return result, one["updated"]


def test_record_and_reconstruct_all_regions(capsys):
    result, changed = proposed()
    explain(result["native_graph"])
    assert "Sheet.paint when modified is true" in capsys.readouterr().err
    assert "MAX_PATCHES: usize = 2" in changed and "pub fn patches" in changed
    again = coding.propose(COMMAND, {"view.rs": changed})
    assert again["status"] == "already_satisfied" and not again["patch"]
    for fault in [
        changed.replace("self.patches_len = 0;", ""),
        changed.replace("right - left", "right"),
        changed.replace("MAX_PATCHES: usize = 2", "MAX_PATCHES: usize = 3"),
        changed.replace("self.patches[0] =", "self.patches[1] =", 1),
        changed.replace("self.patches_len += 1", "self.patches_len += 2"),
        changed.replace("c.max(ex)", "c.max(sx)"),
        changed.replace("    fn empty()", "    fn discard(&mut self) { self.patches_len = 0; }\n    fn empty()"),
    ]:
        assert fault != changed
        withheld = coding.propose(COMMAND, {"view.rs": fault})
        assert withheld["status"] == "needs_clarification" and not withheld["patch"]


@pytest.mark.skipif(not shutil.which("rustc") or not shutil.which("bwrap"), reason="requires rustc and bubblewrap")
def test_generated_buffer_runs_in_a_disposable_crate():
    _, changed = proposed()
    assert regions.test_library({"lib.rs": changed + BEHAVIOUR}) == {"checks": {"show_changed_blocks": True}}


@pytest.mark.parametrize("before,after", [
    ("edge.min(until_u)", "edge.min(cols)"),
    ("v / size * size", "0"),
    ("c.max(ex)", "c.max(ey)"),
    ("self.stored.is_empty()", "false"),
    ("modified = true;", "modified = true;\n                        break;"),
    ("for row in sy..ey", "for row in 0..ey"),
    ("modified = false", "modified = true"),
    ("stored: Vec<u8>,", "stored: Vec<u8>,\n    patches_len: usize,"),
    ("struct Sheet {", "const MAX_PATCHES: usize = 2;\nstruct Sheet {"),
    ("until_v).step_by(size)", "until_v).step_by(1)"),
])
def test_reject_incompatible_traversals_and_shadowed_names(before, after):
    assert SHEET.count(before) == 1
    answer = coding.propose(COMMAND, {"view.rs": SHEET.replace(before, after)})
    assert answer["status"] == "needs_clarification" and not answer["patch"]


@pytest.mark.parametrize("limit", ["0", "2.0", "-1", "257", "true", "3u8"])
def test_capacity_is_bounded(limit):
    answer = coding.propose(COMMAND.replace("2", limit), {"view.rs": SHEET})
    assert answer["status"] == "needs_clarification" and not answer["patch"]


PIXELS = COMMAND.replace("tiles", "pixels and clear on error")


@pytest.mark.parametrize("unit", ["pixels", "tiles"])
@pytest.mark.parametrize("clear", [True, False])
@pytest.mark.skipif(not shutil.which("rustc") or not shutil.which("bwrap"), reason="requires rustc and bubblewrap")
def test_bounds_and_error_state_are_independent(unit, clear, capsys):
    before = SHEET.replace("assert_eq!(next.len(), cols * rows);",
                           "if next.len() != cols * rows { return None; }")
    command = COMMAND.replace("tiles", unit + (" and clear on error" if clear else ""))
    proposed = coding.discover("Show individual runs", {"sheet.rs": before}, instructions=command)
    assert proposed["status"] == "proposed", proposed.get("reason")
    explain(proposed["native_graph"])
    assert f"changed {unit} and {'clear' if clear else 'retain'} regions" in capsys.readouterr().err
    proof = [n["attrs"] for n in proposed["native_graph"]["nodes"] if n["type"] == "CodeComparedRow"]
    assert len(proof) == (2 if unit == "pixels" else 0)
    revision, = proposed["revisions"]
    sources = {"sheet.rs": revision["updated"]}
    assert coding.propose(command, sources)["status"] == "already_satisfied"
    if command != COMMAND:
        assert coding.propose(COMMAND, sources)["status"] == "needs_clarification"
    for old, new in [("patches_extent.3 = row + 1", "patches_extent.3 = row"),
                     ("self.push_patches_run(rect)", "true"), ("(first, last)", "(last, first)")]:
        if unit == "pixels":
            assert old in revision["updated"]
            partial = {"sheet.rs": revision["updated"].replace(old, new)}
            assert coding.propose(command, partial)["status"] == "needs_clarification"
    extra = """
#[test]
fn clipped_runs_and_error() {
    let mut canvas = Sheet::empty();
    let mut frame = [0; 60];
    let full = (0, 0, 10, 6);
    canvas.paint(&frame, full).unwrap();
    for i in [11, 12, 19] {
        frame[i] = 1;
    }
    assert_eq!(canvas.paint(&frame, full).unwrap().area, (0, 0, 10, 2));
    let expected = EXPECTED;
    assert_eq!(canvas.patches(), &expected);
    assert!(canvas.paint(&[], full).is_none());
    assert_eq!(canvas.patches(), AFTER);
    assert!(canvas.paint(&frame, full).is_none());
    assert!(canvas.patches().is_empty());
}
"""
    rectangles = "[(1, 1, 2, 1), (9, 1, 1, 1)]" if unit == "pixels" else "[(0, 0, 4, 2), (8, 0, 2, 2)]"
    test = extra.replace("EXPECTED", rectangles).replace("AFTER", "&[]" if clear else "&expected")
    assert regions.test_library({"lib.rs": revision["updated"] + test}) == {"checks": {"clipped_runs_and_error": True}}


@pytest.mark.parametrize("before,after", [
    ("sy..ey", "0..ey"),
    ("row * cols + sx", "row * rows + sx"),
    ("row * cols + ex", "row * cols + edge"),
    ("!= self.stored", "== self.stored"),
    ("&next[span]", "&next[other]"),
    ("self.stored[span.clone()].copy", "self.stored[span.clone()].reverse();\n                        self.stored[span.clone()].copy"),
    ("self.stored.extend_from_slice(next)", "self.stored.extend_from_slice(backup)"),
    ("next: &[u8]", "next: &[f64]"),
    ("let mut modified", "let patches_extent = 2;\n                let mut modified"),
])
def test_pixel_span_must_match_the_retained_copy(before, after):
    assert before in SHEET
    answer = coding.propose(PIXELS, {"sheet.rs": SHEET.replace(before, after)})
    assert answer["status"] == "needs_clarification" and not answer["patch"]


def test_retain_crlf_in_every_fragment():
    answer = coding.propose(PIXELS, {"sheet.rs": SHEET.replace("\n", "\r\n")})
    assert answer["status"] == "proposed", answer.get("reason")
    revision, = answer["revisions"]
    assert "\n" not in revision["updated"].replace("\r\n", "")
    assert coding.propose(PIXELS, {"sheet.rs": revision["updated"]})["status"] == "already_satisfied"
