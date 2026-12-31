"""Learning, recall and falsification on Ocelot's ordinary native graph."""
from contextlib import closing
import itertools
import json

import pytest

from domains import binding_transfer as learn
from scripts.gen_binding_transfer_seed import OUT, build_seed, seed_text
from scripts.measure_ocelot_utilisation import CODING_SEEDS
from substrate.boot_core import CORE_SEEDS
from substrate.world_adapter import WorldAdapter
from substrate_rs._native import InadmissibleEdge


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def row(*values):
    return [("value", x) for x in values]


def ask(world, lesson, *inputs):
    request = learn.request(world, lesson, inputs)
    attrs = world.s.node(request)["attrs"]
    assert world.s.tick(8) == 0
    memory, = world.s.neighbours(request, "used_binding_pattern")
    assert world.s.node(memory)["attrs"]["status"] == attrs["status"]
    return attrs


def prediction(*fields):
    return {"status": "prediction", "output": row(*fields)}


def paired(world):
    lesson = learn.practice(world)
    for x in ("a", "b"):
        learn.observe(world, lesson, row("from", x, x), row("to", x))
    return lesson


def test_seed_is_reproducible_and_contains_no_domain_answers():
    seed = build_seed()
    text = OUT.read_text(encoding="utf-8")
    assert seed == json.loads(text)
    assert seed_text(seed) == text
    assert seed["depends_on"] == ["function_practice"] and not seed.get("nodes")
    assert {r["name"] for r in seed["rules"]} == {
        "binding_check_prerequisites", "binding_prerequisites", "binding_interpret", "binding_compose",
        "binding_find_words", "binding_locate_word", "binding_check_words",
        "binding_offer_lessons", "binding_locate_lesson_files",
        "binding_reserve_lesson_checks", "binding_compare_lessons",
        "binding_inspect_failed_version", "binding_identify_next_call", "binding_compare_dependent_edits",
        "binding_choose_unit", "binding_choose_field", "binding_choose_projection", "binding_refine_projection",
        "binding_compare_rows", "binding_answer_rows", "binding_rows_review", "binding_rows_readback",
        "binding_rows_assess", "binding_rows_remember",
        "binding_isolate", "binding_locate_loss",
        "binding_ask_scope", "binding_answer_scope", "binding_retain_scope", "binding_retain_layout",
        "binding_induce", "binding_replay", "binding_predict", "binding_report",
        "binding_readback", "binding_assess", "binding_remember",
        "binding_plan_effect", "binding_test_effect",
        "binding_plan_placements", "binding_check_placements", "binding_question_site", "binding_decline_changed_lesson",
        "binding_advance_sequence", "binding_confirm_sequence",
        "binding_teach_routine", "binding_recall_routine", "binding_expand_routine",
        "binding_observe_order", "binding_recall_order",
        "binding_check_callers",
        "binding_test_joint",
        "binding_sequence_readback", "binding_sequence_assess", "binding_sequence_remember",
        "binding_agree", "binding_archive",
        "binding_find_links", "binding_consider_link", "binding_read_change", "binding_require_keys",
        "binding_teach_answer", "binding_preserve_answer", "binding_refuse_answer"}
    for term in ("AntiUnifyWitness", "ShapeDecode", "Covers"):
        assert term in str(seed)


@pytest.mark.parametrize("seeds", [(), CORE_SEEDS, CODING_SEEDS,
                                   CORE_SEEDS + ("dual_process_core",)])
def test_same_rules_work_in_each_profile(seeds):
    with closing(WorldAdapter(seeds=seeds)) as agent:
        lesson = paired(agent)
        questions = [row("from", "q", "q"), row("from", "u", "v"),
                     row("different", "s", "s"), row("from", "m"),
                     [("value", "from"), ("unit", "p"), ("unit", "p")]]
        result = ask(agent, lesson, *questions)
        assert result["status"] == "supported"
        assert result["answers"] == [
            prediction("to", "q"), {"status": "need_contrast", "positions": [[1, 2]]},
            *[{"status": "outside_pattern"}] * 3]


def test_same_saved_world_two_different_contrasts(world, tmp_path):
    lesson = paired(world)
    before = row("from", "x", "y")
    first = learn.request(world, lesson, [before])
    old, = world.s.neighbours(first, "used_binding_pattern")
    path = tmp_path / "original"
    world.save(path)
    for position in (1, 2):
        with closing(WorldAdapter.load(path)) as agent:
            assert ask(agent, lesson, before)["answers"][0]["status"] == "need_contrast"
            assert agent.s.nodes("BindingPattern") == [old]
            example = row("from", "red", "blue")
            answer = row("to", example[position][1])
            learn.observe(agent, lesson, example, answer)
            result = ask(agent, lesson, before)
            assert result["answers"] == [prediction("to", before[position][1])]
            assert agent.s.neighbours(first, "used_binding_pattern") == [old]
            assert agent.s.node(first)["attrs"]["answers"][0]["status"] == "need_contrast"
            assert len(agent.s.nodes("BindingPattern")) == 2
            next_path = tmp_path / f"learned-{position}"
            agent.save(next_path)
        with closing(WorldAdapter.load(next_path)) as again:
            fresh = row("from", "one", "two")
            assert ask(again, lesson, fresh)["answers"] == [prediction("to", fresh[position][1])]
            assert len(again.s.nodes("BindingPattern")) == 2


@pytest.mark.parametrize("disable", ["binding_induce", "binding_replay", "binding_predict"])
def test_ablation_cannot_return_an_answer(world, disable):
    lesson = paired(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(disable))
    request = learn.request(world, lesson, [row("from", "q", "q")])
    assert world.s.node(request)["attrs"]["status"] == "pending"
    assert not world.s.neighbours(request, "used_binding_pattern")


def test_pending_evidence_is_checked_again_when_work_resumes(world):
    lesson = paired(world)
    assert world.s.tick(8) > 0
    request = learn.request(world, lesson, [row("from", "z", "z")], steps=0)
    assert world.s.node(request)["attrs"]["status"] == "pending"
    learn.observe(world, lesson, row("from", "a", "a"), row("to", "b"))
    world.s.tick(16)
    attrs = world.s.node(request)["attrs"]
    assert attrs["status"] == "contradictory_examples" and not attrs["answers"]


def test_add_retract_replace_and_correct_an_observation(world):
    lesson = paired(world)
    first, second = world.s.neighbours(lesson, "binding_example")
    probe = row("from", "c", "c")
    assert ask(world, lesson, probe)["answers"] == [prediction("to", "c")]
    original, = world.s.nodes("BindingPattern")
    assert learn.withdraw(world, lesson, second)
    assert ask(world, lesson, probe)["status"] == "need_distinct_examples"
    # A different set of exactly the old size must not revive the old mapping.
    duplicate = world.s.node(first)["attrs"]
    copy = learn.observe(world, lesson, duplicate["before"], duplicate["after"])
    assert ask(world, lesson, probe)["status"] == "need_distinct_examples"
    world.s.set_attr(copy, "after", row("contrary"))
    assert ask(world, lesson, probe)["status"] == "contradictory_examples"
    learn.withdraw(world, lesson, copy)
    world.s.add_edge(lesson, "binding_example", second)
    new = learn.request(world, lesson, [probe])
    assert world.s.neighbours(new, "used_binding_pattern") == [original]
    world.s.set_attr(second, "after", row("different", "contents"))
    assert ask(world, lesson, probe)["status"] == "unbound_output"


def test_non_code_channel_routing_across_all_small_permutations(world):
    # Outside programming, sensors arrive in one order and must be reported
    # in another. The routing and even the number of fields come from practice.
    for indices in itertools.product(range(3), repeat=3):
        lesson = learn.practice(world)
        for start in (10, 20):
            learn.observe(world, lesson, row(start, start + 1, start + 2),
                          row(*(start + i for i in indices)))
        cases = list(itertools.permutations((-1, 0, 5)))
        trial = ask(world, lesson, *(row(*case) for case in cases))
        if indices == (0, 1, 2):
            assert trial["answers"] == [{"status": "unchanged"}] * len(cases)
        else:
            assert trial["answers"] == [prediction(*(case[i] for i in indices))
                                         for case in cases]


def test_reject_changes_of_arity_and_unexplained_outputs(world):
    for extra, response, reason in [
        (row(3), row(3), "inconsistent_layout"),
        (row(3, 4), row(3, 4), "inconsistent_layout"),
        (row(3, 4), row(5), "unbound_output"),
        ([("other", 3), ("value", 4)], row(3), "inconsistent_layout"),
    ]:
        lesson = learn.practice(world)
        learn.observe(world, lesson, row(1, 2), row(1))
        learn.observe(world, lesson, extra, response)
        result = ask(world, lesson, row(6, 7))
        assert result["status"] == reason and not result["answers"]


def test_cross_owner_links_are_inadmissible_even_after_reload(world, tmp_path):
    lesson = paired(world)
    other = world.s.add_node("Agent", {})
    foreign = world.s.add_node("BindingExample", {"owner": other})
    path = tmp_path / "owned"
    world.save(path)
    with closing(WorldAdapter.load(path)) as restored:
        for agent in (world, restored):
            with pytest.raises(InadmissibleEdge):
                agent.s.add_edge(other, "practises_binding", lesson)
            with pytest.raises(InadmissibleEdge):
                agent.s.add_edge(lesson, "binding_example", foreign)
            assert not agent.s.neighbours(other, "practises_binding")
            assert len(agent.s.neighbours(lesson, "binding_example")) == 2


def test_wildcard_is_data_and_empty_or_structured_values_are_refused(world):
    lesson = paired(world)
    assert ask(world, lesson, row("from", "·?·", "·?·"))["answers"] == [
        prediction("to", "·?·")]
    for malformed in ([], [("field", ("·?·",))], [("", "value")]):
        with pytest.raises(ValueError):
            learn.observe(world, lesson, malformed, row(1))


def test_one_extra_observation_can_release_a_whole_scope_group(world):
    lesson = learn.practice(world)
    for term in ("rail_cost", "fuel_cost"):
        learn.observe(world, lesson, row("copy", term), row("book", term))
    # The common suffix includes the incidental 'l' as well as '_cost'.
    # A single distinguishing observation can weaken it.
    terms = ("cost", "fee", "tax_cost", "permit", "sort")
    queries = [row("copy", field) for field in terms]
    result = ask(world, lesson, *queries)
    assert result["uncertain"] == [{"index": 1, "positions": [1], "covers": list(range(5))}]
    assert not result["predictions"]
    learn.observe(world, lesson, row("copy", "fee"), row("book", "fee"))
    assert ask(world, lesson, *queries)["answers"] == [prediction("book", x) for x in terms]


def test_unrelated_scope_losses_remain_separate(world):
    lesson = learn.practice(world)
    for term in ("abcXef", "abcZef"):
        learn.observe(world, lesson, row(term), row("keep", term))
    inputs = [row("abc"), row("ef"), row("abcef"), row("abc")]
    result = ask(world, lesson, *inputs)
    assert sorted((q["index"], q["covers"]) for q in result["uncertain"]) == [(0, [0, 3]), (1, [1])]
    assert result["predictions"] == [{"index": 2, "output": row("keep", "abcef")}]
    learn.observe(world, lesson, row("abc"), row("keep", "abc"))
    again = ask(world, lesson, *inputs)
    assert [msg["index"] for msg in again["predictions"]] == [0, 2, 3]
    assert again["uncertain"] == [{"index": 1, "positions": [0], "covers": [1]}]


def test_evidence_can_move_between_fields(world):
    lesson = learn.practice(world)
    for a, b in (("box", "tea"), ("tea", "cup")):
        learn.observe(world, lesson, row(a, b), row(b, a))
    query = ask(world, lesson, row("tea_leaf", "tea_pot"), row("tin", "jar"))
    assert query["answers"][0] == prediction("tea_pot", "tea_leaf")
    assert query["uncertain"] == [{"positions": [0, 1], "index": 1, "covers": [1]}]


def test_without_held_signature_the_output_map_alone_is_not_enough(world):
    lesson = paired(world)
    question = row("from", "c", "c")
    assert ask(world, lesson, question)["outcome"] == "preview"
    pattern, = world.s.nodes("BindingPattern")
    world.s.set_attr(pattern, "signature", (("field_order", ["a_different_kind"]),))
    assert ask(world, lesson, question)["answers"] == [{"status": "outside_pattern"}]


def test_shared_insertion_transfers_between_unequal_contexts(world):
    lesson = learn.practice(world)
    for prefix, suffix in [(("west",), ("a", "b")), (("north", "south"), ("c",))]:
        learn.observe(world, lesson, row(*prefix, 4, 5, *suffix), row(*prefix, 4, 7, 5, *suffix))
    result = ask(world, lesson, row("new", 4, 5), row(4, 5, 4, 5), row(4, 7, 5), row(4, 6))
    assert result["method"] == "span"
    assert result["answers"] == [prediction("new", 4, 7, 5),
                                 {"status": "multiple_sites", "positions": [0, 2]},
                                 {"status": "outside_pattern"}, {"status": "outside_pattern"}]


def test_one_sided_insertion_and_ambiguous_training_are_withheld(world):
    first = learn.practice(world)
    for source in (("head", "one"), ("head", "two", "three")):
        learn.observe(world, first, row(*source), row("new", *source))
    assert ask(world, first, row("head", "test"))["status"] == "need_insertion_context"
    second = learn.practice(world)
    learn.observe(world, second, row(1, 1), row(1, 2))
    learn.observe(world, second, row(1, 4, 3), row(2, 4, 3))
    assert ask(world, second, row(1))["status"] == "inconsistent_layout"


def test_shared_edge_of_the_record_is_a_constraint(world):
    lesson = learn.practice(world)
    learn.observe(world, lesson, row("front", "a", "b"), row("rear", "a", "b"))
    learn.observe(world, lesson, row("front", "c"), row("rear", "c"))
    result = ask(world, lesson, row("another", "front", "line"), row("front", "new"))
    assert result["answers"] == [{"status": "outside_pattern"}, prediction("rear", "new")]


def test_reimport_does_not_count_as_a_second_site(world):
    lesson = learn.practice(world)
    for _ in range(2):
        learn.observe(world, lesson, row("north"), row("out"), site="path:1", context=["dock"])
    assert ask(world, lesson, row("north"))["status"] == "need_distinct_examples"
    second = learn.observe(world, lesson, row("north"), row("out"), site="path:3", context=["dock"])
    result = ask(world, lesson, row("north"))
    assert result["method"] == "recall" and not result["predictions"]
    assert result["uncertain"] == [{"index": 0, "roles": [(0, "dock")], "covers": [0]}]
    world.s.set_attr(second, "site", "path:1")
    assert ask(world, lesson, row("north"))["status"] == "need_distinct_examples"
    world.s.set_attr(second, "site", "path:2")
    world.s.set_attr(second, "context", ("road",))
    result = ask(world, lesson, row("north"), row("south"))
    assert result["answers"] == [prediction("out"), {"status": "outside_pattern"}]
    world.s.set_attr(second, "after", row("opposite"))
    assert ask(world, lesson, row("north"))["status"] == "contradictory_examples"


def test_roles_are_ordered_and_withdrawing_an_observation_restores_uncertainty(world):
    lesson = learn.practice(world)
    for site in ["f", "g"]:
        learn.observe(world, lesson, row("west"), row("in"), site=site, context=["dock", "ship"])

    def query():
        contexts = [("dock", "ship"), ("ship", "dock"), ("dock",)]
        reply = learn.request(world, lesson, [row("west")] * 3, contexts=contexts)
        return world.s.node(reply)["attrs"]

    first = query()
    assert first["predictions"] == [{"index": 0, "output": row("in")}]
    assert first["uncertain"] == [{"index": 1, "roles": [(0, "dock"), (1, "ship")],
                                   "covers": [1, 2]}]
    third = learn.observe(world, lesson, row("west"), row("in"), site="k", context=["dock"])
    assert [r["index"] for r in query()["predictions"]] == [0, 2]
    assert learn.withdraw(world, lesson, third)
    assert first == query()
    with pytest.raises(ValueError):
        learn.request(world, lesson, [row("west")], contexts=[])
    with pytest.raises(ValueError):
        learn.observe(world, lesson, row("west"), row("in"), site=1)
    for invalid in ["text", [3], [""]]:
        with pytest.raises(ValueError):
            learn.observe(world, lesson, row("west"), row("in"), context=invalid)


def test_negative_example_learns_a_reason_and_a_positive_removes_an_accidental_one(world, tmp_path):
    # The instructor initially keeps channel c outdoors. Either 'c' or
    # 'outdoors' could explain why. One indoor c resolves both ambiguities.
    lesson = learn.practice(world)

    def teach(agent, label):
        learn.observe(agent, lesson, row(label), row("enable", label), context=["indoors"])

    def query(agent):
        cases = [row("c"), row("d"), row("d"), row("c")]
        contexts = [("outdoors",), ("indoors",), ("outdoors",), ("indoors",)]
        request = learn.request(agent, lesson, cases, contexts=contexts)
        return agent.s.node(request)["attrs"]

    for label in "ab":
        teach(world, label)
    initial = query(world)
    assert len(initial["predictions"]) == 4
    protect = learn.keep(world, lesson, row("c"), context=["outdoors"])
    first = query(world)
    assert [out["status"] for out in first["answers"]] == [
        "preserved", "prediction", "uncertain_exception", "uncertain_exception"]
    path = tmp_path / "examples"
    world.save(path)
    with closing(WorldAdapter.load(path)) as agent:
        assert first == query(agent)
        teach(agent, "c")
        assert query(agent)["answers"] == [{"status": "preserved"}, prediction("enable", "d"),
                                            {"status": "preserved"}, prediction("enable", "c")]
        # Do not choose an arbitrary classification on contradictory labels.
        learn.observe(agent, lesson, row("c"), row("enable", "c"), context=["outdoors"])
        assert query(agent)["status"] == "indistinguishable_exception"
    # The other fork eliminates the context, retaining just the channel.
    outdoor = learn.observe(world, lesson, row("e"), row("enable", "e"), context=["outdoors"])
    assert query(world)["answers"] == [{"status": "preserved"}, prediction("enable", "d"),
                                       prediction("enable", "d"), {"status": "preserved"}]
    assert learn.withdraw(world, lesson, outdoor) and query(world) == first
    assert learn.unkeep(world, lesson, protect) and query(world) == initial


def test_corrections_have_owners_and_are_bound_to_contents(world):
    lesson = paired(world)
    other = world.s.add_node("Agent", {})
    foreign = world.s.add_node("BindingExclusion", {"owner": other})
    with pytest.raises(InadmissibleEdge):
        world.s.add_edge(lesson, "binding_keep", foreign)
    query = row("from", "q", "q")
    protected = learn.keep(world, lesson, query)
    assert ask(world, lesson, query)["answers"] == [{"status": "preserved"}]
    world.s.set_attr(protected, "before", row("from", "r", "r"))
    assert ask(world, lesson, query)["answers"] == [prediction("to", "q")]
    with pytest.raises(ValueError):
        learn.keep(world, lesson, query, site=False)

def test_whole_values_travel_by_role_and_unit_is_part_of_evidence(world):
    lesson = learn.practice(world, unit="parcel")
    for x, y in [("A123", "dock-a"), ("A124", "dock-b")]:
        learn.observe(world, lesson, row("to", x, y), row("from", y, x))
    query = row("to", "翠", "Ω")
    first = ask(world, lesson, query, row("for", "翠", "Ω"))
    assert first["answers"] == [prediction("from", "Ω", "翠"), {"status": "outside_pattern"}]
    world.s.set_attr(lesson, "unit", None)
    assert ask(world, lesson, query)["answers"][0]["status"] == "uncertain_scope"
    world.s.set_attr(lesson, "unit", "parcel")
    protect = learn.keep(world, lesson, query)
    assert ask(world, lesson, query)["answers"] == [{"status": "preserved"}]
    assert learn.unkeep(world, lesson, protect)
    assert ask(world, lesson, query)["answers"] == first["answers"][:1]
    with pytest.raises(ValueError):
        learn.practice(world, unit="")


def test_a_named_unit_does_not_erase_discarded_fields_or_alias_constraints(world):
    lesson = learn.practice(world, unit="parcel")
    for x, y in [("A123", "a"), ("A124", "b")]:
        learn.observe(world, lesson, row(x, y, y), row("ship", y))
    result = ask(world, lesson, row("A125", "c", "c"), row("B", "c", "c"), row("A126", "c", "d"))
    assert result["answers"][0] == prediction("ship", "c")
    assert [r["status"] for r in result["answers"][1:]] == ["uncertain_scope", "need_contrast"]

def test_learn_text_boundaries_replay_after_reload_and_retract(world, tmp_path):
    lesson = learn.practice(world, unit="receiver")
    for x in ["甲", "乙"]:
        learn.observe(world, lesson, row("monitor", f"値({x})", 25), row("monitor", f"📡[{x}]", 25))
    query = row("monitor", "値(λζ)", 25)
    examples = [query, row("alarm", "値(λζ)", 25), row("monitor", "値(λζ)", 24),
                row("monitor", "値()", 25), row("monitor", "値(λ,ζ)", 25),
                row("monitor", "値(a\0b)", 25), row("monitor", "値(" + "a" * 4100 + ")", 25),
                row("monitor", "📡[λζ]", 25), row("monitor", 5, 25)]
    result = ask(world, lesson, *examples)
    assert result["method"] == "frame"
    assert result["predictions"] == [{"index": 0, "output": row("monitor", "📡[λζ]", 25)}]
    world.save(tmp_path / "saved")
    with closing(WorldAdapter.load(tmp_path / "saved")) as agent:
        assert ask(agent, lesson, *examples) == result
        keep = learn.keep(agent, lesson, query)
        assert ask(agent, lesson, query)["answers"] == [{"status": "preserved"}]
        assert learn.unkeep(agent, lesson, keep)
        bad = learn.observe(agent, lesson, row("monitor", "値(π)", 25), row("monitor", "📡[e]", 25))
        assert ask(agent, lesson, query)["status"] == "unbound_output"
        assert learn.withdraw(agent, lesson, bad)
        assert ask(agent, lesson, *examples) == result


