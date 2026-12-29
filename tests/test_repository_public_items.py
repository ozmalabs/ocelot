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


@pytest.fixture
def editor():
    from domains import repository_coding as coding

    if not coding._ENGINE.is_file():
        pytest.skip("requires the Rust coding engine")
    return coding


LIB = "draw/src/lib.rs"
PROVIDER = "draw/src/shapes.rs"
ITEMS = """pub struct Arc;
pub type Edge = usize;
#[derive(Debug)]
pub enum Face { A, B }
pub fn rotate(_: Edge) {}
pub const UNITS: u32 = 4;
"""
FILES = {LIB: BEFORE, PROVIDER: ITEMS}
NAMES = "Re-export Face, rotate, and UNITS."


def changed(answer):
    assert answer["status"] == "proposed", answer.get("reason")
    edit, = [item for item in answer["revisions"] if "updated" in item]
    assert edit["path"] == LIB
    return edit["updated"]


def refused(answer):
    assert answer["status"] == "needs_clarification" and not answer["patch"] and answer["revisions"] == []


@pytest.mark.parametrize("prefix", ["", "crate::", "self::"])
@pytest.mark.parametrize("module", ["shapes.rs", "shapes/mod.rs"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_bind_and_recheck_public_items_and_library(editor, capsys, prefix, module, newline):
    from evaluation.repository_coding.public_items import grade
    from scripts.ocelot_code import explain

    path = "draw/src/" + module
    library = BEFORE.replace("use shapes", "use " + prefix + "shapes").replace("\n", newline)
    files = {LIB: library, path: ITEMS, "readme.py": "Face = 0"}
    answer = editor.discover(NAMES, files)
    result = changed(answer)
    assert result == library.replace("Arc, Edge", "rotate, Arc, Edge, Face, UNITS")
    assert grade.patch(files, answer)["path"] == LIB
    assert {r["path"] for r in answer["revisions"]} == {LIB, path}
    repeat = editor.discover(NAMES, {**files, LIB: result})
    assert repeat["status"] == "already_satisfied"
    assert grade.patch({**files, LIB: result}, repeat) is None
    graph = answer["native_graph"]
    nodes = {n["id"]: n for n in graph["nodes"]}
    bindings = [(nodes[e["src"]], nodes[e["tgt"]]) for e in graph["edges"] if e["type"] == "reexports_item"]
    assert len(bindings) == 6
    for use, item in bindings:
        assert use["type"] == "CodeReexport" and item["type"] == "CodePublicItem"
        assert use["attrs"]["name"] == item["attrs"]["name"]
        assert item["attrs"]["path"] == path
    assert [n["attrs"]["present"] for n, _ in bindings].count("true") == 3
    explain(graph)
    description = capsys.readouterr().err
    assert "Add shapes::Face at line 2" in description and "Declared in " + path in description


def test_widen_one_public_import_and_keep_user_order(editor):
    library = BEFORE.replace("{Arc, Edge}", "Arc")
    assert changed(editor.propose(NAMES, {**FILES, LIB: library})) == library.replace(
        "shapes::Arc", "shapes::{rotate, Arc, Face, UNITS}")
    library = BEFORE.replace("Arc, Edge", "Edge, Arc")
    assert changed(editor.discover("Re-export Face, Arc.", {**FILES, LIB: library})) == library.replace(
        "Edge, Arc", "Edge, Arc, Face")


@pytest.mark.parametrize("other", [
    "pub type Face = u32;",
    "pub use other::Face;",
    "pub use other::*;",
    "use other::T as Face;",
    "include!(\"external.rs\");",
])
def test_other_glob_might_provide_the_same_binding(editor, other):
    library = BEFORE + "mod next;\npub use next::*;\n"
    conflict = {LIB: library, PROVIDER: ITEMS, "draw/src/next.rs": other}
    refused(editor.discover(NAMES, conflict))
    refused(editor.discover(NAMES, {**FILES, LIB: library}))
    clean = {**conflict, "draw/src/next.rs": "pub struct Other;\n"}
    answer = editor.discover(NAMES, clean)
    assert changed(answer).endswith("pub use next::*;\n")
    assert len(answer["revisions"]) == 3


@pytest.mark.parametrize("value", [
    "struct Face;", "pub(crate) struct Face;", "pub(super) enum Face {}", "pub struct Face; pub type Face = u32;",
    "pub mod inner { pub struct Face; }", "pub use other::Face;", "pub use other::Thing as Face;",
    'pub const TEXT: &str = "pub struct Face;";', "// pub struct Face;", "pub struct FaceMask;",
    "#[cfg(feature = \"shapes\")]\n// optional\npub struct Face;", "#[doc(hidden)] pub struct Face;",
    "#[cfg_attr(debug_assertions, cfg(test))]\npub struct Face;", "#[make_public]\npub struct Face;",
    "pub struct Face;\ninclude!(\"more.rs\");", "pub struct Face; use other::Face;", "pub struct Face {",
])
def test_reject_unverified_providers(editor, value):
    refused(editor.discover("Re-export Face.", {**FILES, PROVIDER: value}))


@pytest.mark.parametrize("library", [
    BEFORE.replace("mod shapes;", ""),
    BEFORE.replace("mod shapes;", "mod shapes {}"),
    BEFORE.replace("mod shapes;", "mod shapes;\nmod shapes;"),
    BEFORE.replace("pub use", "use"),
    BEFORE.replace("pub use", "pub(crate) use"),
    BEFORE.replace("pub use", "#[cfg(test)]\npub use"),
    BEFORE.replace("{Arc, Edge}", "{Arc, /* note */Edge}"),
    BEFORE.replace("{Arc, Edge}", "{Arc as Key, Edge}"),
    BEFORE.replace("{Arc, Edge}", "{Arc, other::Edge}"),
    BEFORE.replace("{Arc, Edge}", "{Arc, Arc}"),
    BEFORE.replace("{Arc, Edge}", "*"),
    BEFORE + "pub use shapes::RED;\n",
    BEFORE + "pub struct Face;\n",
    BEFORE + "use foo::r#Face;\n",
    BEFORE + "use other::{A as Face};\n",
    BEFORE + "pub use other::{Face, Twice};\n",
    BEFORE + "pub use unknown::*;\n",
    BEFORE + "include!(\"body.rs\");\n",
    "#[cfg(any())]\n" + BEFORE,
    "#[path = \"old.rs\"]\n" + BEFORE,
    BEFORE.replace("mod shapes;", "mod shapes;\r\n"),
])
def test_keep_existing_visibility_and_ambiguous_groups(editor, library):
    refused(editor.discover(NAMES, {**FILES, LIB: library}))


@pytest.mark.parametrize("request_text", [
    "Re-export Face, Face.", "Re-export Face, Missing.", "Re-export Face as Front.",
    "Re-export all from shapes.", "Re-export Face from missing.", "Re-export Face in ../lib.rs.",
    "Re-export Face in draw/src/shapes.rs.", "Re-export Face.\nRemove Arc.", "Re-export *."])
def test_no_partial_or_implicit_publication(editor, request_text):
    refused(editor.discover(request_text, FILES))


def test_ambiguity_requires_an_explicit_library_and_module(editor):
    files = {**FILES, "tool/src/lib.rs": BEFORE, "tool/src/shapes.rs": ITEMS}
    refused(editor.discover("Re-export Face.", files))
    scoped = "Re-export Face in draw/src/lib.rs."
    assert "Arc, Edge, Face" in changed(editor.discover(scoped, files))
    files[LIB] += "mod meshes;\npub use meshes::Grid;\n"
    files["draw/src/meshes.rs"] = "pub struct Face;\npub struct Grid;\n"
    refused(editor.discover(scoped, files))
    explicit = "Re-export Face from shapes in draw/src/lib.rs."
    assert "Arc, Edge, Face" in changed(editor.discover(explicit, files))
    files["draw/src/shapes/mod.rs"] = ITEMS
    refused(editor.discover(explicit, files))


def test_discovery_can_read_more_files_than_the_edit_scope(editor):
    decoys = {f"draw/src/example_{n}.rs": "// pub struct Face;" for n in range(100)}
    answer = editor.discover("Re-export Face.", {**FILES, **decoys})
    assert answer["files"] == 102 and len(answer["revisions"]) == 2
    assert "Arc, Edge, Face" in changed(answer)


def test_restored_agent_replays_the_proof_on_the_current_provider(editor, tmp_path):
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    checkpoint = tmp_path / "saved"
    with closing(WorldAdapter(seeds=())) as world:
        first = world.discover_code_change("Add a new unit for drawing", FILES, instructions=NAMES)
        result = changed(first)
        world.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as world:
        request = first["request_id"]
        edited = {**FILES, LIB: result}
        assert editor.reviewed_revisions(world, request, first, FILES) == edited
        assert world.replay_code_change(request, edited)["status"] == "already_satisfied"
        gone = {**edited, PROVIDER: ITEMS.replace("pub enum Face", "enum Face")}
        refused(world.replay_code_change(request, gone))
        with pytest.raises(ValueError):
            editor.reviewed_revisions(world, request, first, gone)
        assert len(list(world.s.nodes("CodeReexport"))) >= 6


def test_grader_checks_the_read_only_dependencies_too(editor):
    from evaluation.repository_coding.public_items import grade

    answer = editor.discover("Re-export Face.", FILES)
    changed(answer)
    provider, = [item for item in answer["revisions"] if item["path"] == PROVIDER]
    provider["after"] = "0" * 64
    with pytest.raises(RuntimeError):
        grade.patch(FILES, answer)


def guarded(module, group):
    return f"#[cfg({module})]\nmod shapes;\n#[cfg({group})]\npub use shapes::Arc;\n"


@pytest.mark.parametrize("module,group", [
    ("one", "two"), ("one", "not(one)"), ("one", "all()"), ("any()", "any()"),
    ("all(one,not(one))", "all(one,not(one))"), ("all(one,two)", "one"),
    ('feature="ab"', 'feature="a b"'), ('target_os="linux"', 'target_os="macos"'),
    ("not(one,two)", "not(one,two)"), ("bad(one)", "bad(one)"),
    ("any(one,two,three,four,five,six,seven,eight,nine)", "any(one,two)"),
    ("one two", "one two"), ("all(one, /* note */ two)", "all(one, two)"),
])
def test_configuration_must_bind_the_module_and_route_together(editor, module, group):
    refused(editor.discover("Re-export Face.", {**FILES, LIB: guarded(module, group)}))


@pytest.mark.parametrize("provider", [
    "#[cfg(one)] pub struct Face;",
    "#[cfg(one)] pub struct Face;\n#[cfg(two)] pub struct Face;",
    "#[cfg(one)] pub struct Face;\n#[cfg(not(one))] pub type Face = i32;",
    "#[cfg(one)] pub struct Face;\n#[cfg(not(one))] pub(crate) struct Face;",
    "#[cfg(one)] pub struct Face;\n#[cfg(not(one))] pub struct Face;\n#[cfg(three)] pub struct Face;",
    "#![cfg(one)]\npub struct Face;",
    "#![cfg_attr(one, cfg(two))]\npub struct Face;",
    'unsafe extern "C" { fn Face(); }\npub struct Face;',
    'unsafe extern "C" { declare!(); }\npub struct Face;',
    'macro_rules! compile_error { () => {}; }\n#[cfg(one)] compile_error!("x");\npub struct Face;',
    '#[cfg(one)] generate!("x");\npub struct Face;',
    '#[cfg(one)] compile_error!(make_name!());\npub struct Face;',
])
def test_never_pick_just_the_host_variant_or_expand_unknown_macros(editor, provider):
    refused(editor.discover("Re-export Face.", {**FILES, PROVIDER: provider}))


def test_conditional_groups_preserve_scope_and_partition_evidence(editor, capsys):
    from scripts.ocelot_code import explain

    library = '#![cfg(target_os = "custom")]\n' + guarded("all(one,two)", "all(two, one,)")
    provider = """#[cfg(all(debug_assertions, not(one)))]
compile_error!("unsupported");
unsafe extern "C" { fn other(); }
pub struct Arc;
#[cfg(mode)]
pub struct Face;
#[cfg(not(mode))]
pub struct Face(u8);
"""
    answer = editor.discover("Re-export Face.", {LIB: library, PROVIDER: provider})
    assert changed(answer) == library.replace("shapes::Arc", "shapes::{Arc, Face}")
    graph = answer["native_graph"]
    assert [n["attrs"]["condition"] for n in graph["nodes"] if n["type"] == "CodeItemVariant"] == [
        "mode", "not(mode)", "mode", "not(mode)"]
    explain(graph)
    output = capsys.readouterr().err
    assert 'Available under cfg(all(target_os = "custom", all(two, one)))' in output
    assert 'Definition on line 8 under cfg(not(mode))' in output
    refused(editor.discover("Re-export Face.", {LIB: library, PROVIDER: provider.replace("not(mode)", "not(two)")}))
    refused(editor.discover("Re-export Face.", {LIB: library.replace("cfg(target_os", "cfg_attr(target_os"),
                                               PROVIDER: provider}))


def test_compile_the_edited_rust_interface_with_each_feature_setting(editor, tmp_path):
    import shutil
    import subprocess

    if not shutil.which("rustc"):
        pytest.skip("requires rustc")
    library = guarded('feature = "draw"', 'feature="draw"')
    provider = """pub struct Arc;
#[cfg(any(one,two))]
pub struct Face;
#[cfg(all(not(one), not(two)))]
pub struct Face(u32);
"""
    output = changed(editor.discover("Re-export Face.", {LIB: library, PROVIDER: provider}))
    (tmp_path / "shapes.rs").write_text(provider)
    (tmp_path / "lib.rs").write_text(output + '\n#[cfg(feature = "draw")]\npub type Selected = Face;\n')
    command = ["rustc", "--edition=2021", "--crate-type=lib", "--emit=metadata", "lib.rs"]
    for flags in ([], ["one"], ["two"], ["one", "two"]):
        args = [part for flag in flags for part in ("--cfg", flag)]
        for selected in ([], ["--cfg", 'feature="draw"']):
            subprocess.run([*command, *args, *selected], cwd=tmp_path, timeout=15, check=True, capture_output=True)
    (tmp_path / "lib.rs").write_text(library + "\npub use shapes::Face;\n")
    failed = subprocess.run(command, cwd=tmp_path, timeout=15, capture_output=True)
    assert failed.returncode and b"E0432" in failed.stderr


LEAF = "draw/src/shapes/polygons.rs"
ROUTE = "mod polygons;\npub use polygons::Face;\n"
LOCAL = "pub struct Arc;\npub type Edge = u8;\npub fn rotate() {}\n"
FORWARDED = {LIB: BEFORE, PROVIDER: LOCAL + ROUTE, LEAF: "pub struct Face;\n"}


@pytest.mark.parametrize("provider,leaf,attr", [
    ("draw/src/shapes.rs", LEAF, ""),
    ("draw/src/shapes/mod.rs", LEAF, ""),
    ("draw/src/shapes.rs", "draw/src/shapes/polygons/mod.rs", ""),
    ("draw/src/shapes.rs", "draw/src/three.rs", '#[path = "three.rs"]\n'),
    ("draw/src/shapes/mod.rs", "draw/src/shapes/three.rs", '#[path = "three.rs"]\n'),
])
@pytest.mark.parametrize("entry", ["polygons::Face", "self::polygons::{Face, Vertex}"])
def test_verify_all_nodes_between_library_and_definition(editor, capsys, provider, leaf, attr, entry):
    from scripts.ocelot_code import explain

    middle = LOCAL + attr + ROUTE.replace("polygons::Face", entry)
    sources = {LIB: BEFORE, provider: middle, leaf: "pub enum Face { Wide }\npub struct Vertex;\n"}
    instruction = "Re-export Face, rotate."
    answer = editor.discover(instruction, sources)
    assert changed(answer) == BEFORE.replace("Arc, Edge", "rotate, Arc, Edge, Face")
    repeat = editor.discover(instruction, {**sources, LIB: changed(answer)})
    assert repeat["status"] == "already_satisfied"
    assert {r["path"] for r in answer["revisions"]} == set(sources)
    graph = answer["native_graph"]
    nodes = {n["id"]: n["attrs"] for n in graph["nodes"]}
    hops = {e["src"]: e["tgt"] for e in graph["edges"] if e["type"] == "forwarded_by"}
    targets = {e["src"]: e["tgt"] for e in graph["edges"] if e["type"] == "reexports_item"}
    assert len(hops) == 2 and len(targets) == 6
    for item, binding in hops.items():
        assert item in targets.values()
        assert nodes[item]["name"] == nodes[binding]["name"] == nodes[targets[binding]]["name"] == "Face"
        assert (nodes[item]["path"], nodes[targets[binding]]["path"]) == (provider, leaf)
        assert nodes[binding]["present"] == "true"
    explain(graph)
    description = capsys.readouterr().err
    assert "Re-exported in " + provider in description
    assert "Declared in " + leaf in description


@pytest.mark.parametrize("route", [
    "pub use polygons::Face;", ROUTE.replace("pub ", ""), ROUTE.replace("mod polygons;", "mod polygons {}"),
    ROUTE + "pub struct Face;", ROUTE + "pub use other::Face;", ROUTE + "pub use other::*;",
    ROUTE.replace("polygons::", "crate::polygons::"), ROUTE.replace("polygons::", "super::polygons::"),
    ROUTE.replace("::Face", "::Name as Face"), ROUTE.replace("::Face", "::*"),
    "#[cfg(drawing)]\n" + ROUTE, ROUTE.replace("pub use", "#[cfg(test)]\npub use"),
    '#[path = "../src/shapes/polygons.rs"]\n' + ROUTE, '#[path = "polygons.rs"]\n' + ROUTE,
    '#[path = "shapes.rs"]\n' + ROUTE, '#[path = "lib.rs"]\n' + ROUTE,
    '#[path = "one.rs"] #[path = "two.rs"]\n' + ROUTE,
])
def test_unverified_intermediate_route_blocks_whole_request(editor, route):
    refused(editor.discover("Re-export Face, rotate.", {**FORWARDED, PROVIDER: LOCAL + route}))


@pytest.mark.parametrize("leaf", ["", "struct Face;", "pub use missing::Face;", "pub struct Face; pub use t::*;",
                                  "#[cfg(not(unix))] pub struct Face;", "pub struct Face; pub enum Face {}"])
def test_require_one_public_definition_at_end_of_route(editor, leaf):
    refused(editor.discover("Re-export Face.", {**FORWARDED, LEAF: leaf}))


def test_forwarding_must_remain_unambiguous_after_reload(editor, tmp_path):
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    checkpoint = tmp_path / "saved"
    sources = {**FORWARDED, LIB: guarded("drawing", "drawing"), PROVIDER: LOCAL + guarded(
        "drawing", "drawing").replace("shapes", "polygons").replace("Arc", "Face")}
    with closing(WorldAdapter(seeds=())) as world:
        first = world.discover_code_change("Complete the drawing API", sources, instructions="Re-export Face.")
        result = changed(first)
        world.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as world:
        key = first["request_id"]
        current = {**sources, LIB: result}
        assert world.replay_code_change(key, current)["status"] == "already_satisfied"
        refused(world.replay_code_change(key, {**current, LEAF: "struct Face;"}))
        refused(editor.discover("Re-export Face.", {**current, "draw/src/shapes/polygons/mod.rs": current[LEAF]}))
        refused(editor.discover("Re-export Face.", {p: v for p, v in current.items() if p != LEAF}))
