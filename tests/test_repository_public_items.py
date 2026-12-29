"""Public interface instructions and the independent file comparison."""
import pytest

from evaluation.repository_coding.public_items import cases


BEFORE = "mod shapes;\npub use shapes::{Arc, Edge};\n"


@pytest.mark.parametrize("new", [
    "pub use shapes::{Arc, Edge, Face};",
    "pub use shapes::{\n    Arc, Edge, Face,\n};",
    "pub use shapes::{Face, Arc, Edge};",
])
def test_accept_one_group_with_extra_names_and_reflow(new):
    assert cases.changes(BEFORE, "mod shapes;\n" + new + "\n") == ("shapes", ["Face"])


@pytest.mark.parametrize("new", [
    "pub use shapes::{Edge, Arc, Face};",
    "pub use shapes::{Arc, Edge};",
    "pub use shapes::{Arc, Edge, Edge, Face};",
    "pub use shapes::{Arc, Edge, self};",
    "pub use shapes::{Arc, Face};",
    "pub use shapes::{Arc, Edge, nested::Face};",
    "pub use shapes::{Arc, Edge, /* old */Face};",
    "pub use shapes::{Arc, Edge, X as Face};",
    "pub use shapes::{Arc, Edge, Face};\nfn example() {}",
    "pub use shapes::{Arc, Edge};\npub use shapes::Face;",
    "pub use crate::shapes::{Arc, Edge, Face};",
    "pub use faces::{Arc, Edge, Face};",
    "pub use shapes::*;",
])
def test_do_not_credit_other_text_or_removed_names(new):
    assert cases.changes(BEFORE, "mod shapes;\n" + new + "\n") is None


def test_independent_scoring_separates_unrequested_names_and_formatting():
    from evaluation.repository_coding.public_items import grade

    path = "thing/src/lib.rs"
    sources = {path: BEFORE, "thing/src/shapes.rs": "pub struct Face;\n"}
    target = BEFORE.replace("Edge", "Edge, Face")
    simple = grade.append_import(dict(names="Re-export Face.", sources=sources), path)
    assert simple == BEFORE + "pub use shapes::{Face};\n"
    score = grade.score(BEFORE, target, simple)
    assert score["correct"] and not score["identical"] and not score["unrequested"]
    assert grade.score(BEFORE, target, target)["identical"]
    assert grade.score(BEFORE, target, target + "pub use shapes::Four;\n")["unrequested"] == 1
    assert grade.score(BEFORE, target, target.replace("Arc, ", ""))["removed"] == 1
    assert grade.score(BEFORE, target, target.replace("mod ", "pub mod "))["changed_other"]
    sources["thing/src/shapes/mod.rs"] = sources["thing/src/shapes.rs"]
    assert grade.append_import(dict(names="Re-export Face.", sources=sources), path) is None