@pytest.mark.parametrize("pairs", [
    [("r(a)", "s(b)"), ("r(b)", "s(a)")],
    [("r(1)", "s(2)"), ("r(3)", "s(4)")],
    [("a", "s[a]"), ("b", "s[b]")],
    [("a|c", "a|d"), ("b|c", "b|d")],
    [("r(a\0)", "s[a\0]"), ("r(b\0)", "s[b\0]")],
    [(1, 2), (2, 3)],
])
def test_reject_noncopying_or_unanchored_text_frames(world, pairs):
    lesson = learn.practice(world, unit="sample")
    for x, y in pairs:
        learn.observe(world, lesson, row(x), row(y))
    result = ask(world, lesson, row("r(c)"), row(4), row("c|c"))
    assert result["status"] == "unbound_output" and not result["predictions"]


def test_do_not_make_a_single_frame_out_of_two_edited_values(world):
    lesson = learn.practice(world, unit="transit")
    for x in ("a", "b"):
        learn.observe(world, lesson, row(f"in({x})", f"near({x})"), row(f"out({x})", f"far({x})"))
    assert ask(world, lesson, row("in(c)", "near(c)"))["status"] == "unbound_output"


def test_tail_insertion_has_to_be_idempotent(world):
    lesson = learn.practice(world, unit="transit")
    for x in ("a", "b"):
        learn.observe(world, lesson, row(f"to({x})"), row(f"to({x}!)"))
    result = ask(world, lesson, row("to(cd)"), row("to(cd!)"))
    assert result["answers"] == [prediction("to(cd!)"), {"status": "outside_pattern"}]

def test_exact_recall_requests_a_contrast_until_role_variation_survives_omitting_one_site(world):
    lesson = learn.practice(world)

    def teach(site, colour):
        return learn.observe(world, lesson, row("cold"), row("heat"), site=site, context=["bay", colour])

    def query():
        contexts = [("bay", name) for name in ("red", "green", "blue", "white")]
        result = learn.request(world, lesson, [row("cold")] * 4, contexts=contexts)
        return world.s.node(result)["attrs"]

    teach("north", "red")
    teach("south", "green")
    first = query()
    assert [item["index"] for item in first["predictions"]] == [0, 1]
    assert first["uncertain"] == [{"index": 2, "novel": [(1, "blue")], "covers": [2, 3]}]
    teach("south", "green")  # reimporting the same site adds no support
    teach("east", "red")
    assert query()["uncertain"] == first["uncertain"]
    more = teach("west", "green")
    assert len(query()["predictions"]) == 4
    assert learn.withdraw(world, lesson, more)
    assert query()["uncertain"] == first["uncertain"]
    decoy = learn.keep(world, lesson, row("warm"), context=["bay", "gold"])
    assert query()["uncertain"] == first["uncertain"]
    assert learn.unkeep(world, lesson, decoy)
    negative = learn.keep(world, lesson, row("cold"), context=["bay", "blue"])
    response = query()
    assert [item["index"] for item in response["predictions"]] == [0, 1, 3]
    assert response["answers"][2] == {"status": "preserved"}
    assert learn.unkeep(world, lesson, negative)
    assert query()["uncertain"] == first["uncertain"]
    teach("coast", "white")
    assert len(query()["predictions"]) == 4


def test_shared_named_part_can_move_between_containers_of_the_same_kind(world):
    lesson = learn.practice(world)
    hammer = ("tool", "hammer")

    def put(site, tray):
        return learn.observe(world, lesson, row("old"), row("new"), site=site, context=[hammer, ("tray", tray)])

    def check():
        contexts = [[hammer, ("tray", "east")], [hammer, ("box", "east")], [hammer],
                    [("tool", "saw"), ("tray", "east")]]
        request = learn.request(world, lesson, [row("old")] * len(contexts), contexts=contexts)
        return world.s.node(request)["attrs"]["answers"]

    put("first", "west")
    put("second", "west")
    assert check()[0]["status"] == "uncertain_scope"
    other = put("third", "north")
    answer, box, missing, changed = check()
    assert answer == prediction("new")
    assert box["status"] == missing["status"] == "new_context"
    assert changed["status"] == "uncertain_scope"
    assert learn.withdraw(world, lesson, other)
    assert check()[0]["status"] == "uncertain_scope"


@pytest.mark.parametrize("inner", [("tool", "hammer"), "id"])
def test_arbitrary_role_variation_still_needs_confirmation(world, inner):
    lesson = learn.practice(world)
    for site in ["A", "B"]:
        learn.observe(world, lesson, row(1), row(2), site=site, context=[inner, "x" + site])
    request = learn.request(world, lesson, [row(1)], contexts=[[inner, "xC"]])
    assert world.s.node(request)["attrs"]["answers"][0]["status"] == "new_context"


def test_named_context_requires_an_identity_and_cannot_replace_a_symbol(world):
    lesson = learn.practice(world)
    for invalid in [("tray", ""), ("tray",), (1, "west"), ["tray", "west"]]:
        with pytest.raises(ValueError, match="role names"):
            learn.observe(world, lesson, row(0), row(1), context=[invalid])
    with pytest.raises(ValueError, match="role names"):
        learn.request(world, lesson, [row(0)], reserved=[[("tray", "west")]])


def test_an_independent_source_can_disprove_a_replicated_context_constraint(world):
    lesson = learn.practice(world)

    def teach(site, origin, mode):
        return learn.observe(world, lesson, row(0), row(1), site=site, source=origin, context=["active", mode])

    def query():
        request = learn.request(world, lesson, [row(0)], contexts=[("active", "idle")])
        return world.s.node(request)["attrs"]["answers"][0]

    teach("one", "benchtop", "fast")
    satellite = teach("one", "remote", "slow")
    assert query()["status"] == "new_context"
    teach("two", "benchtop", "fast")
    assert query() == prediction(1)
    world.s.set_attr(satellite, "source", "benchtop")
    world.s.set_attr(satellite, "site", "three")
    assert query()["status"] == "new_context"
    learn.keep(world, lesson, row(0), context=["inactive", "off"])
    assert query()["status"] == "new_context"
    world.s.set_attr(satellite, "source", "remote")
    assert query() == prediction(1)
    assert learn.withdraw(world, lesson, satellite)
    assert query()["status"] == "uncertain_scope"

def test_stable_outer_fields_allow_copying_the_whole_tail(world):
    lesson = learn.practice(world)
    for sample in ("north", "south"):
        learn.observe(world, lesson, row("bin", f"code-{sample}", "kg"),
                      row("bin", f"rack-code-{sample}", "kg"))
    result = ask(world, lesson, row("bin", "code-east", "kg"),
                 row("bin", "key-east", "kg"), row("base", "code-east", "kg"),
                 row("bin", "code-east", "lb"), row("bin", "rack-code-east", "kg"))
    assert result["method"] == "frame"
    assert result["answers"][0] == prediction("bin", "rack-code-east", "kg")
    assert result["answers"][1:] == [{"status": "outside_pattern"}] * 4


def test_one_sided_field_edit_still_needs_its_outer_context(world):
    for first, end in [("channel", ""), ("", "minutes")]:
        lesson = learn.practice(world)
        for city in ("alpha", "bravo"):
            learn.observe(world, lesson, row(first, "city-" + city, end), row(first, "town-" + city, end))
        assert not ask(world, lesson, row(first, "city-zulu", end))["predictions"]


def test_a_change_inside_a_field_preserves_evidence_of_aliasing(world):
    lesson = learn.practice(world)
    for x in ("item-a", "item-b"):
        learn.observe(world, lesson, row("in", x, x, "end"), row("in", "new-" + x, x, "end"))
    result = ask(world, lesson, row("in", "item-z", "item-z", "end"),
                 row("in", "item-c", "item-d", "end"))
    assert result["answers"][0] == prediction("in", "new-item-z", "item-z", "end")
    assert result["answers"][1]["status"] == "need_contrast"

def test_choice_can_move_a_value_to_different_positions_and_reject_a_new_signal(world, tmp_path):
    lesson = learn.practice(world)

    def arrival(signal, token):
        return [("port", 6), (signal, "flag"), ("parcel", token)]

    def shipment(token):
        return [("parcel", token), ("dock", 7)]

    def storage(token):
        return [("hold", 0), ("parcel", token), ("dock", 6)]

    learn.observe(world, lesson, arrival("immediate", "a"), shipment("a"))
    learn.observe(world, lesson, arrival("delayed", "b"), storage("b"))
    queries = [arrival("immediate", "c"), arrival("delayed", "d"), arrival("unknown", "e"),
               [("port", 7), ("delayed", "flag"), ("parcel", "q")]]
    expected = [{"index": 0, "output": shipment("c")}, {"index": 1, "output": storage("d")}]
    first = ask(world, lesson, *queries)
    assert first["method"] == "choice" and first["predictions"] == expected
    world.save(tmp_path / "checkpoint")
    with closing(WorldAdapter.load(tmp_path / "checkpoint")) as agent:
        assert ask(agent, lesson, *queries) == first
        bad = learn.observe(agent, lesson, arrival("delayed", "g"), shipment("g"))
        assert not ask(agent, lesson, *queries)["predictions"]
        assert learn.withdraw(agent, lesson, bad)
        assert ask(agent, lesson, *queries) == first
        keep = learn.keep(agent, lesson, queries[1])
        assert ask(agent, lesson, *queries)["predictions"] == expected[:1]
        assert learn.unkeep(agent, lesson, keep)
        for pattern in agent.s.neighbours(lesson, "has_binding_pattern"):
            agent.s.set_attr(pattern, "signature", (("field_order", ["unavailable"]),))
        assert not ask(agent, lesson, *queries)["predictions"]


def test_equal_kinds_require_independent_support_for_each_choice(world):
    lesson = learn.practice(world)

    def show(tag, value, code):
        return learn.observe(world, lesson, row("send", tag, value), row(value, code))

    show(1, "red", 10)
    show(2, "blue", 20)
    cases = (row("send", 1, "amber"), row("send", 2, "green"), row("send", 3, "yellow"))
    assert not ask(world, lesson, *cases)["predictions"]
    show(2, "blue", 20)
    show(1, "blue", 10)
    assert not ask(world, lesson, *cases)["predictions"]
    evidence = show(2, "pink", 20)
    result = ask(world, lesson, *cases)
    assert result["method"] == "choice"
    assert result["answers"] == [prediction("amber", 10), prediction("green", 20),
                                 {"status": "outside_pattern"}]
    assert learn.withdraw(world, lesson, evidence)
    assert not ask(world, lesson, *cases)["predictions"]


def mapping(world, old, new, **options):
    lesson = learn.practice(world, **options)
    for item in ("a", "b"):
        learn.observe(world, lesson, row(old, item), row(new, item))
    return lesson


def test_review_joins_distinct_channels_and_never_outvotes_a_dissent(world, tmp_path):
    blue = mapping(world, "port", "blue")
    extra = mapping(world, "port", "blue")
    yellow = mapping(world, "left", "yellow")
    red = mapping(world, "port", "red")
    rows = [row("port", 9), row("right", 4), row("left", 3)]
    checkpoint = tmp_path / "agent"
    world.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as agent:
        request = learn.request(agent, [blue, yellow, extra], rows)
        items = agent.s.node(request)["attrs"]
        assert items["predictions"] == [
            {"index": 0, "output": row("blue", 9)}, {"index": 2, "output": row("yellow", 3)}]
        assert not items["disputes"]
        for lessons in ([blue, extra, yellow, red], [red, yellow, extra, blue]):
            review = learn.request(agent, lessons, rows, document={"digest": "AB"})
            reply = agent.s.node(review)["attrs"]
            assert reply["predictions"] == items["predictions"][1:]
            issue, = reply["disputes"]
            assert issue["index"] == 0
            assert {x["lesson"]: x["output"] for x in issue["objections"]} == {
                blue: row("blue", 9), extra: row("blue", 9), red: row("red", 9)}
            members = agent.s.neighbours(review, "considers_binding")
            assert len(members) == 4
            assert all(agent.s.node(n)["attrs"]["archived"] for n in members)
            assert all(len(agent.s.neighbours(n, "used_binding_pattern")) == 1 for n in members)
            assert agent.s.tick(8) == 0
        example = agent.s.neighbours(red, "binding_example")[0]
        learn.withdraw(agent, red, example)
        withdrawn = learn.request(agent, [blue, red], rows)
        assert not agent.s.node(withdrawn)["attrs"]["predictions"]
        assert agent.s.node(withdrawn)["attrs"]["status"] == "unsupported_review"
        assert agent.s.node(review)["attrs"] == reply


@pytest.mark.parametrize("other", ["unchanged", "preserved", "need_contrast", "uncertain_scope"])
def test_review_withholds_any_objection_and_reports_the_reason(world, other):
    general = mapping(world, "out", "ship")
    second = learn.practice(world)
    for x in ("red", "reed"):
        # Distinguish a matching identity, a protected record, an alias
        # ambiguity and a question about the scope of the examples.
        if other == "need_contrast":
            learn.observe(world, second, row(x, x), row(x))
        else:
            old = "ship" if other == "preserved" else "out"
            new = "out" if other == "unchanged" else "ship"
            learn.observe(world, second, row(old, x), row(new, x))
    candidate = row("out", "red" if other == "unchanged" else "z")
    if other == "preserved":
        learn.keep(world, second, candidate)
    review = learn.request(world, [general, second], [candidate])
    result = world.s.node(review)["attrs"]
    assert not result["predictions"] and result["outcome"] == "needs_clarification"
    problem, = result["disputes"]
    assert {c["decision"] for c in problem["objections"]} == {"prediction", other}


def test_missing_review_rule_does_not_allow_the_first_prediction_to_escape(world):
    lessons = [mapping(world, "a", "b"), mapping(world, "a", "c")]
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_agree"))
    result = learn.request(world, lessons, [row("a", "1")])
    assert world.s.node(result)["attrs"]["status"] == "pending"
    assert "predictions" not in world.s.node(result)["attrs"]
    assert len(world.s.neighbours(result, "considers_binding")) == 2
    # Resume the final rule after an example has been withdrawn.
    learn.withdraw(world, lessons[0], world.s.neighbours(lessons[0], "binding_example")[0])
    world.inner.add_rule(next(r for r in build_seed()["rules"] if r["name"] == "binding_agree"))
    assert world.s.tick(8)
    assert world.s.node(result)["attrs"]["status"] == "unsupported_review"
    assert not world.s.node(result)["attrs"]["predictions"]


def test_a_review_requires_the_same_live_view_and_distinct_members(world):
    one = mapping(world, "a", "b")
    other = mapping(world, "b", "a", unit="signals")
    with pytest.raises(ValueError, match="distinct"):
        learn.request(world, [one, one], [])
    mixed = learn.request(world, [one, other], [row("a", "whistle")])
    assert world.s.node(mixed)["attrs"]["status"] == "unsupported_review"
    foreign = world.s.add_node("BindingPractice", {})
    with pytest.raises(ValueError, match="unknown practice"):
        learn.request(world, [one, foreign], [])


def test_a_question_can_distinguish_an_example_without_assuming_it_applies(world):
    lesson = learn.practice(world, unit="order")
    addition = learn.observe(world, lesson, row("rate", "x"), row("rate", 1, "x"))
    change = learn.observe(world, lesson, row("at", 2), row("by", 2))
    candidates = [row("rate", "q"), row("at", 2), row("at", 8), row("at", 1)]
    def next_question(shown):
        request = learn.request(world, lesson, candidates, introduced=shown)
        result = world.s.node(request)["attrs"]
        assert not result["predictions"] and result["outcome"] == "needs_clarification"
        return result["demonstration"]
    assert next_question([addition, change]) == {"index": 2, "example": 1, "count": 2}
    learn.keep(world, lesson, candidates[2])
    assert next_question([change, addition]) == {"index": 3, "example": 0, "count": 1}
    learn.withdraw(world, lesson, change)
    assert next_question([change, addition]) is None


def test_fraction_of_a_record_obeys_every_shared_container_until_a_counterexample(world):
    lesson = learn.practice(world, unit="shipment")
    learn.observe(world, lesson, row("a", "old"), row("a", "new"), context=["bay", "dock"])
    learn.observe(world, lesson, row("b", "old", 2), row("b", "new", 2), context=["boat", "dock", "bay"])

    def check():
        query = learn.request(world, lesson, [row("q", "old")] * 3,
                              contexts=[("bay", "dock"), ("dock",), ("pier", "dock")])
        return world.s.node(query)["attrs"]

    response = check()
    assert response["predictions"] == [{"index": 0, "output": row("q", "new")}]
    assert response["uncertain"] == [{"index": 1, "roles": ["bay"], "covers": [1, 2]}]
    learn.observe(world, lesson, row(3, "old"), row(3, "new"), context=["dock"])
    assert [item["index"] for item in check()["predictions"]] == [0, 1, 2]


def repetitions(world, unit="signal"):
    lesson = learn.practice(world, unit=unit)
    learn.observe(world, lesson, row("r", 0, 0, 3), row("r", 1, 3))
    learn.observe(world, lesson, row(0, 0, "w", 0, 0), row(1, "w", 1))
    return lesson


def test_repetition_needs_distinct_counts_and_replays_typed_disjoint_matches(world, tmp_path):
    lesson = repetitions(world)
    cases = [row("g", 0, 0, 3, 0, 0, "blue", 0, 0), row(0, 0, 0), row(1, 0, 0),
             row(0), [("label", 0), ("label", 0)], row(*([0, 0, "gap"] * 65))]
    first = ask(world, lesson, *cases)
    assert first["method"] == "repeat"
    assert first["answers"] == [
        prediction("g", 1, 3, 1, "blue", 1), {"status": "multiple_sites", "positions": [0, 1]},
        {"status": "target_present"}, {"status": "outside_pattern"}, {"status": "outside_pattern"},
        {"status": "over_budget"}]
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as agent:
        assert ask(agent, lesson, *cases) == first
        pattern, = agent.s.nodes("BindingPattern")
        agent.s.set_attr(pattern, "signature", (("field_order", ["unrelated"]),))
        assert ask(agent, lesson, cases[0])["answers"] == [{"status": "outside_pattern"}]


def test_repeat_refuses_partial_teaching_competing_outputs_and_missing_unit(world):
    assert not ask(world, repetitions(world, None), row(0, 0))["predictions"]
    lesson = repetitions(world)
    for answer in [row(1, 2, 0, 0), row(1, 2, 3), row(1, 8, 1)]:
        conflict = learn.observe(world, lesson, row(0, 0, 2, 0, 0), answer)
        assert not ask(world, lesson, row(0, 0))["predictions"]
        learn.withdraw(world, lesson, conflict)
    assert ask(world, lesson, row(0, 0))["answers"] == [prediction(1)]
    protected = learn.keep(world, lesson, row(0, 0, 9))
    assert ask(world, lesson, row(0, 0, 9))["answers"] == [{"status": "preserved"}]
    learn.unkeep(world, lesson, protected)


def test_repeat_rechecks_both_new_boundaries(world):
    lesson = learn.practice(world, unit="wave")
    learn.observe(world, lesson, row("a", "b"), row("b", "a"))
    learn.observe(world, lesson, row("a", "b", 7, "a", "b"), row("b", "a", 7, "b", "a"))
    result = ask(world, lesson, row("a", "b", "a", "b"), row("a", "b", 9, "a", "b"))
    assert result["method"] == "repeat"
    assert result["predictions"] == [{"index": 1, "output": row("b", "a", 9, "b", "a")}]


def test_complete_group_limits_the_extent_of_a_repeated_change(world):
    lesson = learn.practice(world, unit="parcel")
    for n in (1, 2):
        before = ["load", "u", "v", 7, "ship"]
        after = ["load", "pair", 7, "ship"]
        learn.observe(world, lesson, row(*(before * n)), row(*(after * n)),
                      groups=[(i * 5 + 1, i * 5 + 4, "pack") for i in range(n)],
                      result_groups=[(i * 4 + 1, i * 4 + 3, "pack") for i in range(n)])

    def probe():
        item = row("other", "u", "v", 7, "transfer")
        groups = [(1, 4, "pack")]
        req = learn.request(world, lesson, [item, item, item, row("u", "v", 8)],
                            groups=[groups, [], [(1, 4, "label")], [(0, 3, "pack")]])
        return world.s.node(req)["attrs"]

    result = probe()
    assert result["method"] == "repeat"
    assert result["predictions"] == [{"index": 0, "output": row("other", "pair", 7, "transfer")}]
    # Lose the observed boundary on the result of a single event.
    # All the neighbours become constraints again.
    world.s.set_attr(world.s.nodes("BindingExample")[0], "result_groups", ())
    assert not probe()["predictions"]


def test_groups_must_describe_the_observed_fields(world):
    lesson = learn.practice(world, unit="parcel")
    for group in [(-1, 1, "a"), (0, 2, "a"), (0, 0, "a"), (0, 1, ""), (False, 1, "a")]:
        with pytest.raises(ValueError, match="half-open"):
            learn.observe(world, lesson, row("old"), row("new"), result_groups=[group])
        with pytest.raises(ValueError, match="half-open"):
            learn.request(world, lesson, [row("old")], groups=[[group]])
    with pytest.raises(ValueError):
        learn.request(world, lesson, [row("old")], groups=[])
    assert not world.s.nodes("BindingExample") and not world.s.nodes("BindingRequest")


@pytest.mark.parametrize(("key", "altered"), [
    ("method", "recall"), ("relation", {}), ("exclusions", frozenset([1])),
    ("status", "pending"), ("name", "another"),
])
def test_mutating_a_replayed_pattern_withdraws_its_authority(world, key, altered, tmp_path):
    first = mapping(world, "dock", "go")
    second = mapping(world, "dock", "go")
    cases = [row("dock", "q")]
    original = learn.request(world, first, cases)
    pattern, = world.s.neighbours(original, "used_binding_pattern")
    world.save(tmp_path / "original")
    world.s.set_attr(pattern, key, altered)
    result = world.s.node(learn.request(world, first, cases))["attrs"]
    assert result["status"] == "stale_pattern" and not result["predictions"]
    combined = world.s.node(learn.request(world, [first, second], cases))["attrs"]
    assert combined["status"] == "unsupported_review" and not combined["predictions"]
    assert world.s.node(original)["attrs"]["predictions"]
    world.save(tmp_path / "changed")
    with closing(WorldAdapter.load(tmp_path / "changed")) as saved:
        request = learn.request(saved, first, cases)
        assert saved.s.node(request)["attrs"]["status"] == "stale_pattern"
    with closing(WorldAdapter.load(tmp_path / "original")) as saved:
        assert ask(saved, first, *cases)["answers"] == [prediction("go", "q")]


def test_insert_an_item_next_to_a_stable_neighbour_without_learning_manifest_length(world):
    lesson = learn.practice(world, unit="manifest")
    anchor = ("kind", 1)

    def load(*parts):
        values, spans = ["load"], []
        for part in parts:
            spans.append((len(values), len(values) + len(part), "item"))
            values.extend([*part, ";"])
        return row(*values), spans

    for n in (2, 3):
        fields, groups = load(anchor, ("id", n))
        result, output = load(("zone", 8), anchor, ("id", n))
        learn.observe(world, lesson, fields, result, groups=groups,
                      result_groups=output, context=["dock"])

    cases = [load(anchor, ("slot", 7, 4)), load(anchor, ("zone", 4)), load(anchor),
             load(("kind", 2)), load(anchor), load(anchor), load(anchor)]
    rows, groups = map(list, zip(*cases, strict=True))
    rows[4][0] = ("value", "dispatch")
    groups[5] = [(1, 3, "summary")]
    request = learn.request(world, lesson, rows, groups=groups, contexts=[["dock"]] * 6 + [["hangar"]])
    result = world.s.node(request)["attrs"]
    assert result["method"] == "insert" and result["status"] == "supported"
    assert result["predictions"] == [
        {"index": 0, "output": load(("zone", 8), anchor, ("slot", 7, 4))[0]},
        {"index": 2, "output": load(("zone", 8), anchor)[0]}]
    assert result["answers"][1] == {"status": "target_present"}
    assert result["answers"][3:6] == [{"status": "outside_pattern"}] * 3
    assert result["uncertain"] == [{"index": 6, "roles": ["dock"], "covers": [6]}]


def mixed(world, order=(0, 1, 2)):
    lesson = learn.practice(world, unit="invoice")
    pairs = [
        ((1, 2), (3, 4, 5)),
        (("eur", 5), ("euro", 5)),
        (("eur", 6), ("euro", 6)),
    ]
    for i in order:
        old, new = pairs[i]
        learn.observe(world, lesson, row(*old), row(*new), site=str(i))
    return lesson


def test_grouping_survives_every_order_and_retains_the_entire_original_evidence(world, tmp_path):
    probes = [row("eur", 7), row(1, 5)]
    for order in itertools.permutations(range(3)):
        lesson = mixed(world, order)
        result = ask(world, lesson, *probes)
        assert result["answers"] == [prediction("euro", 7), {"status": "outside_pattern"}]
        assert result["grouping"] == {"used": ["1", "2"], "other": ["0"], "original": "inconsistent_layout"}
        assert len(world.s.neighbours(lesson, "binding_example")) == 3

    world.save(tmp_path / "before")
    with closing(WorldAdapter.load(tmp_path / "before")) as restored:
        assert ask(restored, lesson, *probes) == result
        other, = [n for n in restored.s.neighbours(lesson, "binding_example")
                  if restored.s.node(n)["attrs"]["site"] == "0"]
        restored.s.set_attr(other, "before", row("eur", 7))
        assert not ask(restored, lesson, *probes)["predictions"]
        restored.s.set_attr(other, "before", row("eur", 5))
        conflict = ask(restored, lesson, *probes)
        assert conflict["status"] == "contradictory_examples"
        assert not conflict["predictions"] and not conflict["grouping"]
        learn.withdraw(restored, lesson, other)
        assert ask(restored, lesson, *probes)["grouping"] is None


def test_unknown_partition_and_protected_site_cannot_be_ignored(world):
    lesson = mixed(world)
    keep = learn.keep(world, lesson, row("eur", 7))
    assert ask(world, lesson, row("eur", 7))["answers"] == [{"status": "preserved"}]
    learn.unkeep(world, lesson, keep)
    # Supply another independently supported group. No preference
    # between two different tasks is inferred from their order.
    for item in ("load", "ship"):
        learn.observe(world, lesson, row(2, item), row(3, item))
    split = ask(world, lesson, row("eur", 7), row(2, "wait"))
    assert not split["grouping"] and not split["predictions"]


def test_group_prefix_limits_a_shared_span_even_when_the_edit_would_fit_outside(world):
    lesson = learn.practice(world, unit="slot")
    learn.observe(world, lesson, row("boat", "red", 1, 2), row("boat", "blue", 1, 2))
    learn.observe(world, lesson, row("boat", 3, "red", 4, 5), row("boat", 3, "blue", 4, 5))
    learn.observe(world, lesson, row("road", 2, "red"), row("road", 3))
    result = ask(world, lesson, row("boat", "red"), row("road", "red"), row("air", "red"))
    assert result["method"] == "span" and result["grouping"]
    assert result["predictions"] == [{"index": 0, "output": row("boat", "blue")}]


def test_only_a_verified_regrouping_can_survive_an_interrupted_tick(world):
    lesson = mixed(world)
    query = learn.request(world, lesson, [row("eur", 7)], steps=2)
    pattern, = world.s.neighbours(lesson, "has_binding_pattern")
    assert world.s.node(pattern)["attrs"]["pending_focus"]
    assert world.s.node(query)["attrs"]["status"] == "pending"
    world.s.set_attr(pattern, "focus", None)
    world.s.tick(12)
    failed = world.s.node(query)["attrs"]
    assert failed["status"] == "stale_pattern" and not failed["predictions"]


def test_reordering_changes_the_literal_delta_but_can_still_form_one_task(world):
    lesson = learn.practice(world, unit="dispatch")
    learn.observe(world, lesson, row("extra", 2), row("different", 4, 5), site="a")
    learn.observe(world, lesson, row("in", 3, 4), row("out", 4, 3), site="b")
    learn.observe(world, lesson, row("in", 5, 6), row("out", 6, 5), site="c")
    query = ask(world, lesson, row("in", 9, 10))
    assert query["grouping"]["used"] == ["b", "c"]
    assert query["answers"] == [prediction("out", 10, 9)]
    # Disappearing and appearing fields still agree, but the
    # observations disagree on which value should travel where.
    learn.observe(world, lesson, row("in", 7, 8), row("out", 7, 8), site="d")
    assert not ask(world, lesson, row("in", 9, 10))["predictions"]


def test_a_literal_pair_and_a_different_compatible_partition_are_a_tie(world):
    lesson = learn.practice(world, unit="billing")
    learn.observe(world, lesson, row(0), row("note"))
    for n in (5, 6):
        learn.observe(world, lesson, row(1, "kg", n), row(1, "lb", n))
    assert ask(world, lesson, row(1, "kg", 10))["predictions"]
    learn.observe(world, lesson, row(1, 2, "kg", 7, 8), row(1, 2, "lb", 8, 7))
    # Possible groupings include both the shorter pair with a
    # fixed replacement and all three unit conversions together.
    answer = ask(world, lesson, row(1, "kg", 10))
    assert not answer["grouping"] and not answer["predictions"]


def dispatch(world):
    lesson = learn.practice(world, unit="parcel")
    for destination in ("one", "two"):
        learn.observe(world, lesson, row("from", 1, destination, 2), row("to", 2, 1, destination),
                      site=destination)
    cases = [row("from", 4, "three", 2), row("from", 1, "four", 5), row("from", 7, "five", 9)]
    return lesson, cases, learn.request(world, lesson, cases)


@pytest.mark.parametrize("choice", ["carry", "fixed"])
def test_one_answer_on_the_most_informative_record_transfers_after_restart(world, tmp_path, choice):
    lesson, cases, first = dispatch(world)
    original = world.s.node(first)["attrs"]
    assert original["outcome"] == "needs_clarification" and not original["predictions"]
    question = original["question"]
    assert question["index"] == 2 and question["positions"] == [1, 3]
    assert question["covers"] == [0, 1, 2]
    assert question["carry"] == row("to", 9, 7, "five")
    assert question["fixed"] == row("to", 2, 1, "five")
    path = tmp_path / "request"
    world.save(path)
    with closing(WorldAdapter.load(path)) as agent:
        new = learn.request(agent, lesson, cases, answer_to=first, choice=choice)
        result = agent.s.node(new)["attrs"]
        assert result["answered"] and result["answered_index"] == 2 and not result.get("question")
        assert agent.s.neighbours(new, "answers_binding") == [first]
        assert len(agent.s.neighbours(lesson, "binding_example")) == 3
        for i, (_, a, b, c) in enumerate(cases):
            right, left = (c[1], a[1]) if choice == "carry" else (2, 1)
            assert result["answers"][i] == prediction("to", right, left, b[1])
        follow = ask(agent, lesson, row("from", 6, "six", 3))
        right, left = (3, 6) if choice == "carry" else (2, 1)
        assert follow["answers"] == [prediction("to", right, left, "six")]
        stale = learn.request(agent, lesson, cases, answer_to=first, choice="keep")
        assert agent.s.node(stale)["attrs"]["status"] == "stale_question"
        assert not agent.s.neighbours(lesson, "binding_keep")


def test_negative_answer_keeps_one_record_and_leaves_another_question(world):
    lesson, cases, first = dispatch(world)
    new = learn.request(world, lesson, cases, answer_to=first, choice="keep")
    result = world.s.node(new)["attrs"]
    assert result["answers"][2] == {"status": "preserved"}
    assert result["question"]["index"] in (0, 1)
    assert result["question"]["covers"] == [result["question"]["index"]]
    assert len(world.s.neighbours(lesson, "binding_example")) == 2
    protected, = world.s.neighbours(lesson, "binding_keep")
    assert world.s.node(protected)["attrs"]["before"] == cases[2]
    # A partial match to a negative is not a candidate for positive labelling.
    overlap = ask(world, lesson, row("from", 7, "different", 9))
    assert not overlap.get("question") and overlap["exceptions"]


@pytest.mark.parametrize("damage", ["evidence", "withdrawn", "question", "proof", "unit", "case",
                                    "role", "group", "document", "lesson", "pattern", "signature", "choice"])
def test_interrupted_answer_is_rechecked_before_recording_evidence(world, damage):
    lesson, cases, first = dispatch(world)
    pattern, = world.s.neighbours(first, "used_binding_pattern")
    if damage == "lesson":
        lesson, _, _ = dispatch(world)
    if damage == "case":
        cases[2] = row("from", 0, "five", 9)
    extra = {"role": dict(contexts=[(), (), ("elsewhere",)]), "group": dict(groups=[(), (), ((1, 2, "n"),)]),
             "document": dict(document={"path": "other"})}
    reply = learn.request(world, lesson, cases, answer_to=first, choice="carry", steps=0,
                          **extra.get(damage, {}))
    example = world.s.neighbours(lesson, "binding_example")[0]
    if damage == "evidence":
        world.s.set_attr(example, "site", "other")
    elif damage == "withdrawn":
        learn.withdraw(world, lesson, example)
    elif damage == "unit":
        world.s.set_attr(lesson, "unit", "new")
    elif damage == "question":
        question = world.s.node(first)["attrs"]["question"]
        world.s.set_attr(first, "question", dict(question, carry=row("bad")))
    elif damage == "proof":
        world.s.set_attr(first, "question_proof", None)
    elif damage == "pattern":
        world.s.set_attr(pattern, "method", "span")
    elif damage == "signature":
        world.s.set_attr(pattern, "signature", None)
    elif damage == "choice":
        world.s.set_attr(reply, "choice", "maybe")
    before = world.s.neighbours(lesson, "binding_example")
    world.s.tick(32)
    assert world.s.node(reply)["attrs"]["status"] == "stale_question"
    assert before == world.s.neighbours(lesson, "binding_example")
    assert not world.s.neighbours(lesson, "binding_keep")


@pytest.mark.parametrize(("choice", "rule"), [("carry", "binding_teach_answer"), ("keep", "binding_preserve_answer")])
def test_no_host_fallback_when_the_answer_rule_is_missing(world, choice, rule):
    lesson, cases, first = dispatch(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    result = learn.request(world, lesson, cases, answer_to=first, choice=choice)
    assert world.s.node(result)["attrs"]["status"] == "answering"
    assert len(world.s.neighbours(lesson, "binding_example")) == 2
    assert not world.s.neighbours(lesson, "binding_keep")


def test_repeated_constants_and_dropped_fields_have_no_unambiguous_choice(world):
    for before, after in (([1, 1], [1]), ([1], [1, 1]), ([1], [2])):
        lesson = learn.practice(world, unit="package")
        for x in ("a", "b"):
            learn.observe(world, lesson, row(x, *before), row(*after, x))
        result = ask(world, lesson, row("c", 3, *before[1:]))
        assert not result["predictions"] and not result.get("question")


def test_an_answer_in_a_mixed_lesson_cannot_be_left_out_of_the_group(world, tmp_path):
    lesson = learn.practice(world, unit="dispatch")
    learn.observe(world, lesson, row("west", "east"), row("north", "south", 4), site="other")
    anchors = [learn.observe(world, lesson, row("from", 1, x, 2), row("out", 2, 1, x), site=x)
               for x in ("one", "two")]
    cases = [row("from", 7, "five", 9)]
    first = learn.request(world, lesson, cases)
    second = learn.request(world, lesson, cases, answer_to=first, choice="fixed")
    result = world.s.node(second)["attrs"]
    assert result["grouping"]["used"] == ["", "one", "two"]
    assert result["answers"] == [prediction("out", 2, 1, "five")]
    answer, = [n for n in world.s.neighbours(lesson, "binding_example") if world.s.node(n)["attrs"].get("alongside")]
    assert world.s.node(answer)["attrs"]["alongside"] == frozenset(anchors)
    path = tmp_path / "course"
    world.save(path)
    with closing(WorldAdapter.load(path)) as agent:
        fresh = row("from", 5, "next", 4)
        assert ask(agent, lesson, fresh)["answers"] == [prediction("out", 2, 1, "next")]
        learn.withdraw(agent, lesson, anchors[0])
        # An otherwise plausible replacement pair cannot appropriate the answer.
        learn.observe(agent, lesson, row("from", 1, "other", 2), row("out", 2, 1, "other"))
        assert not ask(agent, lesson, fresh)["predictions"]
        learn.withdraw(agent, lesson, answer)
        again = ask(agent, lesson, fresh)
        assert again["question"]["before"] == fresh and not again["predictions"]


def test_a_fixed_output_explains_only_the_discard_the_teacher_reviewed(world):
    lesson = learn.practice(world, unit="parcel")
    for x in ("id-1", "id-2"):
        learn.observe(world, lesson, row("from", "abc", x, "zone-A"), row("to", "abc", x))
    cases = [row("from", "def", "id-3", "zone-A")]
    query = learn.request(world, lesson, cases)
    answer = learn.request(world, lesson, cases, answer_to=query, choice="fixed")
    assert world.s.node(answer)["attrs"]["answered"]
    example, = [n for n in world.s.neighbours(lesson, "binding_example") if world.s.node(n)["attrs"].get("alongside")]
    assert world.s.node(example)["attrs"]["fixed_positions"] == [1]
    new = row("from", "fresh", "other", "zone-A")
    assert ask(world, lesson, new)["answers"] == [prediction("to", "abc", "other")]
    world.s.set_attr(example, "fixed_positions", [])
    assert ask(world, lesson, new)["answers"][0]["status"] == "uncertain_scope"
    world.s.set_attr(example, "fixed_positions", [1])
    learn.observe(world, lesson, row("from", "abc", "id-4", "zone-B"), row("to", "abc", "id-4"))
    outside = row("from", "fresh", "id-5", "another")
    assert ask(world, lesson, outside)["answers"][0]["status"] == "uncertain_scope"


def extension_example(world, missing=None):
    lesson = learn.practice(world, unit="catalogue")
    for i, name in enumerate(("apple", "pear")):
        tail = ["north"] if not i else ["west", "east"]
        before = row("goods", "fruit", 0, name, *tail)
        after = row("goods", "fruit", 0, "ripe", 0, name, *tail)
        groups = [(0, 2, "class"), (0, 4, "item"), (4, len(before), "zones")]
        result = [(0, 2, "class"), (0, 4, "subclass"), (0, 6, "item"), (6, len(after), "zones")]
        if i and missing is not None:
            if missing == "multiple":
                result.append((0, 4, "alternative"))
            elif missing == "different":
                result[1] = (0, 4, "other")
            else:
                result.pop(missing)
        learn.observe(world, lesson, before, after, groups=groups, result_groups=result)
    return lesson


def test_learn_an_extension_with_a_variable_continuation_and_three_group_boundaries(world, tmp_path):
    lesson = extension_example(world)
    case = row("goods", "fruit", 0, "peach", "west", "south", "east")
    shape = [(0, 2, "class"), (0, 4, "item"), (4, 7, "zones")]
    samples = [shape, shape[1:], shape[:-1], shape[:2] + [(4, 6, "zones")], shape + [(0, 2, "wrong")]]
    cases = [case] * len(samples)
    query = learn.request(world, lesson, cases, groups=samples)
    result = world.s.node(query)["attrs"]
    expected = prediction("goods", "fruit", 0, "ripe", 0, "peach", "west", "south", "east")
    assert result["answers"] == [expected] + [{"status": "outside_pattern"}] * 4
    learn.keep(world, lesson, case)
    query = learn.request(world, lesson, [case], groups=[shape])
    assert world.s.node(query)["attrs"]["answers"] == [{"status": "preserved"}]
    world.save(tmp_path / "catalogue")
    with closing(WorldAdapter.load(tmp_path / "catalogue")) as agent:
        other = row("goods", "fruit", 0, "plum", "west", "south", "east")
        fresh = learn.request(agent, lesson, [other], groups=[shape])
        assert agent.s.node(fresh)["attrs"]["answers"][0]["status"] == "uncertain_exception"
        example = agent.s.neighbours(lesson, "binding_example")[0]
        agent.s.set_attr(example, "groups", ())
        missing = learn.request(agent, lesson, [other], groups=[shape])
        assert agent.s.node(missing)["attrs"]["status"] == "need_insertion_context"


@pytest.mark.parametrize("missing", [0, 1, 2, 3, "multiple", "different"])
def test_a_shared_start_alone_does_not_authorise_extension(world, missing):
    lesson = extension_example(world, missing)
    case = row("goods", "fruit", 0, "peach", "west")
    query = learn.request(world, lesson, [case], groups=[[(0, 2, "class"), (0, 4, "item"), (4, 5, "zones")]])
    result = world.s.node(query)["attrs"]
    assert result["status"] == "need_insertion_context" and not result["predictions"]


def delivery(world, mode=None):
    lesson = learn.practice(world, unit="delivery")
    for i, (color, items) in enumerate([("red", [1, 2]), ("blue", [4, 5, 7])]):
        before = row("box", color, "begin", 0, *items)
        after = row("box", color, "begin", 0, "label", color, 0, *items)
        groups = [(0, len(before), "box"), (2, len(before), "contents")]
        result = [(0, len(after), "box"), (2, len(after), "contents"), (4, 6, "label")]
        if i and mode is not None:
            if mode == "unbound":
                after[5] = ("value", "green")
            elif mode == "ambiguous":
                result.append((4, 6, "tag"))
            elif mode == "header":
                after[1] = ("value", "other")
            else:
                result.pop(mode)
        learn.observe(world, lesson, before, after, groups=groups, result_groups=result)
    return lesson


def test_introduce_a_bound_group_only_at_the_locations_requested(world, tmp_path):
    lesson = delivery(world)
    cases = [row("box", color, "begin", 0, 7, 9, 4, 2) for color in ("white", "grey")]
    shapes = [[(0, 8, "box"), (2, 8, "contents")]] * 2
    first = learn.request(world, lesson, cases, groups=shapes)
    ask_for_site = world.s.node(first)["attrs"]
    assert ask_for_site["method"] == "lead" and ask_for_site["outcome"] == "needs_clarification"
    assert [site["index"] for site in ask_for_site["locations"]] == [0, 1]
    assert not ask_for_site["predictions"]
    path = tmp_path / "request"
    world.save(path)
    with closing(WorldAdapter.load(path)) as restored:
        def selected(groups=shapes):
            q = learn.request(restored, lesson, cases, groups=groups, document={"targets": [1]})
            return restored.s.node(q)["attrs"]

        expected = row("box", "grey", "begin", 0, "label", "grey", 0, 7, 9, 4, 2)
        assert selected()["predictions"] == [{"index": 1, "output": expected}]
        assert not selected([shapes[0], [(0, 8, "box"), (2, 8, "other")]])["predictions"]
        keep = learn.keep(restored, lesson, cases[1])
        assert not selected()["predictions"]
        learn.unkeep(restored, lesson, keep)
        assert selected()["predictions"]
        first = restored.s.neighbours(lesson, "binding_example")[0]
        restored.s.set_attr(first, "result_groups", ())
        assert not selected()["predictions"]


@pytest.mark.parametrize("mode", [0, 1, 2, "header", "ambiguous", "unbound"])
def test_a_requested_position_is_not_enough_for_a_new_statement(world, mode):
    lesson = delivery(world, mode)
    case = row("box", "grey", "begin", 0, 5, 1)
    query = learn.request(world, lesson, [case], groups=[[(0, 6, "box"), (2, 6, "contents")]],
                          document={"targets": [0]})
    result = world.s.node(query)["attrs"]
    assert not result["predictions"] and not result["locations"]
    if mode == "unbound":
        assert result["status"] == "replay_failed"


@pytest.mark.parametrize("choice", ["use", "keep"])
def test_remembered_response_needs_a_fresh_confirmation_in_a_new_role(world, tmp_path, choice):
    lesson = learn.practice(world)
    for site in ("one", "two"):
        learn.observe(world, lesson, row("north"), row("return"), site=site, context=["dock", "arrival"])
    cases = [row("north"), row("north")]
    inputs = dict(contexts=[["bay", "arrival"], ["bay", "arrival"]])
    original = learn.request(world, lesson, cases, **inputs)
    saved = world.s.node(original)["attrs"]
    assert not saved["predictions"] and saved["question"]["use"] == row("return")
    assert saved["question"]["index"] == 0 and saved["question"]["covers"] == [0, 1]
    world.save(tmp_path / "checkpoint")
    with closing(WorldAdapter.load(tmp_path / "checkpoint")) as agent:
        def submit(value):
            answer = learn.request(agent, lesson, cases, **inputs, answer_to=original, choice=value)
            return agent.s.node(answer)["attrs"]

        for invalid in ("carry", "fixed"):
            assert submit(invalid)["status"] == "stale_question"
        reply = submit(choice)
        assert reply["answered_index"] == 0
        expected = prediction("return") if choice == "use" else {"status": "preserved"}
        assert reply["answers"] == [expected, expected]
        assert submit(choice)["status"] == "stale_question"
        assert not agent.s.node(original)["attrs"]["predictions"]


def test_partial_overlap_with_an_exception_cannot_be_confirmed(world):
    lesson = learn.practice(world)
    for site in ("one", "two"):
        learn.observe(world, lesson, row("north"), row("return"), site=site, context=["dock", "arrival"])
    learn.keep(world, lesson, row("north"), context=["bay", "inspection"])
    question = learn.request(world, lesson, [row("north")], contexts=[["bay", "delivery"]])
    result = world.s.node(question)["attrs"]
    assert not result.get("question") and not result["predictions"]
    assert result["answers"][0]["status"] == "uncertain_exception"


def test_use_is_not_a_choice_between_fixed_and_carried_values(world):
    lesson, cases, first = dispatch(world)
    attempt = learn.request(world, lesson, cases, answer_to=first, choice="use")
    assert world.s.node(attempt)["attrs"]["status"] == "stale_question"
    assert len(world.s.neighbours(lesson, "binding_example")) == 2


@pytest.mark.parametrize(("roles", "index", "covers"), [
    ([["ship", "red"], ["bay", "blue"]], 0, [0]),
    ([["bay", "blue"], ["ship", "red"]], 0, [0]),
    ([["ship", "red"], ["bay", "blue"], ["road", "green"]], 1, [1, 2]),
    ([["bay", "blue"], ["ship", "red"], ["ship", "grey"]], 1, [1, 2]),
])
def test_context_question_prefers_coverage_then_presentation_order(world, roles, index, covers):
    lesson = learn.practice(world)
    for site, colour in [("first", "blue"), ("second", "green")]:
        learn.observe(world, lesson, row("north"), row("return"), site=site, context=["ship", colour])
    first = learn.request(world, lesson, [row("north")] * len(roles), contexts=roles)
    result = world.s.node(first)["attrs"]
    assert not result["predictions"]
    prompt = result["question"]
    assert prompt["index"] == index and prompt["covers"] == covers


def one_dispatch(world, before=("from", "a", "b"), after=("to", "b", "a"), site="one"):
    lesson = learn.practice(world, unit="dispatch")
    example = learn.observe(world, lesson, row(*before), row(*after), site=site)
    return lesson, example


def test_one_example_can_teach_a_second_but_cannot_release_a_prediction(world, tmp_path):
    lesson, first = one_dispatch(world)
    cases = [row("from", "a", "d"), row("from", "c", "d"), row("from", "e", "f")]
    doc = {"sites": ["two", "three", "four"]}
    request = learn.request(world, lesson, cases, document=doc)
    initial = world.s.node(request)["attrs"]
    assert initial["status"] == "need_distinct_examples" and not initial["predictions"]
    prompt = initial["question"]
    assert prompt["trial"] and prompt["index"] == 1 and prompt["covers"] == [0, 1, 2]
    assert prompt["use"] == row("to", "d", "c")
    world.save(tmp_path / "checkpoint")
    with closing(WorldAdapter.load(tmp_path / "checkpoint")) as agent:
        def submit(value):
            reply = learn.request(agent, lesson, cases, document=doc, answer_to=request, choice=value)
            return agent.s.node(reply)["attrs"]

        for invalid in ("carry", "fixed"):
            assert submit(invalid)["status"] == "stale_question"
        assert agent.s.neighbours(lesson, "binding_example") == [first]
        answer = submit("use")
        assert answer["answered_index"] == 1 and answer["status"] == "supported"
        assert answer["predictions"] == [dict(index=i, output=row("to", y, x))
                                         for i, (x, y) in enumerate([("a", "d"), ("c", "d"), ("e", "f")])]
        assert submit("use")["status"] == "stale_question"
        assert ask(agent, lesson, row("from", "p", "q"))["answers"] == [prediction("to", "q", "p")]
        assert learn.withdraw(agent, lesson, first)
        assert not ask(agent, lesson, row("from", "p", "q"))["predictions"]


@pytest.mark.parametrize(("before", "after", "case"), [
    (("from", 1, 1), ("to", 1), row("from", 2, 3)),
    (("from", 1), ("to", 1, 1), row("from", 2)),
    (("from", 1), ("to", 1), row("other", 2)),
    (("from", 1), ("to", 1), [("value", "from"), ("kind", 2)]),
    ((1, 2), (2, 1), row(3, 4)),
    ((1, 2), (1, 2), row(1, 2)),
])
def test_no_question_about_ambiguous_sources_missing_cues_or_unrelated_shapes(world, before, after, case):
    lesson, _ = one_dispatch(world, before, after)
    request = learn.request(world, lesson, [case], document={"sites": ["two"]})
    result = world.s.node(request)["attrs"]
    assert not result["predictions"] and not result["question"]


@pytest.mark.parametrize(("site", "other"), [("", "two"), ("one", ""), ("one", "one")])
def test_a_second_example_needs_a_distinct_address(world, site, other):
    lesson, _ = one_dispatch(world, site=site)
    query = learn.request(world, lesson, [row("from", "c", "d")], document={"sites": [other]})
    assert not world.s.node(query)["attrs"]["question"]


@pytest.mark.parametrize("damage", ["signature", "withdraw", "rule", "offer", "keep"])
def test_trial_respects_evidence_withdrawal_and_a_negative_example(world, damage):
    lesson, example = one_dispatch(world)
    cases = [row("from", "c", "d"), row("from", "c", "e"), row("from", "f", "g")]
    doc = {"sites": ["two", "three", "four"], "targets": [1, 2]}
    first = learn.request(world, lesson, cases, document=doc)
    prompt = world.s.node(first)["attrs"]["question"]
    assert prompt["index"] == 1 and prompt["covers"] == [1, 2]
    if damage == "withdraw":
        learn.withdraw(world, lesson, example)
    elif damage == "signature":
        pattern, = world.s.neighbours(first, "used_binding_pattern")
        world.s.set_attr(pattern, "signature", None)
        query = learn.request(world, lesson, cases, document=doc)
        assert not world.s.node(query)["attrs"]["question"]
    elif damage == "offer":
        world.s.set_attr(first, "question", {**prompt, "use": row("to", "c", "e")})
    elif damage == "rule":
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_teach_answer"))
    submitted = learn.request(world, lesson, cases, document=doc, answer_to=first,
                              choice="keep" if damage == "keep" else "use")
    attrs = world.s.node(submitted)["attrs"]
    if damage == "keep":
        assert len(world.s.neighbours(lesson, "binding_keep")) == 1
        assert not attrs["predictions"]
        assert ask(world, lesson, cases[1])["answers"][0]["status"] == "preserved"
        again = learn.request(world, lesson, cases, document={"sites": doc["sites"]})
        new = world.s.node(again)["attrs"]
        assert new["question"]["covers"] == [2]
        assert [item["index"] for item in new["exceptions"]] == [0]
    else:
        assert attrs["status"] == ("answering" if damage == "rule" else "stale_question")
    assert len(world.s.neighbours(lesson, "binding_example")) == int(damage != "withdraw")


@pytest.mark.parametrize("choice", ["use", "keep", "withdraw", "changed"])
def test_confirm_one_displaced_field_and_show_the_original_offset_too(world, tmp_path, choice):
    lesson, example = one_dispatch(world, ("card", "blue", 5), ("card", "pink", 5))
    cases = [[("other", "loose"), ("value", "blue"), ("value", 4)],
             row("item", 0, "blue", 6), row("blue", "blue"), row("blue", "pink"),
             row(1, "blue", 2, 3), row(*range(128), "blue")]
    # The last one would match the learned span. It exceeded the
    # question's budget so the answer must not release that site.
    doc = {"sites": list("abcdef")}
    request = learn.request(world, lesson, cases, document=doc)
    initial = world.s.node(request)["attrs"]
    prompt = initial["question"]
    assert not initial["predictions"] and prompt["trial"] and prompt["moved"]
    assert prompt["index"] == 1 and prompt["covers"] == [0, 1, 4]
    assert prompt["use"] == row("item", 0, "pink", 6)
    world.save(tmp_path / "checkpoint")
    with closing(WorldAdapter.load(tmp_path / "checkpoint")) as other:
        if choice == "withdraw":
            learn.withdraw(other, lesson, example)
        if choice == "changed":
            cases[1][-1] = ("value", 8)
        key = "keep" if choice == "keep" else "use"
        answer = learn.request(other, lesson, cases, document=doc, answer_to=request, choice=key)
        result = other.s.node(answer)["attrs"]
        if choice == "keep":
            assert not result["predictions"] and other.s.neighbours(lesson, "binding_keep")
        elif choice == "use":
            assert result["method"] == "span" and result["answer_scope"] == {0, 1, 4}
            assert result["predictions"] == [
                dict(index=0, output=[("other", "loose"), ("value", "pink"), ("value", 4)]),
                dict(index=1, output=prompt["use"]), dict(index=4, output=row(1, "pink", 2, 3))]
        else:
            assert result["status"] == "stale_question" and not result.get("answered")


@pytest.mark.parametrize(("before", "after", "alternative"), [
    (row("a", "a"), row("a", "b"), row(2, 3, "a")),
    (row("a", "b"), row("b", "b"), row(2, 3, "a")),
    (row("a"), [("other", "b")], row(3, "a")),
    (row("a"), row("b"), row("a", "a")),
    (row("a"), row("b"), row("b", "a")),
    (row("a"), row("b"), [("other", "a"), ("value", 4)]),
])
def test_a_local_question_requires_an_isolated_same_kind_exchange(world, before, after, alternative):
    lesson = learn.practice(world)
    learn.observe(world, lesson, before, after, site="one")
    handle = learn.request(world, lesson, [alternative], document={"sites": ["two"]})
    assert not world.s.node(handle)["attrs"]["question"]


def test_reserved_values_apply_to_both_sides_of_a_transfer_and_survive_a_restart(world, tmp_path):
    lesson, _ = one_dispatch(world, ("cargo", "copper"), ("cargo", "silver"))
    cases = [row("floor", 2, "copper"), row("bay", 1, "copper"), row("item", "blue", "copper")]
    doc = {"sites": ["front", "end", "side"]}
    limits = [(), ("copper",), ("silver",)]
    request = learn.request(world, lesson, cases, document=doc, reserved=limits)
    initial = world.s.node(request)["attrs"]
    assert initial["question"]["covers"] == [0] and not initial["predictions"]
    assert [ex["index"] for ex in initial["exceptions"]] == [1, 2]
    assert initial["archived"] and not initial["environments"] and not initial["reservations"]
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as agent:
        def confirm(names):
            query = learn.request(agent, lesson, cases, document=doc, reserved=names, answer_to=request, choice="use")
            return agent.s.node(query)["attrs"]

        assert confirm([("silver",), *limits[1:]])["status"] == "stale_question"
        assert confirm(limits)["predictions"] == [dict(index=0, output=row("floor", 2, "silver"))]
        fresh = learn.request(agent, lesson, cases, reserved=limits)
        supported = agent.s.node(fresh)["attrs"]
        assert [a["status"] for a in supported["answers"]] == [
            "prediction", "uncertain_exception", "uncertain_exception"]
        assert ask(agent, lesson, *cases)["answers"] == [
            prediction("floor", 2, "silver"), prediction("bay", 1, "silver"), prediction("item", "blue", "silver")]


def test_a_reserved_source_cannot_teach_a_free_exchange(world):
    lesson = learn.practice(world)
    first = learn.observe(world, lesson, row("entry", "red"), row("entry", "grey"), site="A", reserved=["red"])
    options = dict(document={"sites": ["B"]})
    query = learn.request(world, lesson, [row("red", "box", 2)], **options)
    result = world.s.node(query)["attrs"]
    assert not result["question"] and result["exceptions"] == [dict(index=0, reasons="reserved")]
    world.s.set_attr(first, "reserved", frozenset())
    query = learn.request(world, lesson, [row("red", "box", 2)], **options)
    assert world.s.node(query)["attrs"]["question"]["use"] == row("grey", "box", 2)
    with pytest.raises(ValueError):
        learn.request(world, lesson, [row(1)], reserved=[])


def add_pair(agent, lesson, number, material, *, label="add", alternative=None):
    return learn.observe(agent, lesson, row(number, "package"), row(number, "label", material, "package"),
                         site=f"pack{number}", follow_site=f"box{number}",
                         follow=(row(2 * number, "box"), row(2 * number, material, label,
                                                            alternative or material, "box")))


def linked_request(agent, lesson, *, trigger=None, select=(0, 1, 2), cases=None):
    cases = [row(5, "box"), row(10, "jar"), row(7, "paper", "box")] if cases is None else cases
    return learn.request(agent, lesson, cases, document=None if select is None else {"targets": select},
                         trigger=trigger or (row(3, "package"), row(3, "label", "paper", "package")))


@pytest.mark.parametrize("profile", [(), CORE_SEEDS, CODING_SEEDS])
def test_an_edit_can_be_the_input_of_a_different_edit(tmp_path, profile):
    with closing(WorldAdapter(seeds=profile)) as agent:
        lesson = learn.practice(agent, linked=True)
        add_pair(agent, lesson, 10, "tin")
        assert agent.s.node(linked_request(agent, lesson))["attrs"]["status"] == "need_distinct_examples"
        second = add_pair(agent, lesson, 20, "wool")
        request = linked_request(agent, lesson, select=None)
        result = agent.s.node(request)["attrs"]
        assert not result["predictions"] and result["method"] == "linked"
        assert [a["status"] for a in result["answers"]] == ["select_site", "outside_pattern", "target_present"]
        pattern, = agent.s.neighbours(request, "used_binding_pattern")
        agent.save(tmp_path / "taught")

    with closing(WorldAdapter.load(tmp_path / "taught")) as agent:
        preview = linked_request(agent, lesson)
        assert agent.s.neighbours(preview, "used_binding_pattern") == [pattern]
        prediction, = agent.s.node(preview)["attrs"]["predictions"]
        assert prediction == {"index": 0, "output": row(5, "paper", "add", "paper", "box")}
        assert agent.s.tick(5) == 0
        assert not agent.s.node(linked_request(agent, lesson, select=(1,)))["attrs"]["predictions"]
        bad = add_pair(agent, lesson, 30, "wool", label="remove")
        blocked = agent.s.node(linked_request(agent, lesson))["attrs"]
        assert blocked["status"] == "contradictory_examples" and not blocked["predictions"]
        assert learn.withdraw(agent, lesson, bad)
        assert agent.s.node(linked_request(agent, lesson))["attrs"]["predictions"] == [prediction]
        assert learn.withdraw(agent, lesson, second)
        assert not agent.s.node(linked_request(agent, lesson))["attrs"]["predictions"]
        assert agent.s.node(preview)["attrs"]["predictions"] == [prediction]


def test_the_second_operation_depends_on_its_teacher_and_both_observations(world):
    lessons = []
    for label in ("remove", "record"):
        lesson = learn.practice(world, linked=True)
        lessons.append(lesson)
        add_pair(world, lesson, 1, "tin", label=label)
        example = add_pair(world, lesson, 2, "wool", label=label)
        result = world.s.node(linked_request(world, lesson))["attrs"]
        assert result["predictions"] == [dict(index=0, output=row(5, "paper", label, "paper", "box"))]
    with closing(WorldAdapter(seeds=())) as other:
        with pytest.raises(ValueError, match="unknown practice"):
            linked_request(other, lessons[-1])
        with pytest.raises(ValueError, match="unknown practice"):
            add_pair(other, lessons[-1], 3, "paper")
        assert not other.s.nodes("BindingRequest") and not other.s.nodes("BindingExample")
    world.s.set_attr(example, "follow", (row(4, "box"), row(4, "unexpected", "box")))
    assert not world.s.node(linked_request(world, lessons[-1]))["attrs"]["predictions"]
    assert world.s.node(linked_request(world, lessons[0]))["attrs"]["predictions"]


@pytest.mark.parametrize("problem", ["repeat", "unbound", "roles", "loss", "not_linked", "constant"])
def test_incomplete_or_unrelated_correspondences_do_not_license_a_followup(world, problem):
    lesson = learn.practice(world, linked=problem != "not_linked")
    for x, material in [(1, "tin"), (2, "wool")]:
        if problem == "repeat":
            material = "tin"
        start, end = row(x, "package"), row(x, "label", material, "package")
        follow = (row(x, "box"), row(x, material, "box"))
        if problem == "roles" and x == 2:
            follow = (row(x, "box"), row("wool", x, "box"))
        elif problem == "unbound":
            follow = (row(x, "box"), row(x, x + 9, "box"))
        elif problem == "constant":
            follow = (row(x, "box"), row(x, "fixed", "box"))
        elif problem == "loss":
            end = row(x, material)
        learn.observe(world, lesson, start, end, follow=follow)
    attrs = world.s.node(linked_request(world, lesson))["attrs"]
    assert not attrs.get("predictions") and attrs["status"] not in {"pending", "supported"}


def test_a_selected_destination_still_requires_a_fresh_input_and_matching_boundaries(world):
    lesson = learn.practice(world, linked=True)
    for x, material in [(1, "tin"), (2, "wool")]:
        add_pair(world, lesson, x, material)
    for start, end in [(row(9, "jar"), row(9, "label", "ink", "jar")),
                       (row(9, "package"), row(9, "mark", "ink", "package")),
                       (row(9, "package"), row(9, "label", 9, "package")),
                       (row(9, "package"), row(9, "label", "ink"))]:
        attrs = world.s.node(linked_request(world, lesson, trigger=(start, end)))["attrs"]
        assert not attrs["predictions"] and attrs["status"] == "unmatched_change"
    learn.keep(world, lesson, row(5, "box"))
    assert not world.s.node(linked_request(world, lesson))["attrs"]["predictions"]


def test_a_value_can_change_role_but_two_possible_origins_need_another_pair(world):
    lesson = learn.practice(world, linked=True)

    def supply(n, title, caption):
        learn.observe(world, lesson, row(n, "item"), row(n) + [("title", title), ("caption", caption)] + row("item"),
                      follow=(row(n + 1, "box"), row(n + 1) + [("print", title)] + row("box")))

    for n, name in enumerate(("ink", "steel")):
        supply(n, name, name)

    def propose(title, caption, target=None):
        trigger = (row(4, "item"), row(4) + [("title", title), ("caption", caption)] + row("item"))
        req = linked_request(world, lesson, trigger=trigger, cases=[target or row(5, "box")], select=[0])
        return world.s.node(req)["attrs"]

    assert propose("mix", "mix")["predictions"][0]["output"] == row(5) + [("print", "mix")] + row("box")
    uncertain = propose("black", "white")
    assert not uncertain["predictions"] and uncertain["status"] == "unmatched_change"
    supply(2, "brown", "paper")
    assert propose("black", "white")["predictions"][0]["output"] == row(5) + [("print", "black")] + row("box")
    assert not propose("black", "white", [("print", "black")] + row(5, "box"))["predictions"]


def package_lesson(agent, action="add", *, unit=None):
    lesson = learn.practice(agent, linked=True, unit=unit)
    add_pair(agent, lesson, 1, "tin", label=action)
    second = add_pair(agent, lesson, 2, "wool", label=action)
    return lesson, second


def test_find_paired_lessons_from_the_change_without_a_practice_id(world, tmp_path):
    miss = world.s.node(linked_request(world, None))["attrs"]
    assert miss["status"] == "no_matching_lesson" and not miss["selected"]
    assert not world.s.nodes("BindingPractice")
    paired(world)
    matching, _ = package_lesson(world)
    duplicate, _ = package_lesson(world)
    package_lesson(world, "reserve", unit="shop")
    other = learn.practice(world, linked=True)
    for n, value in enumerate(["a", "b"]):
        learn.observe(world, other, row(n, "note"), row(n, "new", value, "note"),
                      follow=(row(n, "file"), row(n, value, "file")))
    state = tmp_path / "lessons"
    world.save(state)
    with closing(WorldAdapter.load(state)) as agent:
        candidates = agent.s.node(linked_request(agent, None, select=None))["attrs"]
        assert candidates["selected"] == [matching, duplicate]
        assert candidates["locations"] == [{"status": "select_site", "index": 0}]
        assert not candidates["predictions"] and candidates["outcome"] == "needs_clarification"
        agreed = linked_request(agent, None)
        result = agent.s.node(agreed)["attrs"]
        assert result["selected"] == candidates["selected"] and result["outcome"] == "preview"
        assert result["predictions"] == [{"index": 0, "output": row(5, "paper", "add", "paper", "box")}]
        assert not result["cases"] and not result["disputes"]
        assert all(agent.s.node(m)["attrs"]["archived"] for m in agent.s.neighbours(agreed, "considers_binding"))
        wrong, second = package_lesson(agent, "remove")
        contested = agent.s.node(linked_request(agent, None))["attrs"]
        assert not contested["predictions"] and contested["outcome"] == "needs_clarification"
        dispute, = contested["disputes"]
        assert {c["lesson"] for c in dispute["objections"]} == {matching, duplicate, wrong}
        assert learn.withdraw(agent, wrong, second)
        assert agent.s.node(linked_request(agent, None))["attrs"]["predictions"] == result["predictions"]
        learn.keep(agent, matching, row(5, "box"))
        kept = agent.s.node(linked_request(agent, None))["attrs"]
        assert not kept["predictions"] and kept["disputes"]
        assert agent.s.node(agreed)["attrs"] == result
        assert agent.s.tick(8) == 0


@pytest.mark.parametrize("rule", ["binding_find_links", "binding_consider_link", "binding_agree"])
def test_missing_recall_rules_leave_no_patch_and_a_new_dissent_invalidates_selection(world, rule):
    original, _ = package_lesson(world)
    assert world.s.tick(20)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    request = linked_request(world, None)
    stopped = world.s.node(request)["attrs"]
    assert not stopped.get("predictions") and not stopped.get("outcome")
    assert bool(world.s.neighbours(request, "considers_binding")) == (rule == "binding_agree")
    other, _ = package_lesson(world, "undo")
    world.inner.add_rule(next(r for r in build_seed()["rules"] if r["name"] == rule))
    assert world.s.tick(64)
    done = world.s.node(request)["attrs"]
    assert done["outcome"] == "needs_clarification" and not done["predictions"]
    if rule == "binding_find_links":
        assert done["selected"] == [original, other] and done["disputes"]
    else:
        assert done["status"] == "unsupported_review"


def test_shared_recall_never_truncates_disagreeing_lessons(world):
    for _ in range(16):
        package_lesson(world)
    assert world.s.node(linked_request(world, None))["attrs"]["outcome"] == "preview"
    package_lesson(world, "refuse")
    refused = linked_request(world, None)
    result = world.s.node(refused)["attrs"]
    assert result["status"] == "too_many_linked_lessons" and len(result["selected"]) == 17
    assert not result.get("predictions") and not result["cases"]
    assert not world.s.neighbours(refused, "considers_binding")
    with pytest.raises(ValueError, match="change"):
        learn.request(world, None, [row("box")])


@pytest.mark.parametrize("at_start,glue", [(True, " "), (False, "·"), (False, ""), (True, " ／ ")])
def test_a_change_can_supply_part_of_a_value_in_another_record(world, tmp_path, at_start, glue):
    def combine(old, new):
        return glue.join((new, old) if at_start else (old, new))

    lesson = learn.practice(world, linked=True)
    for name, prior, value, noise in [("sail", "wind", "water", "road"), ("車", "海", "山", "川")]:
        learn.observe(world, lesson, row(name, "key"), row(name, value, noise, "key"),
                      follow=(row("set", name, prior, "end"), row("set", name, combine(prior, value), "end")))
    assert world.s.tick(8)
    state = tmp_path / "lesson"
    world.save(state)
    with closing(WorldAdapter.load(state)) as restored:
        target = row("set", "map", "rose", "end")
        result = row("set", "map", combine("rose", "赤"), "end")
        cases = [row("set", "road", "rose", "end"), target, result, row("set", "map", 3, "end")]
        trigger = row("map", "key"), row("map", "赤", "wood", "key")
        asked = learn.request(restored, None, cases, trigger=trigger)
        answer = restored.s.node(asked)["attrs"]
        assert answer["selected"] == [lesson]
        assert answer["locations"] == [dict(index=1, status="select_site")] and not answer["predictions"]

        def select(before, sites=(0, 1, 2, 3)):
            node = learn.request(restored, lesson, cases, trigger=before, document={"targets": sites})
            return restored.s.node(node)["attrs"]["predictions"]

        assert not select(trigger, (0, 2, 3))
        assert select(trigger) == [dict(index=1, output=result)]
        assert not select((trigger[0], row("map", 4, "wood", "key")))
        assert not select((trigger[0], row("map", "", "wood", "key")))
        learn.keep(restored, lesson, target)
        assert not select(trigger)


@pytest.mark.parametrize("fault,reason", [
    ("alias", "need_unique_join"), ("order", "need_unique_join"), ("glue", "need_unique_join"),
    ("key", "no_shared_key"), ("column", "need_additions"), ("opposite", "contradictory_examples"),
])
def test_an_unexplained_join_is_never_a_lesson(world, fault, reason):
    lesson = learn.practice(world, linked=True)
    for i, (name, old, color) in enumerate([("map", "rose", "red"), ("pack", "fir", "green")]):
        key = name if fault != "key" else "missing" + name
        noise = color if fault == "alias" else "other" + name
        new = old + ("+" if i and fault == "glue" else "-") + color
        if fault == "order" and i:
            new = color + "-" + old
        after = row("set", key, new, "end")
        if fault == "column" and i:
            after = row("set", key + "-" + color, old, "end")
        for result in ([after, row("set", key, old + "+" + color, "end")] if fault == "opposite" and i else [after]):
            learn.observe(world, lesson, row(name, "key"), row(name, color, noise, "key"),
                          follow=(row("set", key, old, "end"), result))
    trigger = row("path", "key"), row("path", "yellow", "gold", "key")
    request = learn.request(world, lesson, [row("set", "path", "oak", "end")],
                            trigger=trigger, document={"targets": [0]})
    reply = world.s.node(request)["attrs"]
    assert not reply["predictions"] and reply["status"] == reason


def key_lesson(agent, label="show", offset=0):
    lesson = learn.practice(agent, linked=True)
    for i, value in enumerate(["oak", "pine"], offset):
        learn.observe(agent, lesson, row(i, "map"), row(i, value, "map"),
                      follow=(row(i, "tray"), row(i, label, value, "tray")))
    return lesson


def test_keyed_edits_need_one_distinct_live_destination_per_change(world):
    first = key_lesson(world)
    second = key_lesson(world, offset=4)
    blue, red = (row(8, "map"), row(8, "blue", "map")), (row(9, "map"), row(9, "red", "map"))
    tray = row(8, "tray")
    rows = [row(9, "tray"), row(9, "other"), tray]
    changes = [blue, red]

    def run(cases=rows, requests=changes):
        batch = learn.request(world, None, cases, changes=requests, document={"digest": "fresh"})
        result = world.s.node(batch)["attrs"]
        assert not result["cases"] and world.s.tick(8) == 0
        return result

    expected = [{"index": 2, "output": row(8, "show", "blue", "tray")},
                {"index": 0, "output": row(9, "show", "red", "tray")}]
    result = run()
    assert result["outcome"] == "preview" and result["selected"] == [first, second]
    assert result["predictions"] == expected
    assert run(requests=changes[::-1])["predictions"] == expected[::-1]
    overlap = run(requests=[blue, blue])
    assert overlap["status"] == "overlapping_destinations" and not overlap["predictions"]
    for cases, cause, triggers in [
        (rows[:-1], "no_destination", changes), (rows + [tray], "multiple_destinations", changes),
        (rows + [row("blue", 8, "tray")], "multiple_destinations", changes),
        (rows, "no_matching_lesson", [(row(8, "map"), row(8, "blue", "tint", "map")), red]),
    ]:
        refused = run(cases, triggers)
        assert not refused["predictions"] and refused["links"][0]["reason"] == cause
        assert refused["outcome"] == "needs_clarification"
    kept = learn.keep(world, first, tray)
    protected = run()
    assert not protected["predictions"] and protected["links"][0]["reason"] == "withheld"
    assert learn.unkeep(world, first, kept)
    key_lesson(world, "hide")
    dissent = run()
    assert not dissent["predictions"] and {a["reason"] for a in dissent["links"]} == {"withheld"}


def test_unique_position_without_a_shared_key_requires_explicit_selection(world):
    package_lesson(world)
    trigger = row(3, "package"), row(3, "label", "paper", "package")
    node = learn.request(world, None, [row(5, "box")], changes=[trigger])
    result = world.s.node(node)["attrs"]
    assert not result["predictions"] and result["links"][0]["reason"] == "no_shared_key"
    for options in [dict(changes=[]), dict(changes=[trigger] * 17), dict(changes=[trigger], trigger=trigger),
                    dict(changes=[trigger], document={"targets": [0]})]:
        with pytest.raises(ValueError):
            learn.request(world, None, [], **options)


@pytest.mark.parametrize("change", ["withdraw", "new", "untouched"])
def test_batch_revalidates_finished_reviews_before_releasing_an_edit(world, change):
    lesson = key_lesson(world)
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_require_keys"))
    query = learn.request(world, None, [row(9, "tray")], changes=[(row(9, "map"), row(9, "grey", "map"))],
                          document={"digest": "one"})
    review, = world.s.neighbours(query, "checks_binding")
    assert world.s.node(review)["attrs"]["outcome"] == "preview" and not world.s.node(query)["attrs"].get("predictions")
    if change == "withdraw":
        learn.withdraw(world, lesson, world.s.neighbours(lesson, "binding_example")[0])
    if change == "new":
        key_lesson(world, "hide")
    world.inner.add_rule(next(r for r in build_seed()["rules"] if r["name"] == "binding_require_keys"))
    assert world.s.tick(20)
    result = world.s.node(query)["attrs"]
    if change == "untouched":
        assert result["outcome"] == "preview" and result["predictions"]
    else:
        assert result["outcome"] == "needs_clarification" and not result["predictions"]
        assert result["links"][0]["reason"] == "stale_review"


def inner_lesson(agent):
    lesson = learn.practice(agent, unit="page")
    for a, b in [(1, 2), (3, 4)]:
        learn.observe(agent, lesson, row("port", a, "in", b), row("ship", b, a),
                      groups=[(0, 4, "page"), (0, 2, "left"), (2, 4, "right")],
                      result_groups=[(0, 3, "page"), (0, 3, "result")], context=["counter"])
    return lesson


def test_a_complete_sequence_inside_an_unfamiliar_record_has_an_exact_new_layout(world, tmp_path):
    lesson = inner_lesson(world)
    state = tmp_path / "training"
    world.save(state)
    material = row("top", "port", 5, "in", 8, "end")
    layout = [(0, 6, "page"), (0, 1, "top"), (1, 3, "left"), (3, 5, "right"), (5, 6, "bottom")]
    with closing(WorldAdapter.load(state)) as agent:
        def run(inside=True, choose=True, context="counter"):
            request = learn.request(agent, lesson, [material], within=inside, groups=[layout],
                                    contexts=[(context,)], document={"targets": [0]} if choose else None)
            return agent.s.node(request)["attrs"]

        assert not run(inside=False)["predictions"]
        unconfirmed = run(choose=False)
        assert unconfirmed["outcome"] == "needs_clarification" and not unconfirmed["predictions"]
        assert unconfirmed["windows"] == [{"index": 0, "window": {"start": 1, "end": 5}}]
        wrong = run(context="table")
        assert not wrong["predictions"] and wrong["uncertain"]
        result = run()
        assert result["predictions"] == [{"index": 0, "output": row("top", "ship", 8, 5, "end")}]
        assert result["windows"][0]["window"]["groups"] == (
            (0, 5, "page"), (0, 1, "top"), (1, 4, "result"), (4, 5, "bottom"))
        learn.keep(agent, lesson, row("port", 5, "in", 8), context=["counter"])
        assert not run()["predictions"]
        assert agent.s.tick(8) == 0


def test_partial_nested_and_competing_groups_cannot_be_confirmed_by_address(world):
    lesson = inner_lesson(world)
    piece = row("port", 7, "in", 8)
    item = row("outer") + piece
    root = (0, 5, "page")
    children = [(1, 3, "left"), (3, 5, "right")]

    def request(body, shape):
        query = learn.request(world, lesson, [body], within=True, groups=[shape],
                              contexts=[["counter"]], document={"targets": [0]})
        return world.s.node(query)["attrs"]

    assert request(item, [root, *children])["predictions"]
    for invalid in [[], children, [(0, 5, "other"), *children], [root, *children, (0, 3, "overlap")],
                    [root, (1, 5, "nested"), *children], [root, children[0]], [root, *children[::-1]],
                    [root, (1, 3, "wrong"), children[1]]]:
        assert not request(item, invalid)["predictions"]
    wrong = list(item)
    wrong[2] = ("different", 7)
    assert not request(wrong, [root, *children])["predictions"]
    repeat = [root, *children]
    repeat[0] = (0, 9, "page")
    result = request(item + piece, repeat + [(5, 7, "left"), (7, 9, "right")])
    assert not result["predictions"] and result["ambiguous"] == [{"index": 0, "positions": [1, 5]}]
    assert not request(item + row("ship", 8, 7), [(0, 8, "page"), *children])["predictions"]
    with pytest.raises(ValueError):
        learn.request(world, None, [item], changes=[(item, piece)], within=True)


def shipping_price(world):
    lesson = learn.practice(world)
    pair = [(1, 3, "charge")]
    example = learn.observe(world, lesson, row("basket", "cost", 2), row("basket", "cost", 3),
                            site="a", groups=pair, result_groups=pair)
    cases = [row("units", 2, "cost", 2), row("days", 2, "cost", 2, "end"),
             row("fee", 2, "cost", 2), row("cost", 2, "cost", 2), row("cost", 2)]
    info = dict(document={"sites": list("bcdef")},
                groups=[[(2, 4, "charge")], [(2, 4, "charge")], [(2, 4, "note")],
                        [(0, 2, "charge"), (2, 4, "charge")], [(0, 2, "charge")]])
    request = learn.request(world, lesson, cases, **info)
    return lesson, example, cases, info, request


def test_a_repeated_value_needs_the_same_complete_named_part_after_restart(world, tmp_path):
    lesson, example, cases, info, request = shipping_price(world)
    details = world.s.node(request)["attrs"]
    assert not details["predictions"]
    prompt = details["question"]
    assert prompt["part"] == dict(group="charge", before=row("cost", 2), after=row("cost", 3))
    assert prompt["use"] == row("units", 2, "cost", 3) and prompt["covers"] == [0, 1, 4]
    world.save(tmp_path / "post")
    with closing(WorldAdapter.load(tmp_path / "post")) as other:
        answer = learn.request(other, lesson, cases, **info, answer_to=request, choice="use")
        result = other.s.node(answer)["attrs"]
        assert result["status"] == "supported" and result["method"] == "span"
        assert result["predictions"] == [dict(index=0, output=prompt["use"]),
                                         dict(index=1, output=row("days", 2, "cost", 3, "end")),
                                         dict(index=4, output=row("cost", 3))]
        new = row("cost", 2, "units", 2)
        query = [new, new, new, new, row("cost", 3)]
        attrs = dict(groups=[[], [(0, 2, "charge")], [(0, 2, "other")],
                             [(0, 3, "charge")], [(0, 2, "charge")]])
        handle = learn.request(other, lesson, query, **attrs)
        assert other.s.node(handle)["attrs"]["predictions"] == [
            dict(index=1, output=row("cost", 3, "units", 2))]
        learn.withdraw(other, lesson, example)
        handle = learn.request(other, lesson, query, **attrs)
        assert not other.s.node(handle)["attrs"]["predictions"]
        # A different teacher's otherwise suitable example cannot
        # revive an answer to a withdrawn demonstration.
        learn.observe(other, lesson, row("order", "cost", 2), row("order", "cost", 3),
                      site="g", groups=[(1, 3, "charge")], result_groups=[(1, 3, "charge")])
        handle = learn.request(other, lesson, query, **attrs)
        assert not other.s.node(handle)["attrs"]["predictions"]


@pytest.mark.parametrize("change", ["keep", "withdraw", "role", "after", "scope"])
def test_a_named_trial_needs_live_scope_and_both_examples(world, change):
    lesson, example, cases, info, request = shipping_price(world)
    if change == "role":
        info["groups"][0] = [(2, 4, "note")]
    elif change == "after":
        world.s.set_attr(example, "result_groups", [(1, 3, "note")])
    elif change == "withdraw":
        learn.withdraw(world, lesson, example)
    elif change == "scope":
        prompt = world.s.node(request)["attrs"]["question"]
        world.s.set_attr(request, "question", {**prompt, "covers": [0, 1, 2, 4]})
    choice = "keep" if change == "keep" else "use"
    answer = learn.request(world, lesson, cases, **info, answer_to=request, choice=choice)
    result = world.s.node(answer)["attrs"]
    assert not result.get("predictions")
    if choice == "use":
        assert result["status"] == "stale_question" and not result.get("answered")
    else:
        assert result["answered"] and world.s.neighbours(lesson, "binding_keep")


@pytest.mark.parametrize("change", ["confirm", "keep", "destroy_role", "withdraw"])
def test_one_value_can_replace_multiple_fields_in_the_same_role(world, change):
    lesson = learn.practice(world)
    role = ("ticket", "route")
    initial = learn.observe(world, lesson, row("via", "a", "b"), row("via", "fast"), site="p",
                            groups=[(1, 3, role)], result_groups=[(1, 2, role)])
    inputs = [row("from", "a", "b"), row("a", "b", "today", 7), row("a", "b", "notes"),
              row("special", "a", "b", 4), row("a", "b", "a", "b")]
    options = dict(groups=[[(1, 3, role)], [(0, 2, role)], [(0, 2, ("ticket", "note"))],
                           [(1, 3, ("package", "route"))], [(0, 2, role), (2, 4, role)]],
                   document={"sites": list("qrstu")})
    handle = learn.request(world, lesson, inputs, **options)
    start = world.s.node(handle)["attrs"]
    assert not start["predictions"]
    question = start["question"]
    assert question["covers"] == [0, 1] and question["part"]["group"] == role
    assert question["boundary"] == (1, 2, role)
    if change == "withdraw":
        learn.withdraw(world, lesson, initial)
    if change == "destroy_role":
        world.s.set_attr(initial, "result_groups", [(1, 2, ("ticket", "other"))])
    choice = "keep" if change == "keep" else "use"
    answer = learn.request(world, lesson, inputs, **options, answer_to=handle, choice=choice)
    result = world.s.node(answer)["attrs"]
    if change == "confirm":
        assert result["predictions"] == [dict(index=0, output=row("from", "fast")),
                                         dict(index=1, output=row("fast", "today", 7))]
    else:
        assert not result.get("predictions")
        assert bool(result.get("answered")) == (change == "keep")


def single_page(world):
    lesson = learn.practice(world, unit="page")
    example = learn.observe(world, lesson, row("port", 1, "in", 2), row("ship", 2, 1, 2),
                            groups=[(0, 4, "page"), (0, 2, "left"), (2, 4, "right")],
                            result_groups=[(0, 4, "page"), (0, 4, "tag")],
                            context=["desk"], source="book", site="book:1")
    return lesson, example


def inspect_page(world, lesson, before, *, inside=True, answer=None, choice=None, groups=None):
    layout = [(0, 6, "page"), (0, 1, "top"), (1, 3, "left"), (3, 5, "right"), (5, 6, "bottom")]
    return learn.request(world, lesson, [before], within=inside, contexts=[("desk",)], groups=[groups or layout],
                         document={"targets": [0], "sites": ["shelf:4"]}, answer_to=answer, choice=choice)


def test_one_inner_example_can_only_ask_and_the_reply_teaches_a_small_record(world, tmp_path):
    lesson, _ = single_page(world)
    page = row("top", "port", 5, "in", 8, "end")
    answer = row("top", "ship", 8, 5, 8, "end")
    query = inspect_page(world, lesson, page)
    first = world.s.node(query)["attrs"]
    assert first["question"]["use"] == answer and not first["predictions"]
    assert first["question"]["fragment"]["before"] == page[1:5]
    world.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as agent:
        confirmed = inspect_page(agent, lesson, page, answer=query, choice="use")
        assert agent.s.node(confirmed)["attrs"]["predictions"] == [{"index": 0, "output": answer}]
        examples = [agent.s.node(n)["attrs"] for n in agent.s.neighbours(lesson, "binding_example")]
        assert len(examples) == 2 and all(len(ex["before"]) == 4 for ex in examples)
        repeated = inspect_page(agent, lesson, page, answer=query, choice="keep")
        assert agent.s.node(repeated)["attrs"]["status"] == "stale_question"
        agent.save(tmp_path / "learned")
    with closing(WorldAdapter.load(tmp_path / "learned")) as agent:
        more = row("intro", "port", 6, "in", 9, "stop")
        third = agent.s.node(inspect_page(agent, lesson, more))["attrs"]
        assert third["predictions"] == [{"index": 0, "output": row("intro", "ship", 9, 6, 9, "stop")}]
        assert agent.s.tick(8) == 0
    with closing(WorldAdapter.load(tmp_path / "asked")) as agent:
        decline = inspect_page(agent, lesson, page, answer=query, choice="keep")
        assert agent.s.node(decline)["attrs"]["answered"]
        kept, = agent.s.neighbours(lesson, "binding_keep")
        assert agent.s.node(kept)["attrs"]["before"] == page[1:5]
        again = inspect_page(agent, lesson, row("next") + page[1:])
        assert not agent.s.node(again)["attrs"]["question"]
        assert not agent.s.node(again)["attrs"]["predictions"]


@pytest.mark.parametrize("damage", ["mode", "rule", "question", "evidence", "group", "source", "fixed"])
def test_one_inner_answer_rechecks_its_proof(world, damage):
    lesson, example = single_page(world)
    page = row("top", "port", 5, "in", 8, "end")
    query = inspect_page(world, lesson, page)
    if damage == "rule":
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_teach_answer"))
    if damage == "evidence":
        world.s.set_attr(example, "after", row("ship", 2, 2, 1))
    if damage == "source":
        page[0] = ("value", "other")
    if damage == "question":
        question = world.s.node(query)["attrs"]["question"]
        question["fragment"]["use"] = row("unrelated")
        world.s.set_attr(query, "question", question)
    attempt = inspect_page(world, lesson, page, inside=damage != "mode", answer=query,
                           groups=[(0, 6, "page")] if damage == "group" else None,
                           choice="fixed" if damage == "fixed" else "use")
    attrs = world.s.node(attempt)["attrs"]
    assert attrs["status"] == ("answering" if damage == "rule" else "stale_question")
    assert not attrs.get("predictions") and not attrs.get("answered")
    assert len(world.s.neighbours(lesson, "binding_example")) == 1


@pytest.mark.parametrize("damage", ["none", "root", "retained", "missing", "overlap", "rule"])
def test_graph_isolates_whole_groups_before_induction_or_declines(world, damage):
    lesson = learn.practice(world, unit="page")
    old = row("origin", "port", 1, "in", 2, "done")
    new = row("origin", "ship", 2, 1, "done")
    before = [(0, 6, "page"), (0, 1, "top"), (1, 3, "left"), (3, 5, "right"), (5, 6, "bottom")]
    after = [(0, 5, "page"), (0, 1, "top"), (1, 4, "result"), (4, 5, "bottom")]
    if damage == "root":
        after[0] = (0, 5, "list")
    if damage == "retained":
        after[-1] = (4, 5, "table")
    if damage == "missing":
        before = []
    if damage == "overlap":
        after.append((3, 5, "crosses"))
    if damage == "rule":
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_isolate"))
    sample = learn.observe(world, lesson, old, new, groups=before, result_groups=after,
                           isolate=True, site="p1", source="book")
    request = learn.request(world, lesson, [old], groups=[before], within=True)
    response = world.s.node(request)["attrs"]
    data = world.s.node(sample)["attrs"]
    assert not response.get("predictions")
    if damage == "rule":
        assert not world.s.neighbours(lesson, "has_binding_pattern")
        assert response["status"] == "pending"
    elif damage == "none":
        assert data["before"] == old[1:5] and data["after"] == new[1:4]
        assert data["frame"] == {"valid": True, "left": 1, "right": 1}
        assert data["groups"] == ((0, 4, "page"), (0, 2, "left"), (2, 4, "right"))
        assert data["result_groups"] == ((0, 3, "page"), (0, 3, "result"))
        assert response["status"] == "need_distinct_examples"
    else:
        assert response["status"] == "need_complete_sequence" and not data["frame"]["valid"]
        assert data["before"] == old and data["after"] == new and not response["question"]


def shipment(to):
    return row("ship", to, "now")


def shipping_label(to, destination=None):
    return row("ship", "via", f"deliver  {destination or to} now", to, "now")


@pytest.mark.parametrize("choice", ["carry", "fixed", "keep"])
def test_one_label_needs_an_answer_before_another_word_can_be_inserted(world, tmp_path, choice):
    lesson = learn.practice(world, unit="dispatch")
    example = learn.observe(world, lesson, shipment("Hull"), shipping_label("Hull"), site="A")
    cases = [shipment(n) for n in ("Leeds", "York", "Paris", "Lima", "now", "via")]
    settings = dict(document={"sites": list("BCDEFG"), "targets": [0, 1, 2, 4, 5]},
                    reserved=[(), ("via",), (), (), (), ()])
    first = learn.request(world, lesson, cases, **settings)
    initial = world.s.node(first)["attrs"]
    prompt = initial["question"]
    assert prompt["word"] and prompt["covers"] == [0, 2] and not initial["predictions"]
    assert prompt["carry"] == shipping_label("Leeds")
    assert prompt["fixed"] == shipping_label("Leeds", "Hull")
    assert initial["exceptions"] == [dict(index=1, reasons="reserved")]
    world.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as reviewer:
        def submit(value):
            reply = learn.request(reviewer, lesson, cases, **settings, answer_to=first, choice=value)
            return reviewer.s.node(reply)["attrs"]

        assert submit("use")["status"] == "stale_question"
        result = submit(choice)
        assert submit(choice)["status"] == "stale_question"
        reviewer.save(tmp_path / "answered")
    with closing(WorldAdapter.load(tmp_path / "answered")) as agent:
        if choice == "keep":
            assert not result["predictions"] and result["question"]["covers"] == [2]
            assert ask(agent, lesson, cases[0])["answers"] == [{"status": "preserved"}]
            return
        fixed = "Hull" if choice == "fixed" else None
        assert result["method"] == ("record" if fixed else "word")
        assert result["predictions"] == [dict(index=0, output=shipping_label("Leeds", fixed)),
                                         dict(index=2, output=shipping_label("Paris", fixed))]
        later = learn.request(agent, lesson, [shipment("Oslo"), *cases[:2]], reserved=[(), (), ("via",)])
        answer = agent.s.node(later)["attrs"]
        assert answer["predictions"] == [dict(index=0, output=shipping_label("Oslo", fixed)),
                                         dict(index=1, output=shipping_label("Leeds", fixed))]
        assert answer["exceptions"] == [dict(index=2, reasons="reserved")]
        assert learn.withdraw(agent, lesson, example)
        assert not ask(agent, lesson, shipment("Oslo"))["predictions"]


@pytest.mark.parametrize("reverse", [False, True])
def test_word_insertion_is_checked_against_every_pair_and_its_surroundings(world, reverse):
    lesson = learn.practice(world, unit="dispatch")
    for name in sorted(("Lima", "Hull", "Paris"), reverse=reverse):
        learn.observe(world, lesson, shipment(name), shipping_label(name), context=["express"])
    samples = ["York", "York", "deliver", "ship", "via", "New York", "now", "x\0y", "é", 3]
    contexts = [("express",), (), *[("express",)] * (len(samples) - 2)]
    query = learn.request(world, lesson, list(map(shipment, samples)), contexts=contexts)
    result = world.s.node(query)["attrs"]
    assert result["method"] == "word" and result["status"] == "supported"
    assert result["predictions"] == [dict(index=0, output=shipping_label("York"))]
    assert result["uncertain"][0]["index"] == 1
    assert all(x["status"] == "outside_pattern" for x in result["answers"][2:])
    wrong = learn.observe(world, lesson, shipment("Paris"), shipping_label("Paris", "Hull"))
    rejected = ask(world, lesson, shipment("York"))
    assert rejected["status"] == "contradictory_examples" and not rejected["predictions"]
    assert learn.withdraw(world, lesson, wrong)
    learn.observe(world, lesson, shipment("Rome"), shipping_label("Rome", "Hull"))
    query = learn.request(world, lesson, [shipment("York")], contexts=[("express",)])
    assert not world.s.node(query)["attrs"]["predictions"]


@pytest.mark.parametrize("extras", [
    ("carton orange",), ("cart.",), ("cart",), ("load cart cart",), ("load cart", "cart"),
    ("load cart", "check cart"), ("load cart\0",), ("load Cart",), ("load\tcart",),
])
def test_word_must_be_a_unique_complete_part_of_one_new_field(world, extras):
    lesson, _ = one_dispatch(world, ("send", "cart"), ("send", "cart", *extras))
    query = learn.request(world, lesson, [row("send", "box")], document={"sites": ["two"]})
    assert not world.s.node(query)["attrs"]["question"]


@pytest.mark.parametrize("reason", ["two fields", "repeated", "unit", "stale", "withdrawn"])
def test_single_word_offer_depends_on_its_exact_input_and_observation(world, reason):
    lesson = learn.practice(world, unit=None if reason == "unit" else "parcel")
    name = "handle" if reason == "repeated" else "cart"
    observation = learn.observe(world, lesson, row("handle", name), row("handle", name, f"load {name}"), site="A")
    cases = [row("ship" if reason == "two fields" else "handle", "box")]
    document = {"sites": ["B"]}
    offer = learn.request(world, lesson, cases, document=document)
    q = world.s.node(offer)["attrs"]["question"]
    if reason in ("stale", "withdrawn"):
        assert q["word"]
        if reason == "stale":
            world.s.set_attr(offer, "question", dict(q, carry=row("other")))
        else:
            assert learn.withdraw(world, lesson, observation)
        result = learn.request(world, lesson, cases, document=document, answer_to=offer, choice="carry")
        assert world.s.node(result)["attrs"]["status"] == "stale_question"
    else:
        assert not q


def test_comparing_ranges_keeps_the_larger_context_of_a_nearby_record(world, tmp_path):
    before = row("send", "paper", "north", ";", "send", "cloth", "north")
    after = row("send", "paper", "fragile", "north", ";", "send", "cloth", "north")
    ranges = dict(parcel=[(0, 3), (4, 7)], goods=[(0, 2), (4, 6)], region=[(1, 3), (5, 7)])
    updated = dict(parcel=[(0, 4), (5, 8)], goods=[(0, 3), (5, 7)], region=[(1, 4), (6, 8)])
    for order in itertools.permutations(ranges):
        original = {k: ranges[k] for k in order}
        node = learn.compare_ranges(world, before, after, original=original, revised=updated)
        data = world.s.node(node)["attrs"]
        assert data["selection"] == dict(status="selected", unit="parcel", alternatives=["parcel"],
                                          width=3, nearest=1, peers=1, size=2)
        assert all(data[key] is None for key in ("before", "after", "original", "revised"))
    # If two equally supported views point at different records,
    # decline to choose. Aliases of exactly the same spans can agree.
    ranges.pop("parcel")
    updated.pop("parcel")
    check = learn.compare_ranges(world, before, after, original=ranges, revised=updated)
    result = world.s.node(check)["attrs"]["selection"]
    assert result == dict(status="ambiguous_unit", alternatives=["goods", "region"])
    for catalog in (ranges, updated):
        catalog.pop("region")
        catalog["labels"] = catalog.pop("goods")
        catalog["contents"] = catalog["labels"]
    check = learn.compare_ranges(world, before, after, original=ranges, revised=updated, steps=0)
    assert not world.s.node(check)["attrs"].get("selection")
    world.save(tmp_path / "pending")
    with closing(WorldAdapter.load(tmp_path / "pending")) as agent:
        agent.s.tick(max_steps=5)
        result = agent.s.node(check)["attrs"]["selection"]
        assert result["unit"] == "contents" and result["alternatives"] == ["contents", "labels"]


@pytest.mark.parametrize("fault", ["extra", "moved", "role", "cue", "second change", "absent", "empty", "too large"])
def test_comparing_ranges_requires_complete_consistent_boundaries_and_a_similar_peer(world, fault):
    before = row("a", "b", "c", "a", "b", "c", "end")
    after = row("a", "B", "c", "a", "b", "c", "end")
    original, revised = {"packet": [(0, 3), (3, 6)]}, {"packet": [(0, 3), (3, 6)]}
    if fault == "extra":
        revised["packet"].append((6, 7))
    elif fault == "moved":
        revised["packet"][1] = (4, 7)
    elif fault == "role":
        before[4] = after[4] = ("other", "b")
    elif fault == "cue":
        before[4] = after[4] = ("value", "other")
    elif fault == "second change":
        after[6] = ("value", "stop")
    elif fault == "absent":
        revised = {"other": revised["packet"]}
    elif fault == "empty":
        original = revised = {}
    else:
        before = row(*range(129), *range(129))
        after = before.copy()
        after[0] = ("value", "other")
        original = revised = {"packet": [(0, 129), (129, 258)]}
    node = learn.compare_ranges(world, before, after, original=original, revised=revised)
    assert world.s.node(node)["attrs"]["selection"]["status"] == "need_unit"


@pytest.mark.parametrize("ranges", [{"": [(0, 1)]}, {"a": [(-1, 2)]}, {"b": [(0, 2), (1, 4)]},
                                    {"a": [(0, 5)]}, {"a": [(2, 3), (0, 2)]}, {"b": [(False, 3)]}])
def test_views_must_describe_in_order_occurrences(world, ranges):
    with pytest.raises(ValueError):
        learn.compare_ranges(world, row(1, 2, 3, 4), row(5, 2, 3, 4), original={}, revised=ranges)
    assert not world.s.nodes("BindingView")


def routing(world, *, reverse=False):
    lesson = learn.practice(world, unit="shipment", instructed=True)
    examples = []
    for old, new, parcel in (("cold", "freeze", "carrots"), ("hot", "oven", "beans")):
        a, b = (new, old) if reverse else (old, new)
        examples.append(learn.observe(world, lesson, row(old, parcel), row(new, parcel),
                                      instruction=f"miv {a} dar {b}"))
    return lesson, examples


@pytest.mark.parametrize("reverse", [False, True])
def test_the_teacher_determines_the_meaning_and_direction_of_unfamiliar_words(world, tmp_path, reverse):
    lesson, _ = routing(world, reverse=reverse)
    ambiguous = learn.interpret(world, "miv dry dar store", steps=0)
    assert world.s.node(ambiguous)["attrs"]["status"] == "pending"
    world.save(tmp_path / "before")
    with closing(WorldAdapter.load(tmp_path / "before")) as agent:
        agent.s.tick(64)
        heard = agent.s.node(ambiguous)["attrs"]
        assert heard["status"] == "selected" and heard["matches"] == [lesson]
        unknown = learn.interpret(agent, "miv dry through store")
        assert agent.s.node(unknown)["attrs"]["status"] == "unknown_instruction"
        cases = [row("dry", "rice"), row("store", "wheat")]
        request = learn.request(agent, lesson, cases, instruction="miv dry dar store")
        result = agent.s.node(request)["attrs"]
        assert result["word_roles"][int(reverse)] == dict(index=3 if reverse else 1, inputs=[0], outputs=[])
        assert result["word_roles"][int(not reverse)] == dict(index=1 if reverse else 3, inputs=[], outputs=[0])
        expected = row("dry", "wheat") if reverse else row("store", "rice")
        assert result["predictions"] == [dict(index=int(reverse), output=expected)]
        assert not ask(agent, lesson, *cases)["predictions"]
        wrong = learn.request(agent, lesson, cases, instruction="miv dry via store")
        assert agent.s.node(wrong)["attrs"]["status"] == "unknown_instruction"


def test_instruction_routing_checks_live_owners_words_and_evidence(world):
    first, examples = routing(world)
    second, _ = routing(world, reverse=True)
    words = "miv dry dar store"

    def hear():
        return world.s.node(learn.interpret(world, words))["attrs"]

    conflict = hear()
    assert conflict["status"] == "ambiguous_instruction" and set(conflict["matches"]) == {first, second}
    assert learn.withdraw(world, second, world.s.neighbours(second, "binding_example")[0])
    assert hear()["matches"] == [first]
    earlier, = world.s.neighbours(first, "has_binding_pattern")
    data = world.s.node(examples[1])["attrs"]
    world.s.set_attr(examples[1], "instruction", learn.instruction_words("miv warm dar oven"))
    assert hear()["status"] == "unknown_instruction"
    world.s.set_attr(examples[1], "instruction", data["instruction"])
    assert hear()["matches"] == [first]
    world.s.set_attr(earlier, "relation", {})
    assert hear()["status"] == "unknown_instruction"
    assert not world.s.node(learn.request(world, first, [row("dry", "milk")], instruction=words))["attrs"]["predictions"]


@pytest.mark.parametrize(("fault", "reason"), [
    ("one", "need_distinct_instructions"), ("unbound", "unbound_output"),
    ("unused", "unexplained_word"), ("dropped", "unexplained_field"),
    ("inconsistent", "inconsistent_layout"), ("contradiction", "contradictory_examples"),
    ("no constant", "need_instruction_context"),
])
def test_every_edited_position_and_variable_word_needs_a_source(world, fault, reason):
    lesson = learn.practice(world, instructed=True)
    for old, new, parcel, extra in (("cold", "freeze", "carrots", "left"), ("hot", "oven", "beans", "right")):
        words = f"miv {old} dar {new}"
        if fault == "unused" or (fault == "inconsistent" and old == "hot"):
            words += " " + extra
        if fault == "no constant":
            words = f"{old} {new}"
        before = row(old, parcel, extra) if fault == "dropped" else row(old, parcel)
        after = row(new, parcel, extra) if fault == "unbound" else row(new, parcel)
        learn.observe(world, lesson, before, after, instruction=words)
        if fault == "one":
            break
    if fault == "contradiction":
        learn.observe(world, lesson, row("cold", "carrots"), row("ignore", "carrots"),
                      instruction="miv cold dar freeze")
    result = ask(world, lesson, row("dry", "rice"))
    assert result["status"] == reason and not result["predictions"]
    heard = learn.interpret(world, "miv dry dar store")
    assert not world.s.node(heard)["attrs"]["matches"]


def test_an_output_word_without_a_target_needs_an_explicit_site(world):
    lesson = learn.practice(world, instructed=True)
    for item, destination in (("corn", "bin"), ("tea", "shelf")):
        learn.observe(world, lesson, row("keep", item), row("keep", item, destination),
                      instruction=f"place on {destination}")
    query = dict(instruction="place on rack")
    cases = [row("keep", "milk"), row("stop", "meal")]
    proposed = learn.request(world, lesson, cases, **query)
    result = world.s.node(proposed)["attrs"]
    assert not result["predictions"] and result["locations"] == [dict(index=0, status="select_site")]
    selected = learn.request(world, lesson, cases, **query, document={"targets": [0]})
    assert world.s.node(selected)["attrs"]["predictions"] == [dict(index=0, output=row("keep", "milk", "rack"))]


def test_a_duplicated_instruction_word_remains_one_argument(world):
    lesson = learn.practice(world, instructed=True)
    for a, b in (("rice", "grain"), ("carrot", "vegetable")):
        learn.observe(world, lesson, row(a), row(b), instruction=f"file {a} with {b} in {b}")
    valid = learn.interpret(world, "file lemon with fruit in fruit")
    invalid = learn.interpret(world, "file lemon with fruit in vegetable")
    assert world.s.node(valid)["attrs"]["matches"] == [lesson]
    assert not world.s.node(invalid)["attrs"]["matches"]


@pytest.mark.parametrize("wording", ["", "  ", "x\ny", "x\0y", "x\ty", "a " * 65, "é" * 513, 1])
def test_instruction_input_is_bounded_and_single_line(world, wording):
    with pytest.raises(ValueError):
        learn.interpret(world, wording)
    assert not world.s.nodes("BindingUtterance")


def test_repeated_single_instruction_with_two_different_results_is_a_conflict(world):
    lesson = learn.practice(world, instructed=True)
    for destination in ("bin", "shelf"):
        learn.observe(world, lesson, row("store", "rice"), row(destination, "rice"),
                      instruction="take rice away")
    assert ask(world, lesson, row("store", "tea"))["status"] == "contradictory_examples"


def test_an_altered_signature_cannot_identify_an_instruction(world):
    lesson, _ = routing(world)
    first = learn.interpret(world, "miv dry dar store")
    assert world.s.node(first)["attrs"]["matches"] == [lesson]
    pattern, = world.s.neighbours(lesson, "has_binding_pattern")
    world.s.set_attr(pattern, "signature", [])
    second = learn.interpret(world, "miv dry dar store")
    assert not world.s.node(second)["attrs"]["matches"]


@pytest.mark.parametrize("first,second,target,allowed", [
    (True, True, True, True), (False, False, False, True),
    (True, True, False, False), (False, False, True, False),
    (False, True, True, False), (False, True, False, False),
])
def test_a_new_local_reference_needs_an_explicit_word_and_uniform_support(world, first, second, target, allowed):
    lesson = learn.practice(world, instructed=True)
    for name, value, local in (("tray", "fruit", first), ("basket", "bread", second)):
        learn.observe(world, lesson, row(name), row(name, value), instruction=f"give {name} some {value}",
                      reserved=[value] if local else [])
    request = learn.request(world, lesson, [row("plate")], instruction="give plate some rice",
                            reserved=[["rice"] if target else []])
    answer = world.s.node(request)["attrs"]
    if allowed:
        assert answer["predictions"] == [dict(index=0, output=row("plate", "rice"))]
    else:
        assert not answer["predictions"] and answer["exceptions"] == [dict(index=0, reasons="reserved")]


def test_a_constant_word_never_authorises_a_new_local_reference(world):
    lesson = learn.practice(world, instructed=True)
    for key in ("a", "b"):
        learn.observe(world, lesson, row(key), row(key, "here"), instruction=f"put {key} here", reserved=["here"])
    request = learn.request(world, lesson, [row("c")], instruction="put c here", reserved=[["here"]])
    assert not world.s.node(request)["attrs"]["predictions"]


def instruction_lists(world):
    lesson = learn.practice(world, unit="shipment", instructed=True)
    for name, contents, label in [("tray", ["apple"], "fruit"),
                                  ("basket", ["loaf", "bun", "roll"], "bread")]:
        head = [name, "holds", *contents]
        learn.observe(world, lesson, row(*head, "end"), row(*head, "label", label, "end"),
                      instruction=f"mark {name} as {label}")
    return lesson


def test_instruction_retains_a_sequence_of_unseen_length_and_an_aligned_end(world, tmp_path):
    lesson = instruction_lists(world)
    world.s.tick(40)
    world.save(tmp_path / "ship")
    with closing(WorldAdapter.load(tmp_path / "ship")) as restored:
        words = "mark plate as cereal"
        head = ["plate", "holds", "oats", "wheat", "rice", "barley", "corn"]
        output = row(*head, "label", "cereal", "end")
        cases = [row(*head, "end"), row("tray", "holds", "tea", "end"), output, row(*head, "other"),
                 row("plate", "has", "tea", "end"), row("plate", "holds", "end"), row(*head, "cereal", "end")]
        request = learn.request(restored, lesson, cases, instruction=words)
        result = restored.s.node(request)["attrs"]
        assert result["predictions"] == [dict(index=0, output=output)]
        assert result["word_roles"] == [dict(index=1, inputs=[0], outputs=[]),
                                         dict(index=3, inputs=[], outputs=[1])]
        assert result["output_basis"] == "addition"
        assert result["insertions"] == [dict(index=0, insertion=dict(start=7, end=9))]
        latest = restored.s.neighbours(lesson, "binding_example")[1]
        learn.withdraw(restored, lesson, latest)
        assert restored.s.node(learn.interpret(restored, words))["attrs"]["status"] == "unknown_instruction"


@pytest.mark.parametrize("fault", ["replacement", "tail", "size", "unexplained", "free", "fixed", "unanchored"])
def test_instruction_requires_a_supported_insertion_in_every_record(world, fault):
    lesson = learn.practice(world, instructed=True)
    for i, (name, labels, value) in enumerate([("box", ["tin"], "food"), ("pack", ["x", "y"], "gear")]):
        start = [name, "holds", *labels]
        end = [] if fault == "unanchored" else ["end"]
        words = f"mark {name} as {value}"
        extra = ["label", value]
        if fault == "tail" and i:
            end = ["stop"]
        if fault == "size" and i:
            extra += ["new"]
        if fault == "unexplained":
            words += f" absent{i}"
        if fault == "free":
            extra += [labels[0]]
        if fault == "fixed":
            words = f"mark {name}"
            extra = ["tag"]
        edit = start[:-1] if fault == "replacement" and i else start
        learn.observe(world, lesson, row(*start, *end), row(*edit, *extra, *end), instruction=words)
    assert ask(world, lesson, row("plate", "holds", "rice", "end"))["status"] != "supported"


def provisioning(world, *, verb="load", kind="stall", field=False):
    lesson = learn.practice(world, unit="bin", instructed=True)
    items = []
    for place, item, size in (("left", "apples", "pound"), ("right", "bread", "loaf")):
        scope = (kind, place)
        value = [size] if field else []
        items.append(learn.observe(world, lesson, row(place), row(place, item, *value), subject=scope,
                                   result_subject=scope, reserved=["base"], result_reserved=["base", item],
                                   instruction=f"{verb} {place} with {item}" + (f" by {size}" if field else "")))
    return lesson, items


def packing(world):
    lesson = learn.practice(world, unit="pack", instructed=True)
    for box, item in (("tray", "rice"), ("plate", "tea")):
        learn.observe(world, lesson, row(box), row(box, item), instruction=f"pack {item} for {box}",
                      reserved=[item])
    return lesson


def shortage(world, lesson, *, kind="stall", steps=256):
    request = learn.request(world, lesson, [row("kit")], subjects=[(kind, "west")],
                            instruction="pack milk for kit", steps=steps)
    return world.s.node(request)["attrs"]


def test_a_blocked_instruction_finds_likely_suppliers_and_keeps_unanswered_words_open(world, tmp_path):
    use = packing(world)
    supplier, _ = provisioning(world, verb="fetch", field=True)
    second, _ = provisioning(world)
    provisioning(world, kind="truck")
    saved = tmp_path / "practice"
    world.save(saved)
    with closing(WorldAdapter.load(saved)) as agent:
        blocked = shortage(agent, use)
        assert not blocked["predictions"]
        assert blocked["needs"] == [dict(index=0, missing=dict(value="milk", subject=("stall", "west")))]
        entry, = blocked["advice"]
        assert entry["index"] == 0
        assert [(o["lesson"], o["words"]) for o in entry["options"]] == [
            (supplier, ["fetch", "west", "with", "milk", "by", None]),
            (second, ["load", "west", "with", "milk"])]
        assert not shortage(agent, use, kind="room")["advice"][0]["options"]
        assert agent.inner.remove_rule(agent.inner.rule_names().index("binding_prerequisites"))
        without = shortage(agent, use)
        assert "advice" not in without and without["needs"] == blocked["needs"] and not without["predictions"]


@pytest.mark.parametrize("change", ["owner", "stale", "after", "removed", "more", "renamed", "withdrawn", "signature"])
def test_only_a_current_practice_with_one_consistent_effect_can_offer_help(world, change):
    supplier, obs = provisioning(world)
    use = packing(world)
    first = shortage(world, use)
    option, = first["advice"][0]["options"]
    assert option["lesson"] == supplier
    if change == "owner":
        world.s.set_attr(supplier, "owner", world.s.add_node("Agent", {}))
    elif change in ("after", "removed", "more"):
        names = {"after": ["base"], "removed": ["bread"], "more": ["base", "bread", "tea"]}[change]
        world.s.set_attr(obs[1], "result_reserved", frozenset(names))
    elif change == "renamed":
        world.s.set_attr(obs[1], "result_subject", ("stall", "north"))
    elif change == "withdrawn":
        learn.withdraw(world, supplier, obs[0])
    elif change == "signature":
        world.s.set_attr(option["pattern"], "signature", [])
    elif change == "stale":
        world.s.set_attr(option["pattern"], "relation", {})
    second = shortage(world, use)
    assert second["needs"] == first["needs"] and not second["predictions"]
    assert not second["advice"][0]["options"]
    assert first["advice"][0]["options"][0]["words"] == ["load", "west", "with", "milk"]


def test_an_extra_local_will_not_fix_a_second_conflict(world):
    lesson = learn.practice(world, instructed=True)
    for box, item in (("tray", "rice"), ("plate", "tea")):
        learn.observe(world, lesson, row(box, "old"), row(box, item), instruction=f"pack {item} for {box}",
                      reserved=[item])
    request = learn.request(world, lesson, [row("kit", "old")], subjects=[("stall", "west")],
                            instruction="pack milk for kit", reserved=[["old"]])
    reply = world.s.node(request)["attrs"]
    assert reply["exceptions"] and not reply["needs"] and not reply.get("advice")
    assert not reply["predictions"]


def test_an_enclosing_record_needs_both_kind_and_identity(world):
    lesson = packing(world)
    with pytest.raises(ValueError, match="kind and name"):
        learn.request(world, lesson, [row("kit")], subjects=["west"], instruction="pack milk for kit")
    with pytest.raises(ValueError):
        learn.request(world, lesson, [row("kit")], subjects=[], instruction="pack milk for kit")
    with pytest.raises(ValueError, match="kind and name"):
        learn.observe(world, lesson, row("bowl"), row("bowl", "pear"), subject=("tray", ""),
                      instruction="pack pear for bowl")


def test_an_enclosing_name_can_choose_between_equal_records_after_restart(world, tmp_path):
    practice = learn.practice(world, unit="shelf", instructed=True)
    observations = []
    for region, color, item in [("hill", "red", "apples"), ("river", "blue", "plums")]:
        scope = "store", region
        observations.append(learn.observe(world, practice, row(item), row(item, color), subject=scope,
                                           result_subject=scope, instruction=f"mark {region} in {color}"))
    world.save(tmp_path / "stores")
    with closing(WorldAdapter.load(tmp_path / "stores")) as agent:
        shelves = [row("cherries")] * 3
        words = "mark meadow in green"
        places = [("store", "hill"), ("store", "meadow"), ("truck", "meadow")]
        proposal = learn.request(agent, practice, shelves, instruction=words, subjects=places)
        result = agent.s.node(proposal)["attrs"]
        assert result["predictions"] == [dict(index=1, output=row("cherries", "green"))]
        assert result["word_roles"][0] == dict(index=1, inputs=[], outputs=[], subject="store")
        for subset in (None, [("truck", "meadow")], [("store", "hill")]):
            explicit = learn.request(agent, practice, shelves[:1], instruction=words, subjects=subset,
                                     document={"targets": [0]})
            assert not agent.s.node(explicit)["attrs"]["predictions"]
        agent.s.set_attr(observations[0], "result_subject", ("store", "harbour"))
        heard = learn.interpret(agent, words)
        assert agent.s.node(heard)["attrs"]["status"] == "unknown_instruction"


def test_an_isolated_marker_can_move_inside_the_unchanged_list(world, tmp_path):
    lesson = learn.practice(world, instructed=True, unit="shipping")
    for name, items, label in [("tray", ["apple", "|", "lime"], "fruit"),
                               ("basket", ["loaf", "bun", "roll", "|", "rice"], "food")]:
        head = [name, "holds", *items]
        pos = head.index("|")
        groups = [(pos, pos + 1, "divider")]
        learn.observe(world, lesson, row(*head, "end"), row(*head, "label", label, "end"),
                      instruction=f"mark {name} as {label}", groups=groups, result_groups=groups)
    world.s.tick(40)
    world.save(tmp_path / "ship")
    with closing(WorldAdapter.load(tmp_path / "ship")) as restored:
        head = ["plate", "holds", "oats", "wheat", "|", "barley", "corn"]
        source = row(*head, "end")
        variants = [
            [(4, 5, "divider")], [], [(4, 5, "writing")], [(3, 4, "divider")],
            [(4, 5, "divider"), (5, 6, "divider")],
        ]
        request = learn.request(restored, lesson, [source] * 4 + [row(*head[:5], "|", "corn", "end")],
                                instruction="mark plate as cereal", groups=variants)
        assert restored.s.node(request)["attrs"]["predictions"] == [
            dict(index=0, output=row(*head, "label", "cereal", "end"))]


@pytest.mark.parametrize("disagreement", [False, True])
def test_words_select_an_observation_without_needing_a_peer(world, tmp_path, disagreement):
    before, after = row("box", "shirt", "other"), row("box", "coat", "other")
    old = {"tray": [(0, 2)], "ledger": [(0, 3)]}
    new = {"tray": [(0, 2)], "ledger": [(0, 3)]}
    view = learn.compare_ranges(world, before, after, original=old, revised=new,
                                instruction="miv shirt dar coat")
    options = world.s.node(view)["attrs"]["selection"]["options"]
    samples = []
    for index, option in enumerate(options):
        width = option["width"]
        samples.append(dict(unit=option["unit"], index=index, before=before[:width], after=after[:width],
                            terminals=0, field=0, depth=1))
        if option["unit"] == "tray":
            other = {**samples[-1], "unit": "items"}
            if disagreement:
                other.update(before=[("crate", "box"), *before[1:2]], after=[("crate", "box"), *after[1:2]])
            samples.extend([other, {**other, "unit": "opaque", "depth": 0,
                                    "before": row("box shirt"), "after": row("box coat")}])
    world.s.set_attr(view, "observations", list(reversed(samples)))
    world.save(tmp_path / "choices")
    with closing(WorldAdapter.load(tmp_path / "choices")) as other:
        other.s.tick(max_steps=10)
        attrs = other.s.node(view)["attrs"]
        assert all(attrs[k] is None for k in ("before", "after", "observations", "original", "revised"))
        result = attrs["selection"]
        assert result["alternatives"] == ["items", "tray"]
        if disagreement:
            assert result["status"] == "ambiguous_unit" and "unit" not in result
        else:
            assert result["unit"] == "items" and result["words"] == 2 and result["size"] == 1


def packing_request(world, lesson, *, supply=False, version="starting", names=("base",),
                    place=(1, 2), path="market", parcel="kit"):
    document = dict(path=path, sha256=version, origins=[place], unit="bin" if supply else "pack")
    return learn.request(world, lesson, [row("west" if supply else parcel)], document=document,
                         instruction="load west with milk" if supply else "pack milk for kit",
                         subjects=[("stall", "west")], reserved=[names])


def propose_loading(world):
    consumer = packing(world)
    provider, observations = provisioning(world)
    blocked = packing_request(world, consumer)
    seen = dict(unit="bin", fields=row("west"), groups=[], subject=("stall", "west"), context=[], reserved={"base"})
    world.s.set_attr(blocked, "observations", [[[seen]]])
    world.s.tick(10)
    plan = learn.compose(world, blocked, "load west with milk")
    command = world.s.node(plan)["attrs"]["decision"]
    assert command == dict(status="supply", words=["load", "west", "with", "milk"], lesson=provider)
    return plan, consumer, provider, observations


def test_the_graph_asks_for_a_retry_and_checks_the_observed_effect_after_restart(world, tmp_path):
    plan, consumer, provider, _ = propose_loading(world)
    world.save(tmp_path / "first")
    with closing(WorldAdapter.load(tmp_path / "first")) as agent:
        supplier = packing_request(agent, provider, supply=True)
        learn.report_step(agent, plan, supplier, "loaded")
        reply = agent.s.node(plan)["attrs"]["decision"]
        assert reply == dict(status="retry", lesson=consumer, words=["pack", "milk", "for", "kit"], targets=None)
        agent.save(tmp_path / "second")
    with closing(WorldAdapter.load(tmp_path / "second")) as agent:
        retry = packing_request(agent, consumer, names=("milk", "base"), version="loaded")
        learn.report_step(agent, plan, retry, "packed")
        assert agent.s.node(plan)["attrs"]["decision"] == dict(status="preview", subject=("stall", "west"),
                                                                  index=0, value="milk")
        with pytest.raises(ValueError, match="no outstanding"):
            learn.report_step(agent, plan, retry, "another")


@pytest.mark.parametrize("fault", ["source", "place", "stale", "unchanged", "withdrawn", "retry_place", "path",
                                   "missing", "extra", "lost", "version", "other_input", "foreign", "no_change"])
def test_a_matching_two_step_plan_still_needs_current_evidence_and_exact_effects(world, fault):
    plan, consumer, provider, examples = propose_loading(world)
    supplier = packing_request(world, provider, supply=True, version="new" if fault == "source" else "starting",
                               place=(1, 3) if fault == "place" else (1, 2))
    if fault == "stale":
        world.s.set_attr(examples[0], "result_reserved", frozenset())
    if fault == "foreign":
        world.s.set_attr(supplier, "owner", world.inner.add_node("Agent", {}))
    learn.report_step(world, plan, supplier, "starting" if fault == "unchanged" else "loaded")
    if fault in ("source", "place", "stale", "unchanged", "foreign"):
        assert world.s.node(plan)["attrs"]["decision"]["status"] not in ("retry", "preview")
        return
    assert world.s.node(plan)["attrs"]["decision"]["status"] == "retry"
    if fault == "withdrawn":
        assert learn.withdraw(world, provider, examples[0])
    names = {"missing": ["base"], "extra": ["milk", "base", "rice"], "lost": ["milk"]}
    retry = packing_request(world, consumer, names=names.get(fault, ["milk", "base"]),
                            version="again" if fault == "version" else "loaded",
                            path="other" if fault == "path" else "market",
                            parcel="basket" if fault == "other_input" else "kit",
                            place=(1, 3) if fault == "retry_place" else (1, 2))
    learn.report_step(world, plan, retry, "loaded" if fault == "no_change" else "packed")
    assert world.s.node(plan)["attrs"]["decision"]["status"] not in ("retry", "preview")


def one_instruction(world, *, context=(), words="miv cold dar freeze"):
    lesson = learn.practice(world, unit="shipment", instructed=True)
    observed = learn.observe(world, lesson, row("cold", "peas"), row("freeze", "peas"),
                             instruction=words, context=context)
    return lesson, observed


@pytest.mark.parametrize("side", ["prefix", "suffix"])
def test_instruction_question_reuses_the_new_records_field_only_after_review(world, tmp_path, side):
    def shipment(action, name, place, *, copy=False):
        service = [action, place] if copy else [action]
        return row(*([place, name] + service if side == "prefix" else service + [name, place]))

    lesson = learn.practice(world, unit="shipment", instructed=True)
    first = learn.observe(world, lesson, shipment("cold", "peas", "east"),
                          shipment("freeze", "peas", "east", copy=True), instruction="miv cold dar freeze")
    words = "miv hot dar oven"
    cases = [shipment("hot", "rice", "west")]
    expected = shipment("oven", "rice", "west", copy=True)
    query = learn.request(world, lesson, cases, instruction=words)
    attrs = world.s.node(query)["attrs"]
    assert not attrs["predictions"] and attrs["question"]["use"] == expected
    assert world.s.neighbours(lesson, "binding_example") == [first]
    world.save(tmp_path / "trial")
    with closing(WorldAdapter.load(tmp_path / "trial")) as student:
        yes = learn.request(student, lesson, cases, instruction=words, answer_to=query, choice="use")
        assert student.s.node(yes)["attrs"]["predictions"] == [dict(index=0, output=expected)]
        later = learn.request(student, lesson, [shipment("dry", "flour", "south")], instruction="miv dry dar pantry")
        assert student.s.node(later)["attrs"]["predictions"] == [
            dict(index=0, output=shipment("pantry", "flour", "south", copy=True))]


@pytest.mark.parametrize("fault", ["two_sources", "changed_kind", "different_width"])
def test_instruction_question_needs_one_corresponding_source(world, fault):
    before, after = row("cold", "peas", "east"), row("freeze", "east", "peas", "east")
    current = row("hot", "rice", "west")
    if fault == "two_sources":
        before[1] = after[2] = before[2]
    elif fault == "changed_kind":
        current[2] = ("direction", "west")
    else:
        # The old insertion anchor and suffix are still present.
        # The only position of the copied value has moved.
        before, after = row("cold", "east", "at", "end"), row("cold", "east", "at", "freeze", "east", "end")
        current = row("hot", "rice", "west", "at", "end")
    lesson = learn.practice(world, unit="shipment", instructed=True)
    learn.observe(world, lesson, before, after, instruction="miv cold dar freeze")
    query = learn.request(world, lesson, [current], instruction="miv hot dar oven")
    attrs = world.s.node(query)["attrs"]
    assert not attrs["predictions"] and not attrs.get("question")


def test_copy_in_a_longer_insertion_keeps_an_identical_field_at_a_fixed_offset(world):
    before = row("cold", "east", "at", "end")
    after = row("cold", "east", "at", "freeze", "east", "end")
    lesson = learn.practice(world, unit="shipment", instructed=True)
    learn.observe(world, lesson, before, after, instruction="miv cold dar freeze")
    current = row("hot", "rice", "east", "at", "end")
    request = learn.request(world, lesson, [current], instruction="miv hot dar oven")
    attrs = world.s.node(request)["attrs"]
    assert not attrs["predictions"] and attrs["question"]["use"] == row("hot", "rice", "east", "at", "oven", "east", "end")


def test_one_instruction_prompts_without_predicting_then_replays_after_explicit_confirmation(world, tmp_path):
    lesson, first = one_instruction(world)
    follow = "miv hot dar oven"
    cases = [row("hot", "beans"), row("warm", "corn")]
    question = learn.request(world, lesson, cases, instruction=follow)
    before = world.s.node(question)["attrs"]
    assert before["question"]["use"] == row("oven", "beans")
    assert before["question"]["trial"] and before["question"]["described"]
    assert not before["predictions"] and before["outcome"] == "needs_clarification"
    assert world.s.neighbours(lesson, "binding_example") == [first]
    assert not world.s.node(learn.interpret(world, follow))["attrs"]["matches"]
    answer = learn.request(world, lesson, cases, instruction=follow, answer_to=question, choice="use", steps=0)
    assert world.s.node(answer)["attrs"]["status"] == "answering"
    world.save(tmp_path / "pending")
    with closing(WorldAdapter.load(tmp_path / "pending")) as agent:
        agent.s.tick(64)
        reply = agent.s.node(answer)["attrs"]
        assert reply["answered"] and reply["predictions"] == [dict(index=0, output=row("oven", "beans"))]
        new, = set(agent.s.neighbours(lesson, "binding_example")) - {first}
        observation = agent.s.node(new)["attrs"]
        assert observation["instruction"] == learn.instruction_words(follow)
        assert observation["before"] == cases[0] and observation["after"] == row("oven", "beans")
        assert observation["alongside"] == frozenset({first})
        heard = learn.interpret(agent, "miv dry dar pantry")
        assert agent.s.node(heard)["attrs"]["matches"] == [lesson]
        next_use = learn.request(agent, lesson, [row("dry", "flour")], instruction="miv dry dar pantry")
        assert agent.s.node(next_use)["attrs"]["predictions"] == [dict(index=0, output=row("pantry", "flour"))]
        again = learn.request(agent, lesson, cases, instruction=follow, answer_to=question, choice="use")
        assert agent.s.node(again)["attrs"]["status"] == "stale_question"


@pytest.mark.parametrize("fault", ["unknown", "repeated", "target", "unchanged", "collision", "duplicate",
                                   "role", "no frame", "ambiguous cue", "other input", "too wide", "kept"])
def test_no_invented_instruction_or_silent_choice_of_site(world, fault):
    cue = {"no frame": "cold freeze", "ambiguous cue": "miv cold cold freeze"}.get(fault, "miv cold dar freeze")
    lesson, _ = one_instruction(world, context=("parcel",), words=cue)
    words = {"unknown": "miv hot no oven", "repeated": "miv hot dar hot", "target": "miv hot dar freeze",
             "unchanged": "miv cold dar oven", "no frame": "hot oven"}.get(fault, "miv hot dar oven")
    case = row("cold" if fault == "unchanged" else "hot", "beans")
    if fault == "other input":
        case = row("red", "beans")
    elif fault == "too wide":
        case += row(*range(129))
    elif fault == "kept":
        learn.keep(world, lesson, case)
    cases = [case] * (2 if fault == "duplicate" else 1)
    context = ("other",) if fault == "role" else ("parcel",)
    query = learn.request(world, lesson, cases, instruction=words, contexts=[context] * len(cases),
                          reserved=[["oven"]] if fault == "collision" else None)
    reply = world.s.node(query)["attrs"]
    assert not reply["question"] and not reply["predictions"]
    assert len(world.s.neighbours(lesson, "binding_example")) == 1


@pytest.mark.parametrize("fault", ["instruction", "case", "extra", "withdrawn", "owner", "question", "reply",
                                   "original", "receipt", "keep", "rule"])
def test_confirmation_is_bound_to_the_displayed_instruction_and_records(world, fault):
    lesson, observed = one_instruction(world)
    cases, words = [row("hot", "beans")], "miv hot dar oven"
    query = learn.request(world, lesson, cases, instruction=words)
    prompt = world.s.node(query)["attrs"]["question"]
    assert prompt["use"] == row("oven", "beans")
    if fault == "instruction":
        with pytest.raises(ValueError, match="original instruction"):
            learn.request(world, lesson, cases, instruction="miv hot dar fire", answer_to=query, choice="use")
        return
    if fault == "case":
        cases[0] = row("hot", "oil")
    if fault == "extra":
        cases.append(row("hot", "parsley"))
    readback = None
    if fault == "receipt":
        readback = dict(fields=row("pan", "beans"), groups=[], reserved=[], subject=None)
    answer = learn.request(world, lesson, cases, instruction=words, answer_to=query,
                           choice="keep" if fault == "keep" else "use", readback=readback, steps=0)
    if fault == "withdrawn":
        learn.withdraw(world, lesson, observed)
    if fault == "owner":
        world.s.set_attr(query, "owner", lesson)
    if fault == "question":
        world.s.set_attr(query, "question", dict(prompt, use=row("pan", "beans")))
    if fault in ("reply", "original"):
        world.s.set_attr(answer if fault == "reply" else query, "instruction", learn.instruction_words("x"))
    if fault == "rule":
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_teach_answer"))
    world.s.tick(64)
    result = world.s.node(answer)["attrs"]
    assert len(world.s.neighbours(lesson, "binding_example")) <= 1 and not result.get("predictions")
    if fault == "keep":
        assert result["answered"] and not result["question"]
        keep, = world.s.neighbours(lesson, "binding_keep")
        assert world.s.node(keep)["attrs"]["before"] == cases[0]
        retry = learn.request(world, lesson, cases, instruction=words)
        assert not world.s.node(retry)["attrs"]["question"]
    else:
        assert result["status"] == ("answering" if fault == "rule" else "stale_question")


@pytest.mark.parametrize("situation", ["same", "elsewhere", "distinct", "other result", "selected"])
def test_a_destination_may_already_have_been_provided_in_a_different_place(world, situation):
    lesson, _ = routing(world)
    old, target = row("dry", "oats"), row("store", "oats")
    owner = ("zone", "west")
    peer = ("zone", "east") if situation in ("elsewhere", "other result") else owner
    present = target if situation in ("same", "selected") else row(
        "pantry" if situation == "other result" else "store", "beans")
    doc = dict(targets=[0]) if situation == "selected" else None
    query = learn.request(world, lesson, [old, present], subjects=[owner, peer],
                          document=doc, instruction="miv dry dar store")
    reply = world.s.node(query)["attrs"]
    if situation in ("same", "elsewhere"):
        assert not reply["predictions"] and reply["locations"] == [dict(index=0, status="select_site")]
        assert reply["possible_results"] == [1]
    else:
        assert reply["predictions"] == [dict(index=0, output=target)] and not reply["possible_results"]


@pytest.mark.parametrize("conflict", [False, True])
def test_explicitly_selected_records_cannot_both_rewrite_the_same_source_range(world, conflict):
    lesson, _ = routing(world)
    cases = [row("dry", "oats"), row("damp", "hay"), row("dry", "beans")]
    doc = dict(path="book", targets=[0, 1, 2], extents=[(1, 8 if conflict else 4), (2, 3), (4, 7)])
    query = learn.request(world, lesson, cases, instruction="miv dry dar store", document=doc)
    result = world.s.node(query)["attrs"]
    assert result["overlap"] is conflict
    if conflict:
        assert not result["predictions"] and [s["index"] for s in result["locations"]] == [0, 2]
    else:
        assert [s["index"] for s in result["predictions"]] == [0, 2]


def parcel_options(world):
    lesson, examples = routing(world)
    cases = [row("dry", name) for name in ("tea", "rice", "flour", "sugar")]
    options = dict(instruction="miv dry dar pantry", contexts=[("tin",), ("bag",)] * 2,
                   subjects=[("zone", name) for name in ("east", "east", "west", "west")])
    query = learn.request(world, lesson, cases, **options)
    return lesson, examples, cases, options, query


def test_a_named_group_authorises_one_preview_without_teaching_another_example(world, tmp_path):
    lesson, examples, cases, options, query = parcel_options(world)
    reply = world.s.node(query)["attrs"]
    groups = reply["question"]["site_sets"]
    assert groups[0] == dict(choice="group-1", covers=[0, 1, 2, 3])
    assert {tuple(g["covers"]) for g in groups[1:]} == {(0, 1), (2, 3), (0, 2), (1, 3)}
    assert not reply["predictions"]
    choice, = [g["choice"] for g in groups if g["covers"] == [1, 3]]
    answer = learn.request(world, lesson, cases, **options, answer_to=query, choice=choice, steps=0)
    world.save(tmp_path / "pending")
    with closing(WorldAdapter.load(tmp_path / "pending")) as fresh:
        fresh.s.tick(64)
        outcome = fresh.s.node(answer)["attrs"]
        assert outcome["answered_indices"] == [1, 3] and outcome["answered"]
        assert outcome["predictions"] == [dict(index=1, output=row("pantry", "rice")),
                                          dict(index=3, output=row("pantry", "sugar"))]
        assert set(fresh.s.neighbours(lesson, "binding_example")) == set(examples)
        again = learn.request(fresh, lesson, cases, **options)
        response = fresh.s.node(again)["attrs"]
        assert not response["predictions"] and response["question"]["site_sets"] == groups
        already = learn.request(fresh, lesson, cases, **options, answer_to=query, choice="group-1")
        assert fresh.s.node(already)["attrs"]["status"] == "stale_question"


@pytest.mark.parametrize("fault", ["changed", "new", "option", "owner", "unknown", "instruction", "evidence",
                                   "response", "context", "rule", "keep"])
def test_only_the_current_site_question_can_release_a_group(world, fault):
    lesson, examples, cases, options, query = parcel_options(world)
    if fault == "changed":
        cases[1] = row("dry", "powder")
    if fault == "new":
        cases.append(row("dry", "seed"))
        options["contexts"].append(("bag",))
        options["subjects"].append(("zone", "east"))
    if fault == "context":
        options["contexts"][0] = ("box",)
    if fault == "option":
        question = world.s.node(query)["attrs"]["question"]
        question["site_sets"][0]["covers"] = [2, 3]
        world.s.set_attr(query, "question", question)
    if fault == "instruction":
        world.s.set_attr(query, "instruction", learn.instruction_words("miv dry dar bin"))
    if fault == "evidence":
        learn.withdraw(world, lesson, examples[0])
    if fault == "rule":
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_predict"))
    choice = {"unknown": "group-99", "keep": "keep"}.get(fault, "group-1")
    answer = learn.request(world, lesson, cases, **options, answer_to=query, choice=choice, steps=0)
    if fault == "owner":
        world.s.set_attr(query, "owner", lesson)
    if fault == "response":
        world.s.set_attr(answer, "instruction", learn.instruction_words("miv dry dar boxes"))
    world.s.tick(64)
    result = world.s.node(answer)["attrs"]
    assert not result.get("answers") and not result.get("predictions") and not result.get("answered")
    assert result["status"] == ("answering" if fault == "rule" else "stale_question")
    assert not world.s.neighbours(lesson, "binding_keep")


def test_a_site_question_does_not_suggest_approving_an_unresolved_or_excessive_group(world):
    lesson, _ = routing(world)
    for size, conflict in ((3, True), (65, False)):
        query = learn.request(world, lesson, [row("dry", i) for i in range(size)],
                              instruction="miv dry dar pantry",
                              reserved=[["pantry"] if i == 0 and conflict else [] for i in range(size)])
        result = world.s.node(query)["attrs"]
        assert not result["question"] and not result["predictions"] and result["locations"]


def labeled_stock(world, fault=None):
    lesson = learn.practice(world, instructed=True)
    for old, new in [("red", "pink"), ("blue", "navy")]:
        changes = dict(subject=("tag", old), result_subject=("tag", new),
                       reserved=["stock", old], result_reserved=["stock", new])
        if old == "blue" and fault:
            changes.update(fault)
        learn.observe(world, lesson, row(old), row(new), instruction=f"call {old} now {new}", **changes)
    prompt = dict(instruction="call green now yellow", material="store green extra",
                  subjects=[("tag", "green")], reserved=[["green", "extra"]])
    return lesson, prompt


@pytest.mark.parametrize("alter", [
    {"subject": None}, {"result_subject": ("tag", "blue")}, {"result_subject": ("bin", "navy")},
    {"reserved": ["stock", "blue", "navy"]}, {"result_reserved": ["blue", "stock", "navy"]},
    {"result_reserved": ["navy"]}, {"result_reserved": None},
])
def test_name_change_needs_the_same_complete_observable_effect_in_both_examples(world, alter):
    lesson, options = labeled_stock(world, alter)
    query = learn.request(world, lesson, [row("green")], **options)
    reply = world.s.node(query)["attrs"]
    assert not reply["predictions"] and not reply["question"]


@pytest.mark.parametrize("mistake", ["used", "twice", "absent", "owner", "unknown", "unbound", "present"])
def test_do_not_propose_a_name_change_without_unique_evidence(world, mistake):
    lesson, options = labeled_stock(world)
    options.update({"used": dict(material="green yellow"), "twice": dict(material="green green"),
                    "absent": dict(material=None), "owner": dict(subjects=[("bin", "green")]),
                    "unknown": dict(material="other"), "unbound": dict(reserved=[["extra"]]),
                    "present": dict(reserved=[["extra", "green", "yellow"]])}[mistake])
    query = learn.request(world, lesson, [row("green")], **options)
    result = world.s.node(query)["attrs"]
    assert not result["predictions"] and not result["question"]
    assert result["exceptions"][0]["reasons"] == "name_in_use"


@pytest.mark.parametrize("fault", [None, "spelling", "subject", "effect", "unread", "material", "evidence", "choice"])
def test_renaming_a_record_needs_explicit_approval_and_an_observed_replacement(world, fault):
    lesson, options = labeled_stock(world)
    query = learn.request(world, lesson, [row("green")], **options)
    request = world.s.node(query)["attrs"]
    assert request["counts"] == [0, 1, 0, 0] and not request["predictions"]
    assert request["question"]["rename"] == dict(subject=("tag", "yellow"),
                                               reserved=frozenset(["yellow", "extra"]))
    receipt = dict(fields=row("yellow"), subject=("tag", "yellow"), groups=[], reserved=["yellow", "extra"])
    choice = "use"
    if fault == "spelling":
        receipt.update(fields=row("gold"))
    if fault == "subject":
        receipt.update(subject=("tag", "green"))
    if fault == "effect":
        receipt.update(reserved=["yellow"])
    if fault == "material":
        options.update(material="green elsewhere green")
    if fault == "evidence":
        learn.withdraw(world, lesson, world.s.neighbours(lesson, "binding_example")[0])
    if fault in ("unread", "choice"):
        receipt = None
    if fault == "choice":
        choice = "group-1"
    answer = learn.request(world, lesson, [row("green")], answer_to=query, choice=choice,
                           readback=receipt, **options)
    result = world.s.node(answer)["attrs"]
    assert "material" not in result
    if fault:
        assert result["status"] == "stale_question" and not result["predictions"]
    else:
        assert result["answered"] and result["predictions"] == [dict(index=0, output=row("yellow"))]
        assert len(world.s.neighbours(lesson, "binding_example")) == 2


def test_paused_request_only_records_word_counts_from_the_surroundings(world, tmp_path):
    lesson, options = labeled_stock(world)
    options["material"] = "store green extra marker_1299"
    query = learn.request(world, lesson, [row("green")], steps=0, **options)
    before = world.s.node(query)["attrs"]
    assert before["status"] == "pending" and before["counts"] == [0, 1, 0, 0]
    assert "material" not in before
    saved = tmp_path / "paused"
    world.save(saved)
    assert b"marker_1299" not in saved.read_bytes()
    with closing(WorldAdapter.load(saved)) as restored:
        restored.s.tick(max_steps=100)
        reply = restored.s.node(query)["attrs"]
        assert reply["question"]["rename"]["subject"] == ("tag", "yellow")
        assert not reply["predictions"]


def confirm_numeric(world, name, fn, *, first_only=False):
    def rows(*xs):
        return [dict(inputs=dict(n=x), output=fn(x)) for x in xs]
    draft = world.learn_function(name, ["n"], rows(-6, -4, 0, 1, 2, 5, 10))
    if first_only:
        return draft
    result = world.challenge_function(draft["lesson_ids"][0], rows(-67, 67))
    assert result["reusable"] and result["status"] == "confirmed"
    return result


def quantity_lesson(world, convert=int, examples=((-1, 1), (2, 4))):
    lesson = learn.practice(world)
    for before, after in examples:
        learn.observe(world, lesson, row("boxes", convert(before)), row("boxes", convert(after)))
    return lesson


@pytest.mark.parametrize("convert", [int, str])
def test_a_numeric_record_can_reuse_a_later_confirmed_function_after_restart(world, tmp_path, convert):
    from substrate_rs import NodeID

    lesson = quantity_lesson(world, convert)
    sample = row("boxes", convert(3))
    assert ask(world, lesson, sample)["status"] == "unbound_output"
    draft = confirm_numeric(world, "area", lambda x: x*x, first_only=True)
    assert not ask(world, lesson, sample)["predictions"]
    checked = world.challenge_function(draft["lesson_ids"][0], [dict(inputs=dict(n=7), output=49)])
    assert checked["reusable"]
    world.save(tmp_path / "pairs")
    with closing(WorldAdapter.load(tmp_path / "pairs")) as active:
        first = learn.request(active, lesson, [sample, row("other", convert(3)), row("boxes", convert(1)),
                                               row("boxes", convert(46341))])
        result = active.s.node(first)["attrs"]
        assert result["calculations"] == ["area"] and result["method"] == "computed"
        assert result["answers"] == [prediction("boxes", convert(9)), {"status": "outside_pattern"},
                                     {"status": "unchanged"}, {"status": "outside_pattern"}]
        # n*n and n+2 both explain -1 -> 1 and 2 -> 4.
        confirm_numeric(active, "spares", lambda x: x + 2)
        conflict = ask(active, lesson, sample)
        assert conflict["outcome"] == "needs_clarification" and not conflict["predictions"]
        assert conflict["conflicts"] == [dict(index=0, choices=[
            dict(function="area", value=convert(9)), dict(function="spares", value=convert(5))])]
        assert ask(active, lesson, row("boxes", convert(2)))["answers"] == [prediction("boxes", convert(4))]
        example = learn.observe(active, lesson, sample, row("boxes", convert(5)))
        assert ask(active, lesson, row("boxes", convert(11)))["answers"] == [prediction("boxes", convert(13))]
        assert learn.withdraw(active, lesson, example)
        assert ask(active, lesson, sample)["conflicts"] == conflict["conflicts"]
        assert active.s.remove_edge(active.agent, "practises_function", NodeID(checked["lesson_ids"][0]))
        assert ask(active, lesson, sample)["answers"] == [prediction("boxes", convert(5))]
        assert active.s.node(first)["attrs"] == result


@pytest.mark.parametrize("defect", ["withdraw", "retire", "data", "root", "child", "evidence", "owner"])
def test_pending_calculation_rechecks_the_live_function_and_its_source(world, defect):
    from substrate_rs import NodeID

    reply = confirm_numeric(world, "area", lambda n: n*n)
    study = NodeID(reply["lesson_ids"][0])
    op = NodeID(reply["request_id"])
    lesson = quantity_lesson(world)
    probe = row("boxes", 9)
    assert ask(world, lesson, probe)["answers"] == [prediction("boxes", 81)]
    pending = learn.request(world, lesson, [probe], steps=0)
    if defect == "withdraw":
        world.s.remove_edge(study, "function_trial", op)
    elif defect == "retire":
        world.s.set_attr(study, "current", None)
    elif defect == "data":
        world.s.set_attr(op, "examples", [])
    elif defect == "root":
        world.s.set_attr(op, "read_root", None)
    elif defect == "child":
        child, _ = world.s.neighbours(world.s.node(op)["attrs"]["read_root"], "child.items")
        world.s.set_attr(child, "name", "__arg1")
    elif defect == "evidence":
        world.s.set_attr(op, "seal", None)
    else:
        world.s.set_attr(study, "owner", lesson)
    world.s.tick(16)
    record = world.s.node(pending)["attrs"]
    assert record["status"] == "unbound_output" and not record["predictions"]


@pytest.mark.parametrize("invalid", [0, 12, "1_2", "01", "2.0", " 12", "12 ", "+12", "-0", "", "n",
                                     "1e4", "0o10", "0x20", "2147483648", "-2147483648", "９"])
def test_text_numbers_must_keep_their_representation_and_fit_the_input_range(world, invalid):
    confirm_numeric(world, "area", lambda n: n*n)
    lesson = quantity_lesson(world, str)
    answer = ask(world, lesson, row("boxes", invalid), row("boxes", "12"))
    assert answer["answers"] == [dict(status="outside_pattern"), prediction("boxes", "144")]


def test_a_competitor_must_explain_every_example_and_keep_every_other_field(world):
    confirm_numeric(world, "area", lambda n: n*n)
    for examples in (((2, 4), (3, 8)), ((2, 4), (3, 9), (4, 17))):
        lesson = quantity_lesson(world, examples=examples)
        assert not ask(world, lesson, row("boxes", 8))["predictions"]
    lesson = learn.practice(world)
    for n in (3, 4):
        learn.observe(world, lesson, row("crate", n), row("volume", n*n))
    assert not ask(world, lesson, row("crate", 9))["predictions"]


def test_a_later_contradiction_withdraws_a_numeric_edit_without_a_new_demonstration(world):
    area = confirm_numeric(world, "area", lambda n: n*n)
    lesson = quantity_lesson(world)
    assert ask(world, lesson, row("boxes", 9))["answers"] == [prediction("boxes", 81)]
    rejected = world.challenge_function(area["lesson_ids"][0], [dict(inputs=dict(n=1), output=4)])
    assert rejected["status"] == "contradictory_examples"
    assert not ask(world, lesson, row("boxes", 9))["predictions"]


def test_computed_field_retires_with_a_changed_prerequisite(world):
    from substrate_rs import NodeID

    def cost(n):
        return n * n + 1

    helper = confirm_numeric(world, "cost", cost)
    bundle = confirm_numeric(world, "bundle", lambda n: cost(n) ** 2)
    assert bundle["called"] == ["cost"]
    lesson = quantity_lesson(world, examples=((-1, 4), (2, 25)))
    test = row("boxes", 3)
    assert ask(world, lesson, test)["answers"] == [prediction("boxes", 100)]
    world.s.remove_edge(world.agent, "practises_function", NodeID(helper["lesson_ids"][0]))
    assert not ask(world, lesson, test)["predictions"]


@pytest.mark.parametrize("convert", [str, int])
@pytest.mark.parametrize("fault", ["none", "no operator", "contradiction", "uncovered", "extra",
                                   "moved", "retag", "second role", "repeated", "tie"])
def test_auto_single_field_replays_all_evidence_and_checks_the_named_ranges(world, convert, fault):
    if fault != "no operator":
        confirm_numeric(world, "square", lambda x: x * x)
    before = [("load", convert(3)), ("origin", "Hub"), ("load", convert(5)),
              ("load", convert(4)), ("load", convert(6))]
    after = [("load", convert(9)), before[1], ("load", convert(25)), before[3], before[4]]
    # Two names for identical positions are equivalent. A wider view
    # does not displace one with the smaller set of affected records.
    spans = [(0, 1), (2, 3), (3, 4)]
    old = {"shipment": [(0, 2), (2, 5)], "crates": spans, "loads": spans, "all": spans + [(4, 5)]}
    new = old.copy()
    if fault == "contradiction":
        after[2] = ("load", convert(24))
    if fault == "uncovered":
        old = new = {"one": spans[:1] + spans[-1:]}
    if fault == "extra":
        after[1] = ("origin", "Depot")
    if fault == "moved":
        new = {"loads": [(0, 1), (2, 3), (4, 5)]}
    if fault == "retag":
        after[0] = ("charge", convert(9))
    if fault == "second role":
        before[0], after[0] = ("charge", convert(3)), ("charge", convert(9))
    if fault == "repeated":
        before[2], after[2] = before[0], after[0]
    if fault == "tie":
        old["also"] = new["also"] = [(0, 1), (2, 3), (4, 5)]
    view = learn.compare_ranges(world, before, after, original=old, revised=new)
    result = world.s.node(view)["attrs"]["selection"]
    if fault == "none":
        assert result == dict(status="selected", unit="crates", width=1, examples=2, size=3,
                              alternatives=["crates", "loads"])
    elif fault == "tie":
        assert result == dict(status="ambiguous_unit", alternatives=["also", "crates", "loads"])
    else:
        assert result["status"] == "need_unit"


def test_a_new_depth_does_not_erase_a_learned_exception(world, tmp_path):
    lesson = learn.practice(world)
    for label in "abc":
        learn.observe(world, lesson, row(label), row("enable", label), context=["indoors"])
    protect = learn.keep(world, lesson, row("c"), context=["outdoors"])

    def ask(agent):
        cases = [row("d")] * 4
        contexts = [["outdoors"], ["container", "outdoors"], ["inside", "container", "outdoors"], ["container"]]
        cue = learn.request(agent, lesson, cases, contexts=contexts)
        return [entry["status"] for entry in agent.s.node(cue)["attrs"]["answers"]]

    held = ["preserved", "uncertain_exception", "uncertain_exception", "prediction"]
    assert ask(world) == held
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as student:
        assert ask(student) == held
        lifted = learn.observe(student, lesson, row("e"), row("enable", "e"), context=["container", "outdoors"])
        assert ask(student) == ["preserved", "prediction", "prediction", "prediction"]
        assert learn.withdraw(student, lesson, lifted) and ask(student) == held
        assert learn.unkeep(student, lesson, protect) and ask(student) == ["prediction"] * 4
