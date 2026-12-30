"""Author the binding_transfer seed. All learning and prediction run in the graph."""
from __future__ import annotations

from pathlib import Path

from scripts import gen_function_practice_seed as functions
from scripts import practice_comparison, practice_completion, practice_forwarding, practice_local_names
from scripts import practice_callers, practice_checks, practice_effects as effects, practice_placements, practice_sequences
from scripts import practice_extensions, practice_members, practice_neighbours, practice_rows, practice_two_changes
from scripts import practice_observations as observations, practice_routines, practice_scope, practice_structure
from scripts import practice_chain, practice_layout, practice_relocation, practice_subtree, practice_surround, practice_units
from scripts.practice_seed_lib import at, bind, choose, concat, get, record, seed_text, spelling
from scripts.track_i_seed_lib import (
    A, And, AntiUnify, Append, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse,
    Argmax, Argmin, In, InN, IndexedMap, L, Let, MapList, MapSet, MinOver, Minus, N, Not, PAntiUnifyWitness,
    Lte, Or, Pick, Plus, Sort, StringConcat, Sum, Times,
    SetT, Slice, T, ToJsonString, Union, V, Vec, ZipWith, productions,
)

SEED = "binding_transfer"
OUT = Path(__file__).resolve().parents[1] / "seeds" / f"{SEED}.json"
WILD = Vec(L("·?·"))
PRACTICE = ["agent", "practises_binding", "practice"]
MEMORY = ["practice", "has_binding_pattern", "pattern"]
OBSERVED = N("practice", "binding_example")
EXAMPLES = V("training")
FOCUSED = Not(Eq(A("pattern", "focus"), L(None)))
TRAINING = IfThenElse(FOCUSED, get(A("pattern", "focus"), "members"), OBSERVED)
KEPT = N("practice", "binding_keep")
OWNER = Eq(A("practice", "owner"), V("agent"))
INSTRUCTED = Eq(A("practice", "instructed"), L(True))


def unary_library():
    # A template applies the confirmed body directly. No function name
    # is inserted into a file. Recheck the actual subgraph and every
    # dependency, including helpers called by other helpers.
    trials = MapSet(functions.STUDIES, "owner", A("owner", "current"))
    current = FilterList(trials, "op", And(functions.present(V("op")),
                                           functions.live("op", check_shadowing=False)))
    missing = Exists(A("op", "dependencies"), "dep", Not(In(V("dep"), V("live"))))
    unary = FilterList(V("live"), "op", And(Eq(Count(A("op", "parameters")), L(1)), Not(missing)))
    return Let("live", current, Sort(MapList(unary, "op", V("op"))))


def proof():
    # An edge may be removed or an observation amended while the lesson
    # stays live. A count cannot identify the evidence for a prediction.
    facts = MapSet(Union(OBSERVED, KEPT), "ex",
                  Vec(V("ex"), A("ex", "alongside"), A("ex", "reserved"), ToJsonString(Vec(
                      A("ex", "before"), A("ex", "after"), A("ex", "fixed_positions"),
                      A("ex", "site"), A("ex", "context"), A("ex", "source"), A("ex", "part"),
                      A("ex", "groups"), A("ex", "result_groups"), A("ex", "follow"), A("ex", "follow_site"),
                      A("ex", "separators"), A("ex", "value_kinds"), A("ex", "members"),
                      A("ex", "isolate"), A("ex", "frame"), A("ex", "chain"), A("ex", "neighbours"),
                      A("ex", "predecessor"), A("ex", "spellings"), A("ex", "field_names")))))
    content = Vec(V("ex"), ToJsonString(A("ex", "instruction")),
                  A("ex", "subject"), A("ex", "result_subject"), A("ex", "result_reserved"))
    field = A("ex", "field_shape")
    declarations = A("ex", "declarations")
    scopes = A("ex", "child_scopes")
    observed = IfThenElse(functions.present(scopes), Append(V("original"), ToJsonString(scopes)), V("original"))
    routes = A("ex", "body_routes")
    identity = IfThenElse(functions.present(routes), Append(V("basic"), ToJsonString(routes)), V("basic"))
    scope = A("ex", "compiler_scope")
    history = IfThenElse(functions.present(scope),
                         Append(V("source"), Vec(N("ex", "reads_definition"), ToJsonString(scope))), V("source"))
    words = MapSet(OBSERVED, "ex", bind(("source", content), ("basic", history), ("original", identity), ("data", observed),
                   ("shapes", IfThenElse(functions.present(field), Append(V("data"), field), V("data"))),
                   IfThenElse(functions.present(declarations), Append(V("shapes"), declarations), V("shapes"))))
    return Let("facts", facts, IfThenElse(INSTRUCTED, Vec(V("facts"), words), V("facts")))


UNFRAMED = And(Eq(A("ex", "isolate"), L(True)), Eq(A("ex", "frame"), L(None)))
READY = Not(Exists(OBSERVED, "ex", UNFRAMED))
CURRENT = And(READY, Eq(proof(), A("pattern", "evidence")),
              Eq(A("practice", "unit"), A("pattern", "unit")),
              Eq(A("practice", "linked"), A("pattern", "linked")))
# Only ordinary record induction, predictions and multi-lesson review
# can use a calculation. Do not expand the operator check in other rules.
APPLICABLE = And(CURRENT, IfThenElse(functions.present(A("pattern", "library")),
                                     Eq(A("pattern", "library"), unary_library()), L(True)))
# A change to the learned transformation or one of its exceptions can
# invalidate the replay even when the examples are still current. Keep
# the decoded signature separate so a missing shape remains a nonmatch.
DECISION = Vec(*(A("pattern", key) for key in (
    "owner", "unit", "linked", "evidence", "exclusions", "relation", "method", "status", "name", "focus",
    "library")))
VERIFIED = And(Eq(A("pattern", "owner"), V("agent")),
               Eq(A("pattern", "seal"), DECISION), practice_units.history_live(OBSERVED))
UNTESTED = And(Eq(A("pattern", "status"), L("pending")), Eq(A("pattern", "seal"), L(None)),
               Eq(A("pattern", "focus"), A("pattern", "pending_focus")))


def layout(fields):
    return MapList(fields, "field", at(V("field"), 0))


def signature(fields):
    # A demonstrated selector can have more than one kind. Decode all
    # other fields, then require its exact (kind, value) in the case table.
    masked = IndexedMap(fields, "cell", "i",
                        IfThenElse(Eq(V("i"), V("selector")), L(""), at(V("cell"), 0)))
    return Let("selector", learned("selector"),
               Vec(Vec(L("field_order"), IfThenElse(Eq(V("selector"), L(None)), layout(fields), masked))))


def values(fields):
    return MapList(fields, "field", at(V("field"), 1))


def constant(field):
    return Not(Eq(at(field, 1), WILD))


def uniform(side):
    return Eq(Count(MapSet(EXAMPLES, "ex", layout(A("ex", side)))), L(1))


def columns(side):
    # A witness maps each varying path (field index, value index) to the
    # original filler. Project only the varying fields. Do not store the
    # ephemeral path-keyed dictionaries or assume any traversal order.
    paths = {"type": "DictItems", "seq": at(at(V(side), 1), 0)}
    return MapList(paths, "kv", at(at(V("kv"), 0), 0))


def training_fields(side, linked):
    return get(V("ex"), side) if linked else A("ex", side)


def sources(inputs, index, side, *, linked=False, across_kinds=False):
    """Positions with the same value in every demonstration."""
    old = at(training_fields("before", linked), V("src"))
    new = at(training_fields(side, linked), index)
    # Paired observations also supply the destination kind. The
    # association must hold for every pair and survive typed replay.
    same = Eq(at(old, 1), at(new, 1)) if across_kinds else Eq(old, new)
    return FilterList(inputs, "src", Not(Exists(EXAMPLES, "ex", Not(same))))


def characters(text):
    # Slice counts Unicode characters even when a Text surface's Count
    # measures bytes. Use the character vector for every boundary offset.
    parts = {"type": "Split", "sep": L("\0"),
             "text": {"type": "Replace", "text": text, "old": L(""), "new": L("\0")}}
    return Slice(parts, L(1), L(-1))


def adjacency(text):
    pairs = ZipWith(V("chars"), Slice(V("chars"), L(1), L(None)),
                    "a", "b", Vec(V("a"), V("b")))
    return Let("chars", characters(text), MapSet(pairs, "pair", V("pair")))


def across(positions, fields):
    return {"type": "Fold", "source": positions, "init": SetT(),
            "acc_name": "seen", "var_name": "position",
            "body": Union(V("seen"), adjacency(at(at(fields, V("position")), 1)))}


def shared_structure():
    # A relation can stay in one field or move between them. Observe each
    # varying field separately and the varying part of the record as a whole.
    singles = MapList(V("ids"), "pos", Vec(V("pos")))
    groups = IfThenElse(Gt(Count(V("ids")), L(1)), Append(singles, V("ids")), singles)
    # AntiUnify on sets keeps the exact intersection. One distinguishing
    # example can remove an accidental shared relation.
    shared = AntiUnify(MapList(EXAMPLES, "ex", across(V("scope"), A("ex", "before"))))
    constraints = Let("ids", columns("left"), MapList(groups, "scope", Vec(V("scope"), shared)))
    return FilterList(constraints, "test", Gt(Count(at(V("test"), 1)), L(0)))


def roles(context):
    # An ordered chain of surrounding roles, starting at the observation.
    pairs = IndexedMap(context, "role", "depth", Vec(V("depth"), V("role")))
    return MapSet(pairs, "pair", V("pair"))


def facts(row, context):
    # Nonnegative offsets name enclosing roles. Negative offsets number
    # the observed fields. Keep them distinct even if their text agrees.
    cells = IndexedMap(row, "f", "i", Vec(Minus(L(-1), V("i")), V("f")))
    # A wrapper can change the distance to an enclosing role. If a
    # protected example alone had this role, retain that evidence too.
    # Matching only the enclosure calls for a contrast, never an edit.
    inside = MapSet(context, "role", Vec(L("inside"), V("role")))
    return Union(Union(roles(context), inside), MapSet(cells, "cell", V("cell")))


def exclusions():
    # Each fact unique to a protected observation is one possible reason
    # to leave it alone. Eliminate any reason contradicted by a positive.
    observed = {"type": "Fold", "source": OBSERVED, "init": SetT(),
                "acc_name": "seen", "var_name": "ex",
                "body": Union(V("seen"), facts(
                    IfThenElse(Eq(A("ex", "follow"), L(None)), A("ex", "before"), at(A("ex", "follow"), 0)),
                    A("ex", "context")))}
    remaining = {"type": "Difference", "a": facts(A("keep", "before"), A("keep", "context")),
                 "b": V("observed")}
    return IfThenElse(Gt(Count(KEPT), L(0)),
                      Let("observed", observed, MapSet(KEPT, "keep", remaining)), SetT())


def addressed(index):
    selected = get(A("request", "document"), "targets")
    return And(Or(Eq(selected, L(None)), In(index, selected)), practice_layout.eligible(index, TRAINING),
               practice_scope.eligible(at(A("request", "contexts"), index)))


def within_answer(proposal):
    # Unresolved exceptions are still worth reporting, even when a
    # confirmation cannot authorise a prediction at that location.
    offered = A("request", "answer_scope")
    included = Or(Eq(offered, L(None)), In(V("case_index"), offered),
                  Eq(get(V("result"), "status"), L("uncertain_exception")))
    return Let("result", proposal, IfThenElse(included, V("result"), record(status=L("outside_pattern"))))


def reserved_at(index):
    group = at(A("request", "environments"), index)
    return IfThenElse(Eq(group, L(None)), SetT(), at(A("request", "reservations"), group))


def observed_spellings():
    # A replacement may come from the teacher, while a use may appear
    # for the first time in the new document. Compare both by compiler name.
    extra = A("ex", "spellings")
    return {"type": "Fold", "source": OBSERVED, "init": record(),
            "var_name": "ex", "acc_name": "seen",
            "body": IfThenElse(Eq(extra, L(None)), V("seen"),
                               {"type": "DictMerge", "a": V("seen"), "b": extra})}


def with_spellings(proposal):
    extra = at(get(A("request", "document"), "spellings"), V("case_index"))
    names = IfThenElse(Eq(extra, L(None)), V("examples_map"),
                       {"type": "DictMerge", "a": V("examples_map"), "b": extra})
    return bind(("compiler_names", names), ("has_alias", Gt(Count(V("compiler_names")), L(0))), proposal)


def identifier(field):
    text = at(field, 1)
    return IfThenElse(V("has_alias"), spelling(text, V("compiler_names")), text)


def scope_fields(fields, groups):
    # String content and an attribute's name do not resolve a local.
    # The receiver, an expression used as an index and another use
    # of the same spelling in this record still can.
    group, i = V("range"), V("slot_index")
    kind = at(V("slot"), 0)
    prefix = StringConcat(L("python/"), A("practice", "unit"))

    def child(role, syntax):
        return And(Eq(kind, StringConcat(prefix, L(role))),
                   In(Vec(i, Plus(i, L(1)), L(syntax)), V("spans")))

    def terminal(role, syntax, position):
        inside = And(Eq(at(group, 2), L(syntax)), Lte(at(group, 0), i), position)
        return And(Eq(kind, StringConcat(prefix, L(role))), Exists(V("spans"), "range", inside))

    # Python's final identifier in an attribute expression is the
    # member name. An earlier identifier may be the receiver itself.
    data = Or(child("/string.item", "string_content"), child("/attribute.attribute", "identifier"),
              terminal("/string_content", "string", Gt(at(group, 1), i)),
              terminal("/identifier", "keyword_argument", Eq(at(group, 0), i)),
              terminal("/identifier", "attribute", Eq(at(group, 1), Plus(i, L(1)))))
    slots = IndexedMap(fields, "slot", "slot_index", IfThenElse(data, L(None), V("slot")))
    return Let("spans", groups, IfThenElse(Gt(Count(V("spans")), L(0)),
               FilterList(slots, "slot", Not(Eq(V("slot"), L(None)))), fields))


def instruction_fields(fields, side):
    # Aligned, fixed records have the same group addresses as the
    # verified lesson. Insertions can shift addresses. Keep all of
    # their original checks until each position can be established.
    aligned = And(INSTRUCTED, Eq(learned("span"), L(None)))
    return IfThenElse(aligned, scope_fields(fields, learned(side)), fields)


def enclosed_changes(before, after, *, contained=False):
    # Narrower bindings restrict a substitution. They cannot supply
    # free inputs to a larger change. Count repeated uses separately.
    names = at(get(A("request", "document"), "enclosed"), V("case_index"))
    if contained:
        # Whole records and older observations can lack positions. Keep
        # their full protection. Only a disjoint span can exclude a name.
        spans = at(get(A("request", "document"), "enclosed_spans"), V("case_index"))
        binds = In(V("inner_name"), at(V("scope"), 2))
        overlap = And(Gt(V("end"), at(V("scope"), 0)), Gt(at(V("scope"), 1), V("start")))
        in_scope = Or(Not(Exists(V("spans"), "scope", binds)),
                      Exists(V("spans"), "scope", And(binds, overlap)))
        names = Let("spans", spans, IfThenElse(And(Gt(Count(V("spans")), L(0)), Gt(V("end"), V("start"))),
                                             FilterList(names, "inner_name", in_scope), names))

    def hits(fields):
        return Count(FilterList(fields, "slot", Eq(identifier(V("slot")), V("inner_name"))))

    changed = FilterList(V("inner_names"), "inner_name", Not(Eq(hits(before), hits(after))))
    return Let("inner_names", names, IfThenElse(Gt(Count(V("inner_names")), L(0)),
               MapSet(changed, "name", V("name")), SetT()))


def respect_reservations(proposal):
    # A value can denote something else where it has a local meaning.
    # Never assume that a free substitution can remove or capture it.
    status = get(V("proposal"), "status")
    reserved = V("reserved")
    output = get(V("proposal"), "output")

    def used(fields):
        name = identifier(V("field"))
        return MapSet(FilterList(fields, "field", In(name, V("names"))), "field", name)

    def conflict(names, before, after):
        return Let("names", names, And(Gt(Count(V("names")), L(0)), Eq(Count(before), Count(after)),
                                       Not(Eq(used(before), used(after)))))

    changed_in_lesson = Exists(OBSERVED, "ex", conflict(A("ex", "reserved"), A("ex", "before"), A("ex", "after")))
    unconfirmed = In(status, SetT(L("uncertain_constant"), L("same_field"), L("displaced_field")))
    question = And(Eq(A("request", "status"), L("need_distinct_examples")), unconfirmed,
                   Or(conflict(reserved, learned("before"), learned("after")), changed_in_lesson))
    proposed = get(V("proposal"), "parts")
    has_parts = Gt(Count(proposed), L(0))
    parts = IfThenElse(has_parts, proposed, Vec(A("pattern", "relation")))
    grouped = Or(has_parts, And(Eq(status, L("prediction")),
                 Eq(A("pattern", "method"), L("span")), Not(Eq(learned("group"), L(None)))))

    def changed(names):
        return Let("names", names, Not(Eq(used(get(V("part"), "before")), used(get(V("part"), "after")))))

    capture = And(grouped, Exists(parts, "part", Or(changed(reserved),
                                                   Exists(OBSERVED, "ex", changed(A("ex", "reserved"))))))
    # A teacher can also choose to add the same fixed wording. Apply
    # the same capture check to additions learned by column.
    longer = And(In(A("pattern", "method"), SetT(L("record"), L("member"))), Gt(Count(output), Count(V("case"))),
                 captures_added(V("case"), output))
    prediction = And(Eq(status, L("prediction")), IfThenElse(
        INSTRUCTED, Not(instructed_bindings(reserved, output)), Or(conflict(reserved, V("case"), output), longer)))
    offer = Or(And(Eq(A("request", "status"), L("need_distinct_examples")), unconfirmed),
               And(Eq(A("pattern", "method"), L("recall")), In(status, SetT(L("uncertain_scope"), L("new_context")))))
    reference_changes = enclosed_changes(instruction_fields(V("case"), "groups"),
                                         instruction_fields(output, "result_groups"))
    inner = Or(And(Eq(status, L("prediction")), Gt(Count(reference_changes), L(0))),
               And(offer, Gt(Count(enclosed_changes(learned("before"), learned("after"))), L(0))))
    addition = And(In(status, SetT(L("prediction"), L("uncertain_constant"))),
                   practice_extensions.conflict(learned, TRAINING, V("case_index"), reserved_at, constant))
    blocked = record(status=L("uncertain_exception"), reasons=L("reserved"),
                     missing=IfThenElse(INSTRUCTED, missing_binding(reserved, output), L(None)))
    return bind(
        ("proposal", proposal), ("reserved", reserved_at(V("case_index"))),
        choose((inner, record(status=L("uncertain_exception"), reasons=L("reserved"))),
               (And(INSTRUCTED, Eq(status, L("prediction")), Not(Eq(learned("rename"), L(None)))),
                name_question(reserved, output)),
               (Or(question, prediction, capture, addition), blocked), default=V("proposal")))


def respect_exclusions(proposal):
    # If only some surviving explanations apply, request a contrast
    # instead of guessing which one the instructor meant.
    guards = A("pattern", "exclusions")
    match = Exists(guards, "guard", Covers(V("guard"), V("facts")))
    partial = Exists(guards, "guard", Gt(Count(
        {"type": "Intersect", "a": V("guard"), "b": V("facts")}), L(0)))
    check = choose(
        (match, record(status=L("preserved"))),
        (And(partial, Not(Eq(get(V("answer"), "missing"), L(None)))),
         record(status=L("uncertain_exception"), reasons=L("partial_match"))),
        (And(In(get(V("answer"), "status"), SetT(L("prediction"), L("uncertain_constant"), L("select_site"),
                                                  L("displaced_field"), L("same_field"), L("named_part"), L("uncertain_scope"),
                                                  L("new_context"), L("word_offer"))), partial),
         record(status=L("uncertain_exception"), reasons=L("partial_match"))),
        default=V("answer"))
    current = facts(V("case"), at(A("request", "contexts"), V("case_index")))
    return Let("answer", proposal,
               IfThenElse(Gt(Count(guards), L(0)), Let("facts", current, check), V("answer")))


def location(name):
    return Vec(A(name, "source"), A(name, "site"))


def role_kind(role):
    # Context may contain a bare role or a (kind, identity) pair.
    paired = And(Eq(Count(role), L(2)), Eq(role, Vec(at(role, 0), at(role, 1))))
    return IfThenElse(paired, at(role, 0), L(None))


def provisional_roles():
    # Two observations can disagree about a role just once. Require an
    # independent witness of that variability, or an explicit exception
    # for this same cue and role, before generalising to an unseen value.
    def role(name):
        return at(A(name, "context"), V("depth"))

    known = MapSet(EXAMPLES, "ex", role("ex"))
    remaining = FilterList(EXAMPLES, "ex", Not(Eq(location("ex"), location("omit"))))
    # A change in a different source can refute a constant established
    # at independent sites. Removing that single contrast should not
    # erase what the instructor just demonstrated across sources.
    sites = FilterList(V("rest"), "ex", Gt(Count(A("ex", "site")), L(0)))
    origin = A("omit", "source")
    independent = And(Gt(Count(origin), L(0)),
                      Gt(Count(MapSet(sites, "ex", location("ex"))), L(1)),
                      Not(Exists(V("rest"), "ex", Or(Eq(A("ex", "source"), origin),
                                                      Eq(Count(A("ex", "source")), L(0))))))
    fragile = Exists(EXAMPLES, "omit", Let("rest", remaining,
                     And(Eq(Count(MapSet(V("rest"), "ex", role("ex"))), L(1)), Not(independent))))
    excepted = Exists(KEPT, "keep", And(Eq(A("keep", "before"), A("sample", "before")),
                                         Covers(V("common"), roles(A("keep", "context"))),
                                         Not(Eq(role("keep"), L(None))),
                                         Not(In(role("keep"), V("known")))))
    provisional = And(Gt(Count(V("known")), L(1)), Not(In(L(None), V("known"))),
                      fragile, Not(excepted))
    # A shared named part seen in different named containers provides
    # evidence for varying the container's identity within the same kind.
    # A single container stays in the intersection. An unanchored name
    # still needs the independent contrast above.
    inner = Exists(V("common"), "fact", And(Gt(V("depth"), at(V("fact"), 0)),
                   Not(Eq(role_kind(at(V("fact"), 1)), L(None)))))
    names = MapSet(V("known"), "value", role_kind(V("value")))
    named = And(Gt(Count(V("known")), L(1)), Eq(Count(V("kinds")), L(1)),
                Not(In(L(None), V("kinds"))))
    test = Let("tentative", provisional,
               IfThenElse(named, Vec(V("depth"), V("known"), Pick(V("kinds")), Or(Not(V("tentative")), inner)),
                          IfThenElse(V("tentative"), Vec(V("depth"), V("known")), L(None))))
    return FilterList(
        IndexedMap(A("sample", "context"), "role", "depth", bind(("known", known), ("kinds", names), test)),
        "test", Not(Eq(V("test"), L(None))))


def exemplar():
    # Separate locations support exact recall. They say nothing about how
    # to vary the observed fields. Keep the shared positional roles.
    named = FilterList(EXAMPLES, "ex", Gt(Count(A("ex", "site")), L(0)))
    distinct = MapSet(named, "ex", location("ex"))
    return Let("common", AntiUnify(MapList(EXAMPLES, "ex", roles(A("ex", "context")))),
               record(method=L("recall"), locations=Count(distinct), provisional=provisional_roles(),
                      before=A("sample", "before"), after=A("sample", "after"), roles=V("common")))


def structure():
    # When the instructor identifies the unit, a binding that passes
    # every variable field through intact can treat them as symbols.
    # Retain spelling constraints for unaccounted discards. An explicit
    # fixed response explains only the fields the question varied.
    fixed = Exists(EXAMPLES, "ex", In(V("source"), A("ex", "fixed_positions")))
    copied = Exists(V("routes"), "route", In(V("source"), V("route")))
    lost = Exists(columns("left"), "source", Not(Or(copied, fixed)))
    whole = And(Not(Eq(A("practice", "unit"), L(None))), Not(lost))
    return IfThenElse(whole, Vec(), shared_structure())


def induce(*, leading=False, linked=False, joined=False, instructed=False, routine=False, rows=False):
    paired = linked or instructed or routine or rows

    def observations(side, index):
        fields = training_fields(side, paired)
        if leading:
            fields = Slice(fields, L(0), at(V("boundary"), index))
        return PAntiUnifyWitness(MapList(EXAMPLES, "ex", fields))

    details = (dict(method=L("lead"), context=at(V("boundary"), 2), added=at(V("boundary"), 3),
                    scope=shared_containers()) if leading else dict(method=L("record"), structure=structure()))

    if not (leading or paired):
        details["extension"] = practice_extensions.insertion(at(V("left"), 0), at(V("right"), 0), residual)

    if routine or rows:
        details = dict(method=L("routine" if routine else "rows"))
    elif instructed:
        details = dict(method=L("instruction"), length=V("length"), scope=V("scope"),
                       local_words=V("local_words"), span=V("span"), effect=V("effect"), enclosing=V("enclosing"),
                       groups=V("groups"), result_groups=V("result_groups"), rename=V("rename"),
                       exchange=V("exchange"))
    elif linked:
        details = dict(method=L("linked"), first=V("first_site"), next=V("next_site"), agreements=link_agreements())
        if joined:
            details.update(column=V("column"), separator=get(V("join"), "separator"), prepend=get(V("join"), "prepend"))

    # A map entry is a set of possible sources, never a tie broken by order.
    # Preserve equality constraints on inputs even when a value disappears.
    groups = MapSet(V("ids"), "pos", sources(V("ids"), V("pos"), "before", linked=paired, across_kinds=paired))
    aliases = Let("ids", columns("left"), Sort(FilterList(
        groups, "related", Gt(Count(V("related")), L(1)))))
    routes = Let("ids", columns("left"),
                 IndexedMap(at(V("right"), 0), "dest", "pos",
                     IfThenElse(constant(V("dest")), Vec(),
                                sources(V("ids"), V("pos"), "after", linked=paired, across_kinds=paired))))
    return bind(
        ("left", observations("before", 0)), ("right", observations("after", 1)), ("routes", routes),
        record(before=at(V("left"), 0), after=at(V("right"), 0),
               aliases=aliases, routes=V("routes"), **details))


def learned(key):
    return get(A("pattern", "relation"), key)


def render(fields, *, across_kinds=False, read=learned):
    source = at(fields, at(at(read("routes"), V("pos")), 0))
    copied = Vec(at(V("cell"), 0), at(source, 1)) if across_kinds else source
    return IndexedMap(read("after"), "cell", "pos", IfThenElse(constant(V("cell")), V("cell"), copied))


def disagreements(fields, *, read=learned, across_kinds=False):
    value = at(fields, V("pos"))
    if across_kinds:
        value = at(value, 1)
    return FilterList(read("aliases"), "group",
        Gt(Count(MapSet(V("group"), "pos", value)), L(1)))


def reverse(seq):
    return {"type": "Reverse", "seq": seq}


def first_difference(comparisons):
    return bind(
        ("same", comparisons),
        ("offsets", IndexedMap(V("same"), "ok", "i",
                               IfThenElse(V("ok"), L(None), V("i")))),
        MinOver(FilterList(V("offsets"), "offset", Not(Eq(V("offset"), L(None)))),
                "mismatch", V("mismatch"), Count(V("same"))))


def prefix_size(a, b):
    return first_difference(ZipWith(a, b, "a", "b", Eq(V("a"), V("b"))))


def residual(before=None, after=None):
    # Strip the shared beginning first. The shared end must not overlap it.
    if before is None:
        before, after = A("ex", "before"), A("ex", "after")
    return bind(
        ("start", prefix_size(before, after)),
        ("x", Slice(before, V("start"), L(None))),
        ("y", Slice(after, V("start"), L(None))),
        ("tail", prefix_size(reverse(V("x")), reverse(V("y")))),
        ("end", Minus(Count(V("x")), V("tail"))),
        record(left=reverse(Slice(before, L(0), V("start"))),
               right=Slice(V("x"), V("end"), L(None)),
               old=Slice(V("x"), L(0), V("end")),
               new=Slice(V("y"), L(0), Minus(Count(V("y")), V("tail")))))


def common_prefix(rows):
    # Work outwards from the change. A tie for shortest is immaterial,
    # since all returned values have to agree across every row.
    agrees = Not(Exists(V("rows"), "row", Not(Eq(at(V("row"), V("i")), V("cell")))))
    return bind(
        ("rows", rows),
        ("short", Argmin(V("rows"), "row", Count(V("row")))),
        ("extent", first_difference(IndexedMap(V("short"), "cell", "i", agrees))),
        Slice(V("short"), L(0), V("extent")))


def shared_boundary(side):
    return common_prefix(MapList(V("deltas"), "d", get(V("d"), side)))


def containers(context):
    # An enclosing role may move up or down as a record gains or
    # loses intermediate layers. Retain membership, not depth.
    return MapSet(context, "role", V("role"))


def shared_containers():
    return IfThenElse(Eq(A("practice", "unit"), L(None)), SetT(),
                      AntiUnify(MapList(EXAMPLES, "ex", containers(A("ex", "context")))))


def link_boundary(side):
    # Keep shared literals even when there is a variable next to the
    # insertion. The nearest common field kinds define the alignment.
    changes = MapList(EXAMPLES, "ex", get(V("ex"), side))
    rights = MapSet(V("deltas"), "d", get(V("d"), "right"))
    kinds = common_prefix(MapList(V("deltas"), "d", layout(get(V("d"), "left"))))
    left = MapList(V("deltas"), "d", reverse(Slice(get(V("d"), "left"), L(0), Count(V("kinds")))))
    return bind(
        ("deltas", changes), ("kinds", kinds), ("rights", rights), ("right", Pick(V("rights"))),
        IfThenElse(And(Eq(Count(V("rights")), L(1)),
                       Or(Gt(Count(shared_boundary("left")), L(0)), Gt(Count(V("right")), L(0)))),
                   Vec(at(PAntiUnifyWitness(left), 0), V("right")), L(None)))


def link_agreements():
    # A value at the old site can identify the intended destination.
    # Keep all the equalities, including those between variable fields.
    def context(side, name):
        width = Count(at(V(name), 0))
        return reverse(Slice(get(get(V("ex"), side), "left"), L(0), width))

    pairs = MapList(EXAMPLES, "ex", record(before=context("first", "first_site"),
                                           after=context("second", "next_site")))
    first = at(V("first_site"), 0)
    positions = FilterList(IndexedMap(first, "f", "i", IfThenElse(constant(V("f")), L(None), V("i"))),
                           "i", Not(Eq(V("i"), L(None))))
    equal = sources(V("positions"), V("i"), "after", linked=True)
    links = IndexedMap(at(V("next_site"), 0), "f", "i",
                       IfThenElse(constant(V("f")), Vec(), equal))
    return bind(("training", pairs), ("positions", positions), links)


def text_part(text):
    return And(text_candidate(text), Gt(Count(text), L(0)), Eq(Slice(text, L(0), L(None)), text))


def join_operation(prepend):
    # The only candidates are varying values observed in the first
    # addition. Each must explain the entire change to the second field.
    delta = get(V("ex"), "second")
    old, new = (payload(get(delta, side), 0) for side in ("old", "new"))
    value = payload(get(V("ex"), "before"), V("source"))
    left, right = (value, old) if prepend else (old, value)
    middle = Slice(new, Count(characters(left)), Minus(Count(characters(new)), Count(characters(right))))
    separator = IfThenElse(And(text_part(left), text_part(right), text_part(new)),
                           Let("glue", middle, IfThenElse(Eq(StringConcat(left, V("glue"), right), new),
                                                          V("glue"), L(None))), L(None))
    valid = And(Eq(Count(V("gaps")), L(1)), Not(In(L(None), V("gaps"))),
                Gt(Count(MapSet(EXAMPLES, "ex", value)), L(1)))
    option = Let("gaps", MapSet(EXAMPLES, "ex", separator),
                 IfThenElse(valid, record(source=V("source"), separator=Pick(V("gaps")), prepend=L(prepend)),
                            L(None)))
    return IndexedMap(get(Pick(EXAMPLES), "before"), "part", "source", option)


def joined_relation():
    # An addition may be embedded inside a scalar instead of appearing
    # as a new field. Keep the full target as context for matching keys.
    change = get(V("ex"), "second")
    old, new = get(change, "old"), get(change, "new")
    replaced = And(Eq(Count(old), L(1)), Eq(layout(old), layout(new)))
    column = Count(get(change, "left"))
    applicable = And(Not(Exists(EXAMPLES, "ex", Not(replaced))),
                     Eq(Count(MapSet(EXAMPLES, "ex", column)), L(1)),
                     Eq(Count(MapSet(EXAMPLES, "ex", layout(get(V("ex"), "target")))), L(1)),
                     Gt(Count(MapSet(EXAMPLES, "ex", old)), L(1)))
    options = FilterList(concat(join_operation(False), join_operation(True)),
                         "op", Not(Eq(V("op"), L(None))))
    # Expose the transferred value to the existing binding learner.
    before = get(V("ex"), "before")
    piece = Vec(at(at(new, 0), 0), payload(before, get(V("join"), "source")))
    target = get(V("ex"), "target")
    observations = MapList(EXAMPLES, "ex",
                           record(first=get(V("ex"), "first"), before=before, after=Vec(piece),
                                  second=record(left=reverse(target), right=Slice(target, L(0), L(0)))))
    learn = bind(
        ("join", at(V("options"), 0)), ("column", Let("ex", Pick(EXAMPLES), column)),
        ("training", observations), ("next_site", link_boundary("second")),
        IfThenElse(Eq(V("next_site"), L(None)), record(method=L("linked"), reason=L("need_insertion_context")),
                   induce(linked=True, joined=True)))
    return IfThenElse(applicable,
        Let("options", options, IfThenElse(Eq(Count(V("options")), L(1)), learn,
                                         record(method=L("linked"), reason=L("need_unique_join")))),
        record(method=L("linked"), reason=L("need_additions")))


def linked_relation():
    # Present two additions to the normal record learner as one observation.
    # The source of every variable output must be recoverable from the first.
    follow = A("ex", "follow")
    first, second = V("first"), V("second")
    row = bind(
        ("first", residual()), ("second", residual(at(follow, 0), at(follow, 1))),
        record(first=first, second=second, before=get(first, "new"), after=get(second, "new"), target=at(follow, 0)))
    invalid = Exists(EXAMPLES, "ex", Or(
        Eq(follow, L(None)), *(Gt(Count(fields), L(256)) for fields in
                              (A("ex", "before"), A("ex", "after"), at(follow, 0), at(follow, 1)))))

    def addition(site):
        delta = get(V("ex"), site)
        return And(Eq(Count(get(delta, "old")), L(0)), Gt(Count(get(delta, "new")), L(0)))

    additions = Not(Exists(EXAMPLES, "ex", Not(addition("first"))))
    conflict = Exists(EXAMPLES, "ex", Exists(EXAMPLES, "other",
        And(Eq(get(V("ex"), "before"), get(V("other"), "before")),
            Not(Eq(get(V("ex"), "after"), get(V("other"), "after"))))))
    equal_kinds = And(*(Eq(Count(MapSet(EXAMPLES, "ex", layout(get(V("ex"), side)))), L(1))
                        for side in ("before", "after")))
    distinct = Gt(Count(MapSet(EXAMPLES, "ex", get(V("ex"), "before"))), L(1))

    def failed(why):
        return record(method=L("linked"), reason=L(why))

    learn = bind(
        ("training", MapList(EXAMPLES, "ex", row)),
        ("first_site", link_boundary("first")), ("next_site", link_boundary("second")),
        choose((Not(additions), failed("need_additions")),
               (conflict, failed("contradictory_examples")),
               (Not(distinct), failed("need_distinct_examples")),
               (Not(equal_kinds), failed("inconsistent_layout")),
               (Eq(V("first_site"), L(None)), failed("need_insertion_context")),
               (Exists(EXAMPLES, "ex", Not(addition("second"))), joined_relation()),
               (Eq(V("next_site"), L(None)), failed("need_insertion_context")),
               default=induce(linked=True)))
    return choose((Lte(Count(EXAMPLES), L(1)), failed("need_distinct_examples")),
                  (Or(Gt(Count(EXAMPLES), L(32)), invalid), failed("unsupported_pair")),
                  default=learn)


def linked_offset(fields, boundary):
    return Minus(Count(fields), Count(at(boundary, 1)))


def left_context(fields, boundary):
    stop = linked_offset(fields, boundary)
    return Slice(fields, Minus(stop, Count(at(boundary, 0))), stop)


def at_boundary(fields, boundary):
    left, right = at(boundary, 0), at(boundary, 1)
    stop = linked_offset(fields, boundary)
    return And(Lte(Count(fields), L(256)), Lte(Count(left), stop),
               Eq(Slice(fields, stop, L(None)), right),
               Covers(left, left_context(fields, boundary)))


def linked_match(cause, target):
    broken = IndexedMap(learned("agreements"), "route", "i",
                        Exists(V("route"), "j", Not(Eq(at(V("src"), V("j")), at(V("dst"), V("i"))))))
    return bind(("src", left_context(cause, learned("first"))),
                ("dst", left_context(target, learned("next"))),
                Not(In(L(True), broken)))


def with_addition(fields, extra, boundary):
    return concat(concat(Slice(fields, L(0), linked_offset(fields, boundary)), extra), at(boundary, 1))


def fresh_transfer(fields, extra):
    # If the target already uses a carried value it could already
    # implement the request, possibly in another form.
    carried = at(at(extra, at(V("route"), 0)), 1)
    return Let("present", values(fields), Not(Exists(learned("routes"), "route",
               And(Gt(Count(V("route")), L(0)), In(carried, V("present"))))))


def follow_output(fields, extra):
    boundary, column = learned("next"), learned("column")
    old = payload(fields, column)
    part = payload(V("transfer"), 0)
    sep = learned("separator")
    prepend = learned("prepend")
    piece = IfThenElse(prepend, StringConcat(part, sep), StringConcat(sep, part))
    written = IfThenElse(prepend, StringConcat(V("piece"), old), StringConcat(old, V("piece")))
    novel = Eq({"type": "StrCount", "text": old, "sub": V("piece")}, L(0))
    joined = IndexedMap(fields, "cell", "i",
                        IfThenElse(Eq(V("i"), column), Vec(at(V("cell"), 0), written), V("cell")))
    valid = And(Eq(Count(fields), Count(at(boundary, 0))), text_part(old), text_part(part), novel)
    return Let("transfer", render(extra, across_kinds=True),
               IfThenElse(Eq(column, L(None)), with_addition(fields, V("transfer"), boundary),
                          Let("piece", piece, IfThenElse(valid, joined, L(None)))))


def same_fields(actual, expected):
    # Compare both the role and value of each field. Equal text may be
    # held as a symbol on input and as computed text after concatenation.
    equal = And(Eq(at(V("a"), 0), at(V("b"), 0)), Eq(at(V("a"), 1), at(V("b"), 1)))
    return Let("actual", actual, And(Eq(Count(V("actual")), Count(expected)),
                                     Not(In(L(False), ZipWith(V("actual"), expected, "a", "b", equal)))))


def linked_replay():
    cause = A("ex", "before")
    follow = A("ex", "follow")
    target = at(follow, 0)
    first, second = learned("first"), learned("next")
    extra = V("extra")
    valid = Let("extra", get(residual(), "new"),
                And(Covers(learned("before"), extra), at_boundary(cause, first), at_boundary(target, second),
                    linked_match(cause, target), Eq(with_addition(cause, extra, first), A("ex", "after")),
                    fresh_transfer(cause, extra), fresh_transfer(target, extra),
                    same_fields(follow_output(target, extra), at(follow, 1))))
    return choose(
        (Not(Eq(learned("reason"), L(None))), learned("reason")),
        (unbound(A("pattern", "relation")), L("unbound_output")),
        (Not(Exists(learned("routes"), "r", Gt(Count(V("r")), L(0)))), L("no_transfer")),
        (And(Not(Eq(learned("column"), L(None))),
             Not(Exists(learned("agreements"), "r", Gt(Count(V("r")), L(0))))), L("no_shared_key")),
        (Exists(EXAMPLES, "ex", Not(valid)), L("replay_failed")),
        default=L("supported"))


def linked_input(source="request"):
    trigger = A(source, "trigger")
    before, after = at(trigger, 0), at(trigger, 1)
    extra = V("extra")
    valid = And(Eq(Count(get(V("change"), "old")), L(0)),
                recognized(extra), Covers(values(learned("before")), values(extra)),
                at_boundary(before, learned("first")), fresh_transfer(before, extra),
                Eq(Count(disagreements(values(extra))), L(0)),
                Eq(with_addition(before, extra, learned("first")), after))
    extract = bind(("change", residual(before, after)), ("extra", get(V("change"), "new")),
                   IfThenElse(valid, extra, L(None)))
    return IfThenElse(And(Not(Eq(trigger, L(None))), Lte(Count(before), L(256)), Lte(Count(after), L(256))),
                      extract, L(None))


def linked_prediction():
    fields, extra = V("case"), V("addition")
    keyed = And(Not(Eq(A("request", "ordinal"), L(None))),
                Exists(learned("agreements"), "r", Gt(Count(V("r")), L(0))))
    boundary = learned("next")
    return choose(
        (Or(Eq(extra, L(None)), Not(at_boundary(fields, boundary))), record(status=L("outside_pattern"))),
        (Not(linked_match(at(A("request", "trigger"), 0), fields)), record(status=L("outside_pattern"))),
        (Not(fresh_transfer(fields, extra)), record(status=L("target_present"))),
        default=Let("output", follow_output(fields, extra), choose(
            (Eq(V("output"), L(None)), record(status=L("target_present"))),
            (And(Not(keyed), Eq(get(A("request", "document"), "targets"), L(None))), record(status=L("select_site"))),
            default=record(status=L("prediction"), output=V("output")))))


def unique_group(groups, start, end):
    # A boundary with multiple interpretations cannot identify a role.
    parts = FilterList(groups, "part", And(Eq(at(V("part"), 0), start), Eq(at(V("part"), 1), end)))
    roles = MapSet(parts, "part", at(V("part"), 2))
    return Let("kinds", roles, IfThenElse(Eq(Count(V("kinds")), L(1)), Pick(V("kinds")), L(None)))


def leading_contexts(fields, groups, width):
    # The group may begin with an opening marker just before the
    # separator or with the first item just after it.
    stop = Count(fields)
    start = Minus(width, L(2))
    options = FilterList(groups, "part", And(Eq(at(V("part"), 1), stop),
                         In(at(V("part"), 0), SetT(start, width))))
    part = V("part")
    value = Vec(V("root"), Minus(at(part, 0), width), at(part, 2))
    return Let("root", unique_group(groups, L(0), stop),
               IfThenElse(Eq(V("root"), L(None)), SetT(), MapSet(options, "part", value)))


def leading_evidence():
    # From the first difference counting backwards, cross one common
    # separator. The inserted region must form a complete new group.
    old, new = A("ex", "before"), A("ex", "after")
    tail = prefix_size(reverse(old), reverse(new))
    width, stop = V("width"), V("stop")
    initial = Slice(old, L(0), width)
    result = Slice(new, L(0), Plus(stop, L(1)))
    fits = And(Gt(V("tail"), L(1)), Gt(width, L(2)), Lte(width, L(64)),
               Gt(stop, width), Lte(stop, L(192)), Eq(initial, Slice(new, L(0), width)))
    # A single original item can occupy exactly the same span as
    # its container. Require a unique role retained in both versions.
    roles = {"type": "Intersect", "a": leading_contexts(old, A("ex", "groups"), width),
             "b": leading_contexts(new, A("ex", "result_groups"), width)}
    valid = And(Not(Eq(V("added"), L(None))), Eq(Count(V("roles")), L(1)))
    evidence = Vec(width, Plus(stop, L(1)), Pick(V("roles")), V("added"), layout(initial), layout(result))
    return bind(
        ("tail", tail), ("width", Plus(Minus(Count(old), V("tail")), L(1))),
        ("stop", Minus(Count(new), V("tail"))),
        IfThenElse(fits, bind(
            ("added", unique_group(A("ex", "result_groups"), width, stop)),
            ("roles", roles), IfThenElse(valid, evidence, L(None))), L(None)))


def leading_relation():
    # Bind the observed head using the ordinary record learner. The
    # opaque remainder can be arbitrarily different across examples.
    width = at(V("boundary"), 0)
    before = A("ex", "before")
    heads = MapSet(EXAMPLES, "ex", Slice(before, L(0), width))
    tails = MapSet(EXAMPLES, "ex", Slice(before, width, L(None)))
    return bind(
        ("options", MapSet(EXAMPLES, "ex", leading_evidence())),
        ("boundary", Pick(V("options"))),
        IfThenElse(And(Eq(Count(V("options")), L(1)), Not(Eq(V("boundary"), L(None))),
                       Gt(Count(heads), L(1)), Gt(Count(tails), L(1))),
                   induce(leading=True), L(None)))


def leading_present(fields, groups):
    # Conservatively withhold a second insertion if a group with the
    # same layout is already present, including a locally modified one.
    start, stop = at(V("part"), 0), at(V("part"), 1)
    added = Slice(learned("after"), Count(learned("before")), Minus(Count(learned("after")), L(1)))
    same = And(Eq(at(V("part"), 2), learned("added")), Eq(Minus(stop, start), Count(V("shape"))),
               Eq(layout(Slice(fields, start, stop)), V("shape")))
    return Let("shape", layout(added), Exists(groups, "part", same))


def leading_output(fields):
    return concat(render(fields), Slice(fields, Count(learned("before")), L(None)))


def leading_replay():
    fields = A("ex", "before")
    fits = And(Not(leading_present(fields, A("ex", "groups"))),
               Eq(leading_output(fields), A("ex", "after")))
    return IfThenElse(Or(unbound(A("pattern", "relation")), Exists(EXAMPLES, "ex", Not(fits))),
                      L("replay_failed"), L("supported"))


def leading_prediction():
    fields = V("case")
    groups = at(A("request", "groups"), V("case_index"))
    width = Count(learned("before"))
    initial = Slice(fields, L(0), width)
    match = And(Gt(Count(fields), width), recognized(initial), Covers(values(learned("before")), values(initial)),
                In(learned("context"), leading_contexts(fields, groups, width)))
    conflicts = disagreements(initial)
    return choose(
        (Not(match), record(status=L("outside_pattern"))),
        (Gt(Count(conflicts), L(0)), record(status=L("need_contrast"), positions=conflicts)),
        (leading_present(fields, groups), record(status=L("target_present"))),
        (And(Eq(get(A("request", "document"), "targets"), L(None)), Not(effects.TESTING)),
         record(status=L("select_site"))),
        default=within_scope(leading_output(fields)))


def extension_role(fields, groups, width):
    # A complete prefix, one linking field, and a varying field which
    # completes the enclosing group. Require the entire remainder
    # to form one corresponding group, ruling out longer chains.
    stop = Plus(width, L(1))
    return Vec(unique_group(groups, L(0), Minus(width, L(1))),
               unique_group(groups, L(0), stop), at(at(fields, width), 0),
               unique_group(groups, stop, Count(fields)))


def group_extension():
    old, new = A("ex", "before"), A("ex", "after")
    before, after = A("ex", "groups"), A("ex", "result_groups")
    end, extended = V("end"), V("extended")
    roles = extension_role(old, before, end)
    connector = at(V("left"), Minus(end, L(1)))
    retained = Eq(unique_group(after, L(0), Minus(end, L(1))), at(V("role"), 0))
    # The extension forms a new group. The original group stays inside
    # it and the variable field keeps its role immediately afterwards.
    witness = bind(
        ("role", roles), ("result", extension_role(new, after, extended)),
        IfThenElse(And(Not(In(L(None), V("role"))), Not(In(L(None), V("result"))),
                       retained, Eq(Slice(V("role"), L(1), L(None)), Slice(V("result"), L(1), L(None))),
                       Eq(at(old, end), at(new, extended)), Not(In(at(old, end), V("added")))),
                   Vec(V("role"), at(V("result"), 0)), L(None)))
    return bind(
        ("end", Count(V("left"))), ("added", at(V("change"), 1)),
        ("extended", Plus(end, Count(V("added")))),
        IfThenElse(And(Gt(end, L(1)), Gt(Count(V("added")), L(1)),
                       Not(Eq(at(connector, 1), L(""))),
                       Eq(connector, at(V("added"), Minus(Count(V("added")), L(1)))),
                       Gt(Count(MapSet(EXAMPLES, "ex", at(old, end))), L(1))),
                   Let("roles", MapSet(EXAMPLES, "ex", witness),
                       IfThenElse(Eq(Count(V("roles")), L(1)), Pick(V("roles")), L(None))),
                   L(None)))


def local_relation():
    changes = MapSet(V("deltas"), "d", Vec(get(V("d"), "old"), get(V("d"), "new")))
    same_left = Eq(Count(MapSet(V("deltas"), "d", get(V("d"), "left"))), L(1))
    same_right = Eq(Count(MapSet(V("deltas"), "d", get(V("d"), "right"))), L(1))
    # A pure insertion into unlike records needs observed neighbours
    # on both sides. An open end alone gives no evidence of which
    # unmatched material should receive the addition.
    open_end = And(Eq(Count(at(V("change"), 0)), L(0)),
                   Not(And(Gt(Count(V("left")), L(0)), Gt(Count(V("right")), L(0)))))
    extension = IfThenElse(And(open_end, same_left, Not(Eq(A("practice", "unit"), L(None)))),
                           group_extension(), L(None))
    insertion = And(Not(open_end),
                    Eq(Count(at(V("change"), 0)), L(0)), Gt(Count(at(V("change"), 1)), L(0)),
                    Not(Exists(EXAMPLES, "ex", Eq(Count(A("ex", "groups")), L(0)))))
    sides = practice_neighbours.across_rows(EXAMPLES, V("deltas"), V("left"), V("right"))
    head = practice_neighbours.introduced(EXAMPLES, at(V("change"), 1))
    return bind(
        ("deltas", MapList(EXAMPLES, "ex", residual())),
        ("changes", changes),
        ("left", reverse(shared_boundary("left"))),
        ("right", shared_boundary("right")),
        IfThenElse(Eq(Count(V("changes")), L(1)),
            Let("change", Pick(V("changes")),
                record(at_start=same_left, at_end=same_right, open_end=open_end, extension=extension,
                       scope=shared_containers(),
                       neighbours=IfThenElse(insertion, sides, L(None)), introduced=IfThenElse(insertion, head, L(None)),
                       before=concat(concat(V("left"), at(V("change"), 0)), V("right")),
                       after=concat(concat(V("left"), at(V("change"), 1)), V("right")))),
            repeat_relation()))


def located(fields, needle, *, decode=False, free=False):
    # Compare every possible start, including overlapping occurrences.
    stop = Plus(V("i"), Count(V("term")))
    part = Slice(fields, V("i"), stop)
    if decode:
        match = And(Eq(at(V("cell"), 1), at(at(V("term"), 0), 1)),
                    Eq(values(part), values(V("term"))), recognized(part))
    else:
        match = And(Eq(V("cell"), at(V("term"), 0)), Eq(part, V("term")))
    anchored = And(IfThenElse(learned("at_start"), Eq(V("i"), L(0)), L(True)),
                   IfThenElse(learned("at_end"), Eq(stop, Count(fields)), L(True)), match)
    return Let("term", needle, FilterList(
        IndexedMap(fields, "cell", "i", IfThenElse(match if free else anchored, V("i"), L(None))),
        "pos", Not(Eq(V("pos"), L(None)))))


def group_starts(groups, pos):
    return FilterList(groups, "g", Eq(at(V("g"), 0), pos))


def additions():
    # A new complete group and its separator before an unchanged one.
    # Keep the prefix through the old group fixed. Require its position,
    # kind, contents and separator to be exactly the same in every pair.
    before = A("ex", "before")
    start, change = V("start"), V("insert")
    label, end = at(V("anchor"), 2), at(V("anchor"), 1)
    width = Minus(at(V("added"), 1), start)
    shifted = Vec(Plus(start, Count(change)), Plus(end, Count(change)), label)
    separator = Slice(change, width, L(None))
    tail = Plus(end, Count(separator))
    siblings = And(Eq(label, at(V("added"), 2)), Gt(Count(separator), L(0)),
                   In(shifted, A("ex", "result_groups")),
                   Eq(separator, Slice(before, end, tail)))
    matches = FilterList(V("new_groups"), "added", siblings)
    entries = MapList(matches, "added", Vec(Slice(before, L(0), tail), V("anchor"), change, width))
    # Shared opening fields may be part of the inserted group. Every
    # offset between the independent suffix and prefix fits the bytes.
    # Let the observed group boundaries disambiguate those offsets.
    after = A("ex", "after")
    offset = at(V("anchor"), 0)
    candidates = FilterList(A("ex", "groups"), "anchor", And(
        Gt(offset, L(0)), Lte(V("first"), offset), Lte(offset, V("last"))))
    options = bind(
        ("start", offset),
        ("insert", Slice(after, start, Plus(start, V("growth")))),
        ("new_groups", group_starts(A("ex", "result_groups"), start)),
        Union(V("collected"), MapSet(entries, "option", V("option"))))
    spans = {"type": "Fold", "source": V("anchors"),
             "acc_name": "collected", "var_name": "anchor", "init": SetT(),
             "body": options}
    possible = bind(
        ("first", Minus(Count(before), prefix_size(reverse(before), reverse(after)))),
        ("last", prefix_size(before, after)), ("anchors", candidates),
        IfThenElse(Lte(Count(V("anchors")), L(64)), spans, SetT()))
    return Let("growth", Minus(Count(after), Count(before)),
               IfThenElse(Gt(V("growth"), L(1)), possible, SetT()))


def peer_groups(fields, groups, anchor):
    same = FilterList(groups, "part", Eq(at(V("part"), 2), at(anchor, 2)))
    return MapList(same, "part", Slice(fields, at(V("part"), 0), at(V("part"), 1)))


def insertion_relation():
    # The first difference from every existing peer gives the shortest
    # observed distinguishing prefix. Withhold if even the full group
    # is already present.
    anchor, change = at(V("one"), 1), at(V("one"), 2)
    peers = peer_groups(A("ex", "before"), A("ex", "groups"), anchor)
    nearest = MinOver(peers, "peer", Minus(L(0), prefix_size(V("added"), V("peer"))), L(0))
    size = Minus(L(1), MinOver(EXAMPLES, "ex", nearest, L(0)))
    model = bind(
        ("one", at(V("options"), 0)),
        ("added", Slice(change, L(0), at(V("one"), 3))),
        record(method=L("insert"), before=at(V("one"), 0), anchor=anchor,
               change=change, key=Slice(V("added"), L(0), size), scope=shared_containers()))
    common = AntiUnify(MapList(EXAMPLES, "ex", additions()))
    # Prefer the whole item to a nested part which would count part of
    # the item itself as the separator. Different positions still tie.
    one, other = at(V("option"), 1), at(V("other"), 1)
    nested = Exists(V("common"), "other",
                    And(Eq(at(one, 0), at(other, 0)), Gt(at(other, 1), at(one, 1)),
                        Gt(at(V("other"), 3), at(V("option"), 3))))
    return bind(
        ("common", common), ("options", FilterList(V("common"), "option", Not(nested))),
        IfThenElse(Eq(Count(V("options")), L(1)), model, L(None)))


def insert_before(fields):
    position = at(learned("anchor"), 0)
    return concat(concat(Slice(fields, L(0), position), learned("change")), Slice(fields, position, L(None)))


def present_key(fields, groups):
    peers = peer_groups(fields, groups, learned("anchor"))
    return Exists(peers, "peer", Eq(Slice(V("peer"), L(0), Count(learned("key"))), learned("key")))


def insertion_replay():
    fields = A("ex", "before")
    exact = And(Not(present_key(fields, A("ex", "groups"))), Eq(insert_before(fields), A("ex", "after")))
    return IfThenElse(Exists(EXAMPLES, "ex", Not(exact)), L("replay_failed"), L("supported"))


def insertion_prediction():
    groups = at(A("request", "groups"), V("case_index"))
    fields = V("case")
    prefix = Slice(fields, L(0), Count(learned("before")))
    match = And(In(learned("anchor"), groups), Eq(prefix, learned("before")), recognized(prefix))
    return choose(
        (Not(match), record(status=L("outside_pattern"))),
        (present_key(fields, groups), record(status=L("target_present"))),
        default=within_scope(insert_before(fields)))


def repeat_relation():
    # One example must isolate a single replacement. A second must
    # demonstrate that it applies throughout one observation. Equal
    # minimum lengths with different replacements leave no such cue.
    size = Count(at(V("delta"), 0))
    shortest = FilterList(V("changes"), "delta", Eq(size, V("minimum")))
    candidate = bind(
        ("minimum", MinOver(V("changes"), "delta", size, L(0))),
        ("singles", shortest),
        ("old", at(at(V("singles"), 0), 0)),
        ("new", at(at(V("singles"), 0), 1)),
        IfThenElse(And(Eq(Count(V("singles")), L(1)), Gt(V("minimum"), L(0)),
                       Gt(Count(V("new")), L(0)), repeat_fits(V("old"), V("new"))),
                   repeat_context(), L(None)))
    return IfThenElse(And(Not(Eq(A("practice", "unit"), L(None))), Gt(Count(V("changes")), L(1))),
                      candidate, L(None))


def enclosures(groups, offset, width):
    # Express a boundary relative to this occurrence so it survives
    # earlier insertions or deletions in the same observation.
    left, right = at(V("g"), 0), at(V("g"), 1)
    stop = Plus(offset, width)
    enclosing = FilterList(groups, "g", And(Lte(left, offset), Lte(stop, right)))
    return MapSet(enclosing, "g", Vec(Minus(offset, left), Minus(right, stop), at(V("g"), 2)))


def common_enclosure():
    # A boundary is evidence only if every input AND output has that
    # whole group inside the neighbours which always accompany the edit.
    common = AntiUnify(MapList(V("pairs"), "pair", at(V("pair"), 2)))
    fits = And(Lte(at(V("g"), 0), Count(V("front"))), Lte(at(V("g"), 1), Count(V("back"))))
    size = Plus(at(V("g"), 0), at(V("g"), 1))
    return bind(
        ("valid", FilterList(common, "g", fits)),
        ("width", MinOver(V("valid"), "g", size, L(-1))),
        ("best", FilterList(V("valid"), "g", Eq(size, V("width")))),
        IfThenElse(Eq(Count(V("best")), L(1)), at(V("best"), 0), L(None)))


def repeat_context():
    # Look only as far as the next replacement in either direction.
    # Constant neighbours can be part of the signal even if they
    # survive the rewrite unchanged. Replay checks the expanded cue.
    fields = A("ex", "before")
    previous = at(V("hits"), Minus(V("i"), L(1)))
    start = IfThenElse(Eq(V("i"), L(0)), L(0), Plus(previous, Count(V("old"))))
    end = at(V("hits"), Plus(V("i"), L(1)))
    shifted = Plus(V("hit"), Times(V("i"), Minus(Count(V("new")), Count(V("old")))))
    groups = {"type": "Intersect", "a": enclosures(A("ex", "groups"), V("hit"), Count(V("old"))),
              "b": enclosures(A("ex", "result_groups"), shifted, Count(V("new")))}
    margins = Vec(reverse(Slice(fields, start, V("hit"))),
                  Slice(fields, Plus(V("hit"), Count(V("old"))), end), groups)
    each = Let("hits", located(fields, V("old"), free=True),
               IndexedMap(V("hits"), "hit", "i", margins))
    all_pairs = {"type": "Fold", "source": EXAMPLES, "init": Vec(),
                 "acc_name": "pairs", "var_name": "ex", "body": concat(V("pairs"), each)}
    return bind(
        ("pairs", all_pairs),
        ("front", common_prefix(MapList(V("pairs"), "pair", at(V("pair"), 0)))),
        ("back", common_prefix(MapList(V("pairs"), "pair", at(V("pair"), 1)))),
        ("boundary", common_enclosure()),
        ("prefix", reverse(Slice(V("front"), L(0), at(V("boundary"), 0)))),
        ("suffix", Slice(V("back"), L(0), at(V("boundary"), 1))),
        record(method=L("repeat"), scope=shared_containers(), group=at(V("boundary"), 2),
               before=concat(concat(V("prefix"), V("old")), V("suffix")),
               after=concat(concat(V("prefix"), V("new")), V("suffix"))))


def separated(width):
    ok = ZipWith(V("hits"), Slice(V("hits"), L(1), L(None)), "x", "y",
                 Lte(Plus(V("x"), width), V("y")))
    return Not(Exists(ok, "pair", Not(V("pair"))))


def replace_all(fields, old, new):
    # Copy the untouched pieces exactly once, then check boundaries
    # again. A replacement may create a new occurrence across a join.
    gap = Slice(fields, at(V("state"), 0), V("hit"))
    step = Vec(Plus(V("hit"), Count(old)), concat(concat(at(V("state"), 1), gap), new))
    fold = {"type": "Fold", "source": V("hits"), "init": Vec(L(0), Slice(fields, L(0), L(0))),
            "var_name": "hit", "acc_name": "state", "body": step}
    return bind(
        ("end", fold),
        ("written", concat(at(V("end"), 1), Slice(fields, at(V("end"), 0), L(None)))),
        IfThenElse(And(Eq(Count(located(V("written"), old, free=True)), L(0)),
                       Eq(Count(located(V("written"), new, free=True)), Count(V("hits")))),
                   V("written"), L(None)))


def repeat_budget(fields, old, new):
    increase = Times(Count(V("hits")), Minus(Count(new), Count(old)))
    return And(Lte(Count(V("hits")), L(64)), Lte(Plus(Count(fields), increase), L(4096)))


def repeat_fits(old, new):
    fields = A("ex", "before")
    exact = And(Gt(Count(V("hits")), L(0)), repeat_budget(fields, old, new),
                separated(Count(old)), Eq(Count(located(fields, new, free=True)), L(0)),
                Eq(replace_all(fields, old, new), A("ex", "after")))
    count = Let("hits", located(fields, old, free=True),
                IfThenElse(exact, Count(V("hits")), L(0)))
    return Let("counts", MapSet(EXAMPLES, "ex", IfThenElse(Lte(Count(fields), L(4096)), count, L(0))),
               And(In(L(1), V("counts")), Not(In(L(0), V("counts"))), Gt(Count(V("counts")), L(1))))


def repeat_prediction():
    fields, old, new = V("case"), learned("before"), learned("after")
    check = Let("output", replace_all(fields, old, new),
                IfThenElse(Eq(V("output"), L(None)), record(status=L("target_present")),
                           within_scope(V("output"))))
    outside = record(status=L("outside_pattern"))
    groups = at(A("request", "groups"), V("case_index"))
    group = Vec(V("hit"), Plus(V("hit"), Count(old)), learned("group"))
    ungrouped = And(Not(Eq(learned("group"), L(None))), Exists(V("hits"), "hit", Not(In(group, groups))))
    decide = choose(
        (Eq(Count(V("hits")), L(0)), outside),
        (Not(repeat_budget(fields, old, new)), record(status=L("over_budget"))),
        (Not(separated(Count(old))), record(status=L("multiple_sites"), positions=V("hits"))),
        (ungrouped, outside),
        (Gt(Count(located(fields, new, free=True)), L(0)), record(status=L("target_present"))),
        default=check)
    return IfThenElse(Lte(Count(fields), L(4096)),
                      Let("hits", located(fields, old, free=True, decode=True), decide),
                      record(status=L("over_budget")))


def substitute(fields, part=None):
    source = A("pattern", "relation") if part is None else part
    start = at(V("hits"), 0)
    stop = Plus(start, Count(get(source, "before")))
    return concat(concat(Slice(fields, L(0), start), get(source, "after")),
                  Slice(fields, stop, L(None)))


def part_replay():
    # A confirmation is evidence about the very demonstration it
    # answered. Another record with matching text cannot replace it.
    start = at(V("hits"), 0)
    required = Vec(start, Plus(start, Count(learned("after"))), learned("group"))
    expected = record(before=learned("before"), after=learned("after"), group=learned("group"))
    origin = A("ex", "alongside")
    linked = And(Eq(A("ex", "part"), expected), Eq(Count(origin), L(1)),
                 In(Pick(origin), OBSERVED), Not(In(V("ex"), origin)))
    return Or(Eq(learned("group"), L(None)),
              IfThenElse(Eq(A("ex", "part"), L(None)), In(required, A("ex", "result_groups")), linked))


def local_replay():
    fields = A("ex", "before")
    fits = Let("hits", located(fields, learned("before")),
               And(Eq(Count(V("hits")), L(1)),
                   Eq(Count(located(fields, learned("after"))), L(0)),
                   part_boundary(A("ex", "groups")),
                   part_replay(),
                   Eq(substitute(fields), A("ex", "after"))))
    return IfThenElse(
        And(Gt(Count(learned("before")), L(0)),
            Not(Eq(learned("before"), learned("after"))),
            Not(Exists(EXAMPLES, "ex", Not(fits)))),
        IfThenElse(And(learned("open_end"), Eq(learned("extension"), L(None))),
                   L("need_insertion_context"), L("supported")),
        L("inconsistent_layout"))


def missing_roles(context):
    return {"type": "Difference", "a": learned("scope"), "b": containers(context)}


def within_scope(output, *, grouped=False, review=False, **details):
    missing = missing_roles(at(A("request", "contexts"), V("case_index")))
    suggestion = record(status=L("prediction"), output=output, **details)
    if grouped:
        plain = record(status=L("prediction"), output=V("replacement"))
        checked = record(status=L("prediction"), output=V("replacement"),
                         boundary=expected_group(A("pattern", "relation")))
        suggestion = Let("replacement", output, IfThenElse(Eq(learned("group"), L(None)), plain, checked))
    question = record(status=L("uncertain_scope"), missing=Vec(V("lost")))
    if review:
        named = Eq(get(learned("enclosing"), "declaration"), L(True))
        pending = record(status=L("prediction"), output=output, pending_context=Vec(V("lost")), **details)
        question = IfThenElse(named, pending, question)
    return Let("lost", missing, IfThenElse(Gt(Count(V("lost")), L(0)), question, suggestion))


def expected_group(part):
    start = at(V("hits"), 0)
    return Vec(start, Plus(start, Count(get(part, "after"))), get(part, "group"))


def local_prediction():
    fields = V("case")
    boundary = Count(learned("before"))
    groups = at(A("request", "groups"), V("case_index"))
    role = extension_role(fields, groups, boundary)
    overlaps = In(at(fields, boundary), Slice(learned("after"), boundary, L(None)))
    blocked = IfThenElse(Eq(learned("extension"), L(None)), L(False),
                         Or(Not(Eq(role, at(learned("extension"), 0))), overlaps))
    start = at(V("hits"), 0)
    guarded = functions.present(learned("neighbours"))
    matches = practice_neighbours.matches(fields, groups, start, Plus(start, boundary), learned("neighbours"))
    review = record(status=L("select_site"), proposal=record(
        status=L("prediction"), output=substitute(fields), result_groups=Vec()))
    return Let("hits", located(fields, learned("before"), decode=True),
               choose((Eq(Count(V("hits")), L(0)), record(status=L("outside_pattern"))),
                      (Gt(Count(V("hits")), L(1)),
                       record(status=L("multiple_sites"), positions=V("hits"))),
                      (Gt(Count(located(fields, learned("after"))), L(0)),
                       record(status=L("target_present"))),
                      (Or(blocked, Not(part_boundary(groups)), And(guarded, Not(matches))),
                       record(status=L("outside_pattern"))),
                      (And(guarded, In(learned("introduced"), fields)), record(status=L("target_present"))),
                      (local_review(), review),
                      default=within_scope(substitute(fields), grouped=True)))


def payload(fields, position):
    return at(at(fields, position), 1)


def shape(text):
    # Words, casing and lengths can vary inside the capture.
    return Let("shape", {"type": "TextShape", "text": text},
               Vec(*(get(V("shape"), k) for k in (
                   "kind", "delimiters", "balanced", "nesting_depth",
                   "has_quotes", "seq_item_count", "kv_pair_count", "whitespace_kind"))))


def text_candidate(text):
    # No sentinel collisions or unbounded character expansion.
    return And(Lte(Count(text), L(4096)),
               Eq({"type": "StrCount", "text": text, "sub": L("\0")}, L(0)))


def envelope(side, *, reading=False):
    value = payload(training_fields(side, reading), V("column"))
    tails = MapList(V("texts"), "t", reverse(Slice(V("t"), Count(V("start")), L(None))))
    return bind(
        ("texts", MapList(EXAMPLES, "ex", characters(value))),
        ("start", common_prefix(V("texts"))),
        record(start=V("start"), end=reverse(common_prefix(tails)),
               shape=AntiUnify(MapList(EXAMPLES, "ex", shape(value)))))


def bracketed(pattern):
    # A stable value on each side of a field supplies outer boundaries
    # even if the field itself has only a prefix or only a suffix.
    def anchor(values):
        return Exists(values, "item", And(constant(V("item")), Not(Eq(at(V("item"), 1), L("")))))

    return And(anchor(Slice(pattern, L(0), V("column"))),
               anchor(Slice(pattern, Plus(V("column"), L(1)), L(None))))


def integer_field(value, text):
    # ParseInt also accepts padded and signed text. Only take a spelling
    # we can reconstruct exactly. Never turn a number into text or back.
    number = {"type": "ParseInt", "text": IfThenElse(text, value, ToJsonString(value))}
    original = IfThenElse(text, ToJsonString(V("number")), V("number"))
    return Let("number", number, IfThenElse(And(functions.valid_integer(V("number")),
                                               Eq(value, original)), V("number"), L(None)))


def numeric_slot():
    def value(side):
        return payload(A("ex", side), V("column"))

    both = And(*(functions.present(integer_field(value(side), V("text"))) for side in ("before", "after")))
    spelling = functions.present({"type": "ParseInt", "text": value("before")})
    return bind(("ex", Pick(EXAMPLES)), ("text", spelling),
                IfThenElse(Exists(EXAMPLES, "ex", Not(both)), L(None),
                           record(column=V("column"), text=V("text"), scope=shared_containers())))


def independent_marker(pattern):
    # A matching boundary on both sides of a capture may be a
    # delimiter. Look for a stable named value on just one side.
    slot = V("slot")
    field = at(pattern, slot)
    value = at(field, 1)
    valid = And(Lte(L(0), slot), Gt(Count(pattern), slot), constant(field), Not(Eq(value, L(""))))
    fixed = FilterList(get(at(EXAMPLES, 0), "named"), "slot", valid)
    left = FilterList(V("fixed"), "slot", Gt(V("column"), slot))
    right = FilterList(V("fixed"), "slot", Gt(slot, V("column")))
    return Let("fixed", fixed, Not(Eq(MapSet(left, "slot", value), MapSet(right, "slot", value))))


def frame_relation(*, reading=False):
    # Learn one opening, an intact variable part and a closing. Anchor
    # the entire opening. Copy the closing up to the first difference.
    # With no outer anchors keep an unchanged closing as a constraint.
    old, new = get(V("old"), "end"), get(V("new"), "end")
    frame = bind(
        ("old", envelope("before", reading=reading)),
        ("new", envelope("after", reading=reading)),
        ("shared", IfThenElse(And(Eq(old, new), Not(V("bracketed"))), L(0), prefix_size(old, new))),
        record(method=L("frame"), before=get(V("positional"), "before"), column=V("column"),
               aliases=get(V("positional"), "aliases"), bracketed=V("bracketed"),
               opening=get(V("old"), "start"), closing=Slice(old, V("shared"), L(None)),
               write_open=get(V("new"), "start"), write_close=Slice(new, V("shared"), L(None)),
               input_shape=get(V("old"), "shape"), output_shape=get(V("new"), "shape")))
    before, after = (training_fields(side, reading) for side in ("before", "after"))
    diff = FilterList(IndexedMap(before, "field", "index",
                                 IfThenElse(Eq(V("field"), at(after, V("index"))),
                                            L(None), V("index"))),
                      "pos", Not(Eq(V("pos"), L(None))))
    old_value, new_value = payload(before, V("column")), payload(after, V("column"))
    eligible = And(Eq(Count(V("edits")), L(1)), Eq(Count(V("changed")), L(1)),
                   Not(Exists(EXAMPLES, "ex", Not(Eq(layout(before), layout(after))))),
                   Gt(Count(MapSet(EXAMPLES, "ex", old_value)), L(1)),
                   Gt(Count(MapSet(EXAMPLES, "ex", new_value)), L(1)))
    if reading:
        # A proposed view has no practice yet. It must identify the
        # changed field as a named part in every observation.
        allowed = And(In(V("column"), get(V("ex"), "named")), text_part(old_value), text_part(new_value))
        supported = And(eligible, Not(Exists(EXAMPLES, "ex", Not(allowed))),
                        independent_marker(get(V("positional"), "before")))
        accept = IfThenElse(supported, frame, L(None))
    else:
        textual = And(Or(V("bracketed"), Not(Eq(A("practice", "unit"), L(None)))),
                      Not(Exists(EXAMPLES, "ex", Not(And(text_candidate(old_value), text_candidate(new_value))))))
        annotated = {"type": "DictMerge", "a": IfThenElse(textual, frame, V("positional")),
                     "b": record(numeric=numeric_slot())}
        accept = IfThenElse(eligible, annotated, V("positional"))
    return bind(
        ("edits", MapSet(EXAMPLES, "ex", diff)),
        ("changed", Pick(V("edits"))),
        ("column", at(V("changed"), 0)),
        ("bracketed", bracketed(get(V("positional"), "before"))),
        accept)


def evaluated_input(value, text):
    # Only graph terms from the checked function library can be applied.
    # Bind the positional input used in the read-back. As in function
    # practice, bound all intermediate values before trusting the root.
    invalid = Exists(functions.descendants(V("body")), "step", Not(functions.valid_operand(V("step"))))
    output = IfThenElse(text, ToJsonString(V("result")), V("result"))
    return bind(("__arg0", integer_field(value, text)), ("body", A("op", "read_root")),
                IfThenElse(And(functions.present(V("__arg0")), Not(invalid)),
                           Let("result", {"type": "EvalSubgraph", "node": V("body")},
                               IfThenElse(functions.valid_integer(V("result")), output, L(None))), L(None)))


def calculated_relation():
    # All fields except this position were proved identical in each
    # example by frame_relation. The operation must explain every pair.
    slot = learned("numeric")
    old = payload(A("ex", "before"), get(slot, "column"))
    new = payload(A("ex", "after"), get(slot, "column"))
    fits = Eq(evaluated_input(old, get(slot, "text")), new)
    matches = FilterList(A("pattern", "library"), "op", Not(Exists(EXAMPLES, "ex", Not(fits))))
    answer = record(method=L("computed"), before=learned("before"), aliases=learned("aliases"),
                    scope=get(slot, "scope"), column=get(slot, "column"), text=get(slot, "text"),
                    operators=V("matches"))
    return Let("matches", matches, IfThenElse(Gt(Count(V("matches")), L(0)), answer, A("pattern", "relation")))


def prior_results():
    # Many functions can be applied twice. A row in the same file
    # that looks like a demonstrated or proposed result may be done.
    # Match by content even if lines moved. The teacher can still
    # identify an intended repeat explicitly.
    shown = MapSet(OBSERVED, "ex", Vec(A("ex", "source"), ToJsonString(A("ex", "after"))))
    prior = FilterList(N("practice", "binding_request"), "past",
                       And(functions.present(A("past", "document")), Eq(A("past", "outcome"), L("preview"))))
    index = get(V("item"), "index")
    outputs = MapSet(A("past", "predictions"), "item",
                     Vec(request_path(index, "past"), ToJsonString(get(V("item"), "output"))))
    known = {"type": "Fold", "source": prior, "init": shown, "var_name": "past",
             "acc_name": "seen", "body": Union(V("seen"), outputs)}
    doc = A("request", "document")
    needed = And(Eq(A("pattern", "method"), L("computed")), functions.present(doc),
                 Eq(get(doc, "targets"), L(None)))
    return IfThenElse(needed, known, SetT())


def calculated_prediction():
    column = learned("column")
    case = V("case")
    values = MapList(learned("operators"), "op",
                     record(function=A("op", "name"),
                            value=evaluated_input(payload(case, column), learned("text"))))
    agree = MapSet(V("answers"), "answer", get(V("answer"), "value"))
    updated = IndexedMap(case, "field", "i", IfThenElse(Eq(V("i"), column),
                         Vec(at(V("field"), 0), Pick(V("results"))), V("field")))
    outside = record(status=L("outside_pattern"))
    application = bind(
        ("divergent", disagreements(case)), ("answers", values), ("results", agree),
        choose((Gt(Count(V("divergent")), L(0)), record(status=L("need_contrast"), positions=V("divergent"))),
               (In(L(None), V("results")), outside),
               (Not(Eq(Count(V("results")), L(1))), record(status=L("operator_conflict"), choices=V("answers"))),
               (Eq(Pick(V("results")), payload(case, column)), record(status=L("unchanged"))),
               (In(Vec(request_path(V("case_index")), ToJsonString(case)), V("completed")),
                record(status=L("select_site"))),
               default=within_scope(updated)))
    return IfThenElse(And(recognized(case), Covers(learned("before"), case)), application, outside)


def calculation_sites():
    # Agreement on an operator is independent of where to use it.
    # A number alone cannot identify a site. Neither can a context
    # shared by several live predictions. Keep typed batch queries
    # separate from proposals to change a document.
    doc = A("request", "document")
    eligible = And(Eq(A("pattern", "method"), L("computed")), functions.present(doc),
                   Eq(get(doc, "targets"), L(None)))
    answers = V("candidates")
    proposal = Eq(get(V("a"), "status"), L("prediction"))
    repeated = Gt(Count(FilterList(answers, "a", proposal)), L(1))
    narrow = Or(Eq(Count(learned("before")), L(1)), repeated)
    ask = MapList(answers, "a", IfThenElse(proposal, record(status=L("select_site")), V("a")))
    return IfThenElse(And(eligible, Not(effects.TESTING)), IfThenElse(narrow, ask, answers), answers)


def fits(opening, closing):
    size = Count(V("chars"))
    return And(Gt(size, Plus(Count(opening), Count(closing))),
               Eq(Slice(V("chars"), L(0), Count(opening)), opening),
               Eq(Slice(V("chars"), Minus(size, Count(closing)), L(None)), closing))


def join(seq):
    return {"type": "Join", "separator": L(""), "items": seq}


def framed_text(text, relation=learned):
    old, tail = relation("opening"), relation("closing")
    new, end = relation("write_open"), relation("write_close")
    capture = Slice(text, Count(old), Minus(Count(V("chars")), Count(tail)))
    written = StringConcat(join(new), capture, join(end))
    valid = And(fits(old, tail), Not(fits(new, end)), Covers(relation("input_shape"), shape(text)))
    return IfThenElse(text_candidate(text),
        Let("chars", characters(text), IfThenElse(valid,
            Let("written", written, IfThenElse(Covers(relation("output_shape"), shape(V("written"))),
                                               V("written"), L(None))), L(None))), L(None))


def exact_frame(relation=learned, *, reading=False):
    # The capture must be anchored and the transformation must account
    # for every labelled text, including all punctuation.
    field = relation("column")
    old, new = (payload(training_fields(side, reading), field) for side in ("before", "after"))
    check = Eq(framed_text(old, relation), new)
    left = Gt(Count(relation("opening")), L(0))
    right = Gt(Count(relation("closing")), L(0))
    return And(Or(And(left, right), And(relation("bracketed"), Or(left, right))),
               Not(Exists(EXAMPLES, "ex", Not(check))))


def frame_replay():
    return IfThenElse(exact_frame(), L("supported"), L("unbound_output"))


def frame_explains(pattern):
    return bind(("positional", record(before=pattern, aliases=Vec())),
                ("trial_frame", frame_relation(reading=True)),
                And(functions.present(V("trial_frame")), exact_frame(lambda k: get(V("trial_frame"), k), reading=True)))


def frame_prediction():
    column = learned("column")
    output = IndexedMap(V("case"), "field", "i",
                        IfThenElse(Eq(V("i"), column), Vec(at(V("field"), 0), V("replacement")),
                                   V("field")))
    decline = record(status=L("outside_pattern"))
    return Let("replacement", framed_text(payload(V("case"), column)),
               IfThenElse(Eq(V("replacement"), L(None)), decline,
                          record(status=L("prediction"), output=output)))


def alternatives():
    # A changing field that survives exactly once in every pair can
    # move with the observation. A single other changing field may
    # select between demonstrated responses, including different layouts.
    before, after = A("ex", "before"), A("ex", "after")

    def field(name):
        return at(A(name, "before"), V("pos"))

    ids = IndexedMap(A("sample", "before"), "cell", "i", V("i"))
    varies = Exists(EXAMPLES, "ex", Not(Eq(field("ex"), field("sample"))))
    fixed = Exists(V("ids"), "pos", And(Not(varies), Not(Eq(at(field("sample"), 1), L("")))))

    def occurrences(fields):
        return Count(FilterList(fields, "cell", Eq(V("cell"), field("ex"))))

    unique = Eq(occurrences(before), L(1))
    same_kind = Eq(at(field("ex"), 0), at(field("sample"), 0))
    carried = Not(Exists(EXAMPLES, "ex",
                  Not(And(same_kind, unique, Eq(occurrences(after), L(1))))))
    removed = Not(Exists(EXAMPLES, "ex", Not(And(unique, Eq(occurrences(after), L(0))))))
    mask = IndexedMap(A("sample", "before"), "cell", "i", choose(
        (Eq(V("i"), V("selector")), Vec(WILD, WILD)),
        (In(V("i"), V("slots")), Vec(at(V("cell"), 0), WILD)), default=V("cell")))
    # Tags distinguish references from literal output fields. Neither
    # input nor output text needs any reserved characters or names.
    positions = FilterList(V("slots"), "pos", Eq(field("ex"), V("out")))
    recipe = MapList(after, "out", Let("source", positions,
        IfThenElse(Eq(Count(V("source")), L(1)), Vec(L(True), at(V("source"), 0)),
                   Vec(L(False), V("out")))))
    cases = MapSet(EXAMPLES, "ex", Vec(at(before, V("selector")), recipe))
    single = Eq(Count(V("cases")), Count(MapSet(V("cases"), "choice", at(V("choice"), 0))))
    # A value that changes along with another value may just be data.
    # Require distinct structural kinds, or independently varying inputs
    # for every branch sharing a kind. Duplicate examples add no support.
    key = at(V("choice"), 0)
    siblings = FilterList(V("cases"), "other", Eq(at(at(V("other"), 0), 0), at(key, 0)))
    supporting = FilterList(EXAMPLES, "ex", Eq(at(before, V("selector")), key))
    evidence = Or(Eq(Count(siblings), L(1)), Gt(Count(MapSet(supporting, "ex", before)), L(1)))
    supported = And(single, Not(Exists(V("cases"), "choice", Not(evidence))))
    decision = Let("cases", cases, IfThenElse(supported,
        record(method=L("choice"), before=mask, selector=V("selector"),
               cases=Sort(MapList(V("cases"), "pair", V("pair")))), L(None)))
    model = bind(
        ("sample", Pick(EXAMPLES)), ("ids", ids),
        ("different", FilterList(V("ids"), "pos", varies)),
        ("slots", FilterList(V("different"), "pos", carried)),
        ("rest", FilterList(V("different"), "pos", Not(In(V("pos"), V("slots"))))),
        ("selector", at(V("rest"), 0)),
        IfThenElse(And(Gt(Count(V("slots")), L(0)), Eq(Count(V("rest")), L(1)), fixed,
                       Let("pos", V("selector"), removed)), decision, L(None)))
    same_width = Eq(Count(MapSet(EXAMPLES, "ex", Count(before))), L(1))
    bounded = Not(Exists(EXAMPLES, "ex", Or(Gt(Count(before), L(128)), Gt(Count(after), L(128)))))
    return IfThenElse(And(same_width, bounded), model, L(None))


def select_output(fields):
    selector = at(fields, learned("selector"))
    matches = FilterList(learned("cases"), "choice", Eq(at(V("choice"), 0), selector))
    output = MapList(at(at(V("matches"), 0), 1), "step",
                     IfThenElse(at(V("step"), 0), at(fields, at(V("step"), 1)), at(V("step"), 1)))
    return Let("matches", matches,
               IfThenElse(And(Eq(Count(V("matches")), L(1)), Covers(learned("before"), fields)),
                          output, L(None)))


def choice_prediction():
    output = IfThenElse(recognized(V("case")), select_output(V("case")), L(None))
    return Let("output", output, choose(
        (Eq(V("output"), L(None)), record(status=L("outside_pattern"))),
        (Eq(V("output"), V("case")), record(status=L("unchanged"))),
        default=record(status=L("prediction"), output=V("output"))))


def word_name(fields, offset):
    # Only a single, unambiguous word may flow into a piece of text.
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_0123456789"
    alphabetic = {"type": "StrCount", "text": L(alphabet), "sub": V("char")}
    name = V("word")
    ok = And(text_part(name), Lte(Count(name), L(128)),
             Not(Exists(characters(name), "char", Eq(alphabetic, L(0)))),
             Eq(Count(FilterList(fields, "field", Eq(at(V("field"), 1), name))), L(1)))
    return Let("word", payload(fields, offset), IfThenElse(ok, name, L(None)))


def word_pattern(fields, delta, position):
    # Look for exactly one space-delimited occurrence inside the new
    # fields. Keep the surrounding words, including empty separators.
    added, field = get(delta, "new"), at(V("piece"), 1)
    words = {"type": "Split", "text": field, "sep": L(" ")}
    found = Exists(V("words"), "w", Eq(V("w"), V("word")))
    occurrence = IfThenElse(text_part(field), Let("words", words, IfThenElse(
        found, record(offset=V("i"), words=V("words")), L(None))), L(None))
    hits = FilterList(IndexedMap(added, "piece", "i", occurrence), "hit", Not(Eq(V("hit"), L(None))))
    selected = Pick(V("hits"))
    once = Eq(Count(FilterList(get(selected, "words"), "piece", Eq(V("piece"), V("word")))), L(1))
    label = record(position=position, start=Count(get(delta, "left")), extra=added, origin=V("word"),
                   offset=get(selected, "offset"), words=get(selected, "words"))
    eligible = And(Not(Eq(V("word"), L(None))), Eq(Count(get(delta, "old")), L(0)),
                   Gt(Count(added), L(0)), Lte(Count(added), L(128)))
    unique = And(Eq(Count(V("hits")), L(1)), Gt(Count(get(selected, "words")), L(1)), once)
    candidate = Let("hits", hits, IfThenElse(unique, label, L(None)))
    return Let("word", word_name(fields, position), IfThenElse(eligible, candidate, L(None)))


def word_insert(fields, *, fixed=False):
    label = V("label")
    start, extra = get(label, "start"), get(label, "extra")
    if not fixed:
        name = word_name(fields, get(label, "position"))
        source = get(label, "origin")
        words = MapList(get(label, "words"), "w", IfThenElse(Eq(V("w"), source), V("replacement"), V("w")))
        text = {"type": "Join", "separator": L(" "), "items": words}
        marked = Vec(at(V("pair"), 0), V("text"))
        extra = IndexedMap(extra, "pair", "i", IfThenElse(Eq(V("i"), get(label, "offset")), marked, V("pair")))
    output = concat(concat(Slice(fields, L(0), start), extra), Slice(fields, start, L(None)))
    if fixed:
        return output
    # A fresh name that already occurs elsewhere in the addition
    # would leave two plausible sources on the next observation.
    field = at(V("piece"), 1)
    parts = {"type": "Split", "text": field, "sep": L(" ")}
    collision = And(text_part(field), Exists(parts, "w", Eq(V("w"), V("replacement"))))
    safe = And(Not(Eq(V("replacement"), L(None))),
               Or(Eq(source, V("replacement")), Not(Exists(get(label, "extra"), "piece", collision))))
    return Let("replacement", name, IfThenElse(safe, Let("text", text, output), L(None)))


def word_relation():
    # Try only after direct column correspondence has failed. One
    # varying input must explain an insertion in every demonstration.
    before = get(V("positional"), "before")
    indices = FilterList(IndexedMap(before, "f", "i", IfThenElse(constant(V("f")), L(None), V("i"))),
                         "index", Not(Eq(V("index"), L(None))))
    same = same_fields(word_insert(A("ex", "before")), A("ex", "after"))
    valid = And(Not(Eq(V("label"), L(None))), Not(Exists(EXAMPLES, "ex", Not(same))))
    relation = record(method=L("word"), before=before, label=V("label"), scope=shared_containers())
    test = bind(("ex", Pick(EXAMPLES)), ("delta", residual()),
                ("label", word_pattern(A("ex", "before"), V("delta"), Pick(V("origins")))),
                IfThenElse(valid, relation, L(None)))
    allowed = And(Not(Eq(A("practice", "unit"), L(None))), Eq(Count(V("origins")), L(1)),
                  Lte(Count(before), L(128)), Lte(Count(EXAMPLES), L(64)))
    return Let("origins", indices, IfThenElse(allowed, test, L(None)))


def word_prediction():
    fields = V("case")
    outside = record(status=L("outside_pattern"))
    eligible = And(Covers(learned("before"), fields), recognized(fields))
    result = bind(
        ("label", learned("label")), ("proposed", word_insert(fields)),
        choose((Eq(V("proposed"), L(None)), outside),
               (captures_added(fields, V("proposed")), record(status=L("uncertain_exception"), reasons=L("reserved"))),
               default=within_scope(V("proposed"))))
    return IfThenElse(eligible, result, outside)


def captures_added(fields, proposed):
    conflicts = conflicting_bindings(fields, proposed, contained=False)
    return bind(("start", L(0)), ("end", Count(fields)), Gt(Count(conflicts), L(0)))


def unbound(relation):
    return Exists(IndexedMap(get(relation, "after"), "cell", "pos",
                         And(Not(constant(V("cell"))),
                             Eq(Count(at(get(relation, "routes"), V("pos"))), L(0)))),
                     "absent", V("absent"))


def group_for_change():
    # Require evidence at two different inputs, separated from ALL
    # other demonstrations by a shared, typed input prefix. The full
    # practice, including the other sites, remains part of the proof.
    peers = MapSet(FilterList(V("edits"), "pair", Eq(at(V("pair"), 0), V("action"))),
                   "pair", at(V("pair"), 1))
    # The result of a question can have a different literal change
    # from the examples that prompted it. Require the whole set. An
    # answer itself is not independent support for finding a group.
    complete = Not(Exists(V("responses"), "reply", Not(Covers(A("reply", "alongside"), V("members")))))
    others = {"type": "Difference", "a": OBSERVED, "b": V("members")}
    starts = common_prefix(MapList(V("members"), "ex", A("ex", "before")))
    depth = MinOver(V("others"), "ex",
                    Minus(L(0), prefix_size(V("starts"), A("ex", "before"))), L(0))
    return bind(
        ("peers", peers), ("members", Union(V("peers"), V("responses"))),
        ("others", others),
        ("starts", starts),
        ("needed", Minus(L(1), depth)),
        IfThenElse(And(complete, Gt(Count(V("others")), L(0)),
                       Gt(Count(MapSet(V("peers"), "ex", A("ex", "before"))), L(1)),
                       Lte(V("needed"), Count(V("starts")))),
                   record(members=V("members"), others=V("others"),
                          prefix=Slice(V("starts"), L(0), V("needed")),
                          original=A("pattern", "status")), L(None)))


def action_pairs():
    # A value may have moved rather than disappeared. This projection
    # only nominates examples. It cannot decide how to move a field,
    # how often it occurs, or whether the rule replays.
    def absent(source, target):
        values = MapSet(A("ex", target), "field", V("field"))
        return Let("seen", values, FilterList(A("ex", source), "field", Not(In(V("field"), V("seen")))))

    span = Let("d", residual(), Vec(L("span"), get(V("d"), "old"), get(V("d"), "new")))
    carried = Vec(L("difference"), absent("before", "after"), absent("after", "before"))
    basic = Append(V("pairs"), Vec(span, V("ex")))
    additional = Let("change", carried, IfThenElse(
        Or(Gt(Count(at(V("change"), 1)), L(0)), Gt(Count(at(V("change"), 2)), L(0))),
        Append(V("basic"), Vec(V("change"), V("ex"))), V("basic")))
    originals = {"type": "Difference", "a": OBSERVED, "b": V("responses")}
    return {"type": "Fold", "source": originals, "init": Vec(), "var_name": "ex",
            "acc_name": "pairs", "body": Let("basic", basic, additional)}


def focus():
    # A supported relation keeps all of its scope questions. Never
    # reinterpret contrary answers to the same observation as two jobs.
    find = bind(
        ("responses", MapSet(FilterList(OBSERVED, "ex", Not(Eq(A("ex", "alongside"), L(None)))), "ex", V("ex"))),
        ("edits", action_pairs()),
        ("actions", MapSet(V("edits"), "pair", at(V("pair"), 0))),
        ("groups", MapList(V("actions"), "action", group_for_change())),
        ("eligible", FilterList(V("groups"), "group", Not(Eq(V("group"), L(None))))),
        ("partitions", MapSet(V("eligible"), "group", get(V("group"), "members"))),
        IfThenElse(Eq(Count(V("partitions")), L(1)), at(V("eligible"), 0), L(None)))
    valid = And(Not(Eq(A("practice", "unit"), L(None))), Gt(Count(OBSERVED), L(2)),
                Lte(Count(OBSERVED), L(64)),
                In(A("pattern", "status"), SetT(L("unbound_output"), L("inconsistent_layout"))))
    return IfThenElse(FOCUSED, A("pattern", "focus"),
                      IfThenElse(And(Not(Eq(A("pattern", "linked"), L(True))), valid), find, L(None)))


def focused(proposal):
    # A learned local edit might itself match the excluded records.
    # The distinguishing evidence gates every future use of the lesson.
    key = get(A("pattern", "focus"), "prefix")
    return IfThenElse(And(FOCUSED, Not(Eq(Slice(V("case"), L(0), Count(key)), key))),
                      record(status=L("outside_pattern")), proposal)


def group_report():
    def sites(key):
        return Sort(MapList(get(A("pattern", "focus"), key), "ex", A("ex", "site")))

    return IfThenElse(And(FOCUSED, VERIFIED),
                      record(used=sites("members"), other=sites("others"),
                             original=get(A("pattern", "focus"), "original")), L(None))


def relation():
    # Even rows with the same layout can have a common change at different
    # offsets. Try their shared span if binding by column leaves a hole.
    aligned = And(uniform("before"), uniform("after"))
    inside = IfThenElse(aligned, frame_relation(), V("positional"))
    routes = Let("alternatives", alternatives(),
                 IfThenElse(Eq(V("alternatives"), L(None)), inside, V("alternatives")))
    fallback = Let("local", local_relation(),
                   IfThenElse(Eq(V("local"), L(None)), routes, V("local")))
    same = Eq(Count(MapSet(EXAMPLES, "ex", A("ex", "before"))), L(1))
    preferred = IfThenElse(unbound(V("positional")), word_relation(), V("positional"))
    ordinary = bind(("positional", IfThenElse(aligned, induce(), L(None))),
                    ("primary", IfThenElse(aligned, preferred, L(None))),
                    IfThenElse(Eq(V("primary"), L(None)), fallback, V("primary")))
    grouped = And(Not(Eq(A("practice", "unit"), L(None))),
                  Not(Exists(EXAMPLES, "ex", Or(Eq(Count(A("ex", "groups")), L(0)),
                                                Eq(Count(A("ex", "result_groups")), L(0))))))
    specialised = IfThenElse(grouped, insertion_relation(), field_relation())
    attempt = Let("specialised", specialised,
                  IfThenElse(Eq(V("specialised"), L(None)), ordinary, V("specialised")))
    return choose(
        (Exists(EXAMPLES, "ex", Not(Eq(A("ex", "part"), L(None)))), part_relation()),
        (practice_members.eligible(), practice_members.relation(prefix_size, shared_containers())),
        (same, Let("sample", Pick(EXAMPLES), exemplar())),
        default=Let("attempt", attempt, IfThenElse(
            And(Eq(V("attempt"), L(None)), grouped, Lte(Count(EXAMPLES), L(64))),
            leading_relation(), V("attempt"))))


def replay():
    # Refuse a relation that cannot reconstruct every demonstration.
    return choose(
        (Exists(OBSERVED, "ex", And(Eq(A("ex", "isolate"), L(True)),
                                    Not(Eq(get(A("ex", "frame"), "valid"), L(True))))),
         L("need_complete_sequence")),
        (Exists(A("pattern", "exclusions"), "guard", Eq(Count(V("guard")), L(0))),
         L("indistinguishable_exception")),
        (Eq(A("pattern", "method"), L("linked")), linked_replay()),
        (Eq(A("pattern", "method"), L("instruction")), instruction_replay()),
        (Exists(EXAMPLES, "ex", Not(Eq(A("ex", "follow"), L(None)))), L("unexpected_pair")),
        (Exists(EXAMPLES, "ex", Exists(EXAMPLES, "other",
            And(Eq(A("ex", "before"), A("other", "before")),
                Not(Eq(A("ex", "after"), A("other", "after")))))),
         L("contradictory_examples")),
        (Eq(A("pattern", "method"), L("recall")),
         IfThenElse(Gt(learned("locations"), L(1)), L("supported"), L("need_distinct_examples"))),
        (Eq(Count(EXAMPLES), L(0)), L("need_distinct_examples")),
        (Eq(A("pattern", "method"), L("member")), practice_members.replay()),
        (Eq(A("pattern", "method"), L("insert")), insertion_replay()),
        (Eq(A("pattern", "method"), L("lead")), leading_replay()),
        (Eq(A("pattern", "method"), L("span")),
         IfThenElse(Eq(learned("role_conflict"), L(True)), L("need_common_role"), local_replay())),
        (Eq(A("pattern", "method"), L("repeat")),
         IfThenElse(repeat_fits(learned("before"), learned("after")), L("supported"), L("replay_failed"))),
        (Eq(A("pattern", "method"), L("frame")), frame_replay()),
        (Eq(A("pattern", "method"), L("word")), L("supported")),
        (Eq(A("pattern", "method"), L("choice")),
         IfThenElse(Exists(EXAMPLES, "ex", Not(Eq(select_output(A("ex", "before")), A("ex", "after")))),
                    L("replay_failed"), L("supported"))),
        (unbound(A("pattern", "relation")), L("unbound_output")),
        (Exists(EXAMPLES, "ex", Not(And(Covers(learned("before"), A("ex", "before")),
                       Eq(render(A("ex", "before")), A("ex", "after"))))),
         L("replay_failed")), default=L("supported"))


def recognized(fields):
    # Scope the decoder to this practice. A different activity in the same
    # agent may have the very same field order and a different response.
    decoded = Eq({"type": "ShapeDecode", "goal": signature(fields),
                  "codebook_type": "BindingPattern",
                  "codebook_scope": SetT(A("pattern", "name")),
                  "max_steps": 1, "field": "covered_count"}, L(1))
    # The decoder expects a well-formed part. A missing or altered
    # signature cannot stand in for the one learned at replay.
    return IfThenElse(Eq(A("pattern", "signature"), signature(learned("before"))), decoded, L(False))


def request_path(index, request="request"):
    doc = A(request, "document")
    file = at(get(doc, "sources"), index)
    return IfThenElse(Eq(get(doc, "files"), L(None)), get(doc, "path"),
                      get(at(get(doc, "files"), file), "path"))


def request_site(index):
    doc = A("request", "document")
    sites = get(doc, "sites")
    line = at(get(doc, "lines"), index)
    path = request_path(index)
    return choose((Not(Eq(sites, L(None))), at(sites, index)),
                  (And(Not(Eq(path, L(None))), Not(Eq(line, L(None)))),
                   StringConcat(path, L(":"), ToJsonString(line))),
                  default=L(""))


def single_example():
    # One addressed observation permits asking about another location.
    # It still cannot support a prediction.
    return And(Eq(A("pattern", "method"), L("recall")),
               Eq(A("pattern", "status"), L("need_distinct_examples")),
               Eq(learned("locations"), L(1)), Eq(Count(OBSERVED), L(1)),
               recognized(learned("before")),
               Not(Eq(learned("before"), learned("after"))),
               Lte(Count(learned("before")), L(128)),
               Lte(Count(learned("after")), IfThenElse(Eq(A("request", "within"), L(True)), L(256), L(128))),
               Lte(Count(A("request", "cases")), L(8192)),
               Eq(Count(InN("request", "considers_binding")), L(0)))


def replaced_field():
    # Strip the unchanged edges once. Require a one-to-one exchange
    # within one kind of field. Duplicates have no unique origin.
    before, after = learned("before"), learned("after")
    old, new = V("old"), V("new")

    def once(seq, field):
        return Eq(Count(FilterList(seq, "f", Eq(V("f"), field))), L(1))

    valid = And(Eq(Count(get(V("delta"), "old")), L(1)), Eq(Count(get(V("delta"), "new")), L(1)),
                Eq(at(old, 0), at(new, 0)), once(before, old), once(after, new),
                Not(In(old, after)), Not(In(new, before)))
    return bind(
        ("delta", Let("ex", Pick(OBSERVED), residual())),
        ("old", at(get(V("delta"), "old"), 0)), ("new", at(get(V("delta"), "new"), 0)),
        IfThenElse(valid, Vec(old, new, Count(get(V("delta"), "left"))), L(None)))


def named_parts(*, fields_only=False):
    # A single observation can show the same group before and after
    # an edit. Align its margins relative to the changed portion, so
    # insertions and deletions can still have a common boundary.
    before, after = A("sample", "before"), A("sample", "after")
    left = Count(get(V("delta"), "left"))
    old, new = Count(get(V("delta"), "old")), Count(get(V("delta"), "new"))
    span = V("g")
    start, end, name = at(span, 0), at(span, 1), at(span, 2)
    moved = Plus(end, Minus(new, old))
    # A whole value can change shape without changing the role it
    # occupies. Require a named field of the same enclosing structure.
    # Keep the original single-field question for atomic exchanges.
    width = Minus(end, start)
    whole = And(Eq(width, old), Gt(old, L(0)), Gt(new, L(0)), Or(Gt(old, L(1)), Gt(new, L(1))))
    shape = IfThenElse(Eq(role_kind(name), L(None)), L(False) if fields_only else Gt(width, old), whole)
    aligned = And(Lte(start, left), Lte(Plus(left, old), end), shape,
                  In(Vec(start, moved, name), A("sample", "result_groups")))
    parts = MapList(FilterList(A("sample", "groups"), "g", aligned), "g",
                    record(group=name, before=Slice(before, start, end), after=Slice(after, start, moved)))
    active = And(Eq(A("practice", "unit"), L(None)), Gt(Count(A("sample", "groups")), L(0)),
                 Lte(Count(A("sample", "groups")), L(128)))
    return IfThenElse(active,
        bind(("delta", residual(before, after)), ("options", parts),
             FilterList(V("options"), "part", part_fits(before, A("sample", "groups")))), Vec())


def part_fits(fields, groups):
    piece = V("part")
    start = at(V("hits"), 0)
    before, after = get(piece, "before"), get(piece, "after")
    label = Vec(start, Plus(start, Count(before)), get(piece, "group"))
    return Let("hits", located(fields, before, free=True),
               And(Eq(Count(V("hits")), L(1)), In(label, groups),
                   Eq(Count(located(fields, after, free=True)), L(0))))


def part_matches():
    fields, groups = V("case"), at(A("request", "groups"), V("case_index"))
    fits = FilterList(V("parts"), "part", part_fits(fields, groups))
    active = And(Gt(Count(V("parts")), L(0)), Gt(Count(groups), L(0)), Lte(Count(fields), L(128)))
    return IfThenElse(active, fits, Vec())


def part_question(other):
    # A longer group can be incidental. Look for the most specific
    # boundary shared across records and ask at a site where fewer
    # other explanations apply. Keep exact whole-record trials first.
    entries = FilterList(IndexedMap(A("request", "answers"), "answer", "i",
                         record(index=V("i"), parts=get(V("answer"), "parts"))),
                         "m", Gt(Count(get(V("m"), "parts")), L(0)))
    options = get(V("m"), "parts")
    common = FilterList(get(at(V("matches"), 0), "parts"), "part",
                        Not(Exists(V("matches"), "m", Not(In(V("part"), options)))))
    best = Argmax(V("common"), "part", Count(get(V("part"), "before")))
    witness = Argmin(V("matches"), "m", Count(options))
    fields = at(A("request", "cases"), V("index"))
    prompt = bind(
        ("part", best), ("index", get(witness, "index")),
        ("hits", located(fields, get(V("part"), "before"), free=True)),
        record(index=V("index"), part=V("part"), trial=L(True), use=substitute(fields, V("part")),
               boundary=expected_group(V("part")),
               covers=MapList(V("matches"), "m", get(V("m"), "index")),
               before=fields, context=at(A("request", "contexts"), V("index")),
               groups=at(A("request", "groups"), V("index"))))
    fallback = IfThenElse(Eq(V("ordinary"), L(None)), field_question(), V("ordinary"))
    exact = Exists(V("items"), "item", Eq(Count(get(V("item"), "positions")), L(0)))
    # Several occurrences of a common group can be more specific
    # evidence than a larger collection of unrelated positional fits.
    consider = And(Gt(Count(V("matches")), L(0)), Not(exact),
                   Or(Gt(Count(V("matches")), L(1)), Eq(V("ordinary"), L(None))))
    return bind(("matches", entries), ("ordinary", other),
                ("common", IfThenElse(consider, common, Vec())),
                IfThenElse(Gt(Count(V("common")), L(0)), prompt, fallback))


def bound_part(part):
    return record(before=get(part, "before"), after=get(part, "after"), group=get(part, "group"),
                  scope=shared_containers(), at_start=L(False), at_end=L(False), open_end=L(False))


def field_relation():
    # Two independently supplied edits can agree on the same field
    # without a question. Require that role and its two values in
    # every observation. Enforce the boundaries again during replay.
    complete = And(Eq(A("practice", "unit"), L(None)), Gt(Count(EXAMPLES), L(1)),
                   Not(Exists(EXAMPLES, "ex", Or(Gt(Count(A("ex", "before")), L(128)),
                              Gt(Count(A("ex", "after")), L(128)), Not(Eq(A("ex", "alongside"), L(None)))))))
    parts = MapList(EXAMPLES, "sample", named_parts(fields_only=True))
    common = FilterList(at(V("sets"), 0), "part", Not(Exists(V("sets"), "items", Not(In(V("part"), V("items"))))))
    # The same spelling change in different roles does not license
    # dropping the role and substituting inside arbitrary other values.
    changes = MapSet(EXAMPLES, "ex", Let("d", residual(), Vec(get(V("d"), "old"), get(V("d"), "new"))))
    conflict = And(Exists(V("sets"), "options", Gt(Count(V("options")), L(0))), Eq(Count(changes), L(1)))
    return IfThenElse(complete, bind(
        ("sets", parts), ("common", common),
        choose((Eq(Count(V("common")), L(1)), bound_part(at(V("common"), 0))),
               (conflict, record(role_conflict=L(True))), default=L(None))), L(None))


def part_relation():
    # An answer about a group authorises only that named group. The
    # ordinary local relation still has to replay every observation.
    confirmed = FilterList(EXAMPLES, "ex", Not(Eq(A("ex", "part"), L(None))))
    part = A("approved", "part")
    return Let("approved", Pick(confirmed), bound_part(part))


def part_boundary(groups):
    start = at(V("hits"), 0)
    return Or(Eq(learned("group"), L(None)),
              In(Vec(start, Plus(start, Count(learned("before"))), learned("group")), groups))


def displaced_field(fields):
    old, new, previous = (at(V("exchange"), i) for i in range(3))
    # A second record can have a different width or contain the field
    # at another offset. Keep the rest of that record exactly intact.
    hits = FilterList(IndexedMap(fields, "f", "i", IfThenElse(Eq(V("f"), old), V("i"), L(None))),
                      "i", Not(Eq(V("i"), L(None))))
    moved = Or(Not(Eq(Count(fields), Count(learned("before")))), Not(Eq(V("offset"), previous)))
    unique = And(Eq(Count(V("hits")), L(1)), Not(In(new, fields)))
    changed = IndexedMap(fields, "f", "i", IfThenElse(Eq(V("i"), V("offset")), new, V("f")))
    outside = record(status=L("outside_pattern"))
    return IfThenElse(And(Not(Eq(V("exchange"), L(None))), Lte(Count(fields), L(128)), In(old, fields)),
                      bind(("hits", hits), ("offset", at(V("hits"), 0)),
                           choose((Not(unique), outside),
                                  (moved, record(status=L("displaced_field"), use=changed)),
                                  default=record(status=L("same_field")))),
                      outside)


def word_offer():
    before, fields = learned("before"), V("case")
    delta = V("word_delta")
    outside = record(status=L("outside_pattern"))
    eligible = And(Not(Eq(delta, L(None))), Eq(Count(fields), Count(before)), Eq(layout(fields), layout(before)))
    # Only one position varies in the proposed second observation.
    different = IndexedMap(before, "f", "i", IfThenElse(Eq(V("f"), at(fields, V("i"))), L(None), V("i")))
    indices = FilterList(different, "i", Not(Eq(V("i"), L(None))))
    option = record(position=get(V("label"), "position"), carry=V("carry"), fixed=V("fixed"))
    offers = bind(
        ("carry", word_insert(fields)), ("fixed", word_insert(fields, fixed=True)),
        choose((Eq(V("carry"), L(None)), outside),
               (Or(captures_added(fields, V("carry")), captures_added(fields, V("fixed"))),
                record(status=L("uncertain_exception"), reasons=L("reserved"))),
               default=record(status=L("word_offer"), option=option)))
    trial = Let("label", word_pattern(before, delta, at(V("indices"), 0)),
                IfThenElse(Eq(V("label"), L(None)), outside, offers))
    result = Let("indices", indices, IfThenElse(Eq(Count(V("indices")), L(1)), trial, outside))
    return IfThenElse(eligible, result, outside)


def word_question():
    # The first comparable observation can teach a second example.
    # Only show sites that vary in that same position.
    option = get(at(V("offers"), 0), "option")
    related = FilterList(V("offers"), "o", Eq(get(get(V("o"), "option"), "position"), get(option, "position")))
    index = get(at(V("offers"), 0), "index")
    prompt = record(index=index, word=L(True), positions=Vec(get(option, "position")),
                    before=at(A("request", "cases"), index),
                    context=at(A("request", "contexts"), index),
                    groups=at(A("request", "groups"), index),
                    covers=MapList(related, "o", get(V("o"), "index")),
                    carry=get(option, "carry"), fixed=get(option, "fixed"))
    return Let("offers", messages("word_offer", "option"),
               IfThenElse(Gt(Count(V("offers")), L(0)), prompt, L(None)))


def second_observation():
    site = request_site(V("case_index"))
    distinct = And(Gt(Count(site), L(0)), Not(Exists(OBSERVED, "prior", Eq(A("prior", "site"), site))))
    # One record can support both a positional trial and a smaller
    # shared part. Retain both possibilities until we know coverage.
    outside = Eq(get(V("same_order"), "status"), L("outside_pattern"))
    question = bind(
        ("same_order", uncertain_constant(single=True)), ("pieces", part_matches()),
        choose((Eq(Count(V("pieces")), L(0)), IfThenElse(outside, displaced_field(V("case")), V("same_order"))),
               (outside, record(status=L("named_part"), parts=V("pieces"))),
               default=record(status=L("uncertain_constant"), parts=V("pieces"),
                              positions=get(V("same_order"), "positions"))))
    trial = Let("trial", question, IfThenElse(Eq(get(V("trial"), "status"), L("outside_pattern")),
                                               word_offer(), V("trial")))
    return IfThenElse(distinct, trial, record(status=L("outside_pattern")))


def field_question():
    first = at(V("moves"), 0)
    position = get(first, "index")
    # A successful answer can also explain another instance at the
    # original offset. Show that wider scope before asking the teacher.
    eligible = concat(V("moves"), messages("same_field", "status"))
    covered = Sort(MapList(eligible, "move", get(V("move"), "index")))
    prompt = record(index=position, trial=L(True), moved=L(True), use=get(first, "use"),
                    covers=covered,
                    before=at(A("request", "cases"), position),
                    context=at(A("request", "contexts"), position),
                    groups=at(A("request", "groups"), position))
    return Let("moves", messages("displaced_field", "use"),
               IfThenElse(Gt(Count(V("moves")), L(0)), prompt, L(None)))


def uncertain_constant(*, single=False):
    # A fixed value may be an argument that has never varied. Only
    # ask if there is exactly one source and one destination for it.
    fields, template = V("case"), learned("before")
    changed = IndexedMap(template, "f", "i",
                         IfThenElse(And(constant(V("f")), Not(Eq(V("f"), at(fields, V("i"))))),
                                    V("i"), L(None)))
    positions = FilterList(changed, "i", Not(Eq(V("i"), L(None))))

    def unique(side):
        indexes = FilterList(side, "f", Eq(V("f"), at(template, V("pos"))))
        return Eq(Count(indexes), L(1))

    usable = And(Gt(Count(V("lost")), L(0)),
                 practice_extensions.retained(learned("extension"), template, V("lost")),
                 Not(Exists(V("lost"), "pos", Not(And(unique(template), unique(learned("after")))))))
    enabled = And(Not(Eq(A("pattern", "unit"), L(None))),
                  Eq(A("pattern", "method"), L("record")), Lte(Count(template), L(128)),
                  Eq(Count(learned("structure")), L(0)), Eq(Count(disagreements(fields)), L(0)))
    if single:
        # Distinct uses must retain the cue that disappeared in the
        # example. Only uniquely traceable fields may vary. A repeated
        # input could refer to either of two different new values.
        cue = Exists(template, "f", Not(In(V("f"), learned("after"))))
        usable = Or(Eq(fields, template), And(cue, usable))
        enabled = And(Eq(Count(fields), Count(template)), Eq(layout(fields), layout(template)))
    outside = record(status=L("outside_pattern"))
    ask = record(status=L("uncertain_constant"), positions=MapSet(V("lost"), "pos", V("pos")))
    return IfThenElse(enabled, Let("lost", positions, IfThenElse(usable, ask, outside)), outside)


def constant_question():
    # Count all cases whose differences are contained in this one.
    # A subset is a prediction about the usefulness of a question.
    # The actual effect is measured only after the answer.
    missing = get(V("item"), "positions")
    related = FilterList(V("items"), "item", Covers(missing, V("candidate")))
    position = get(at(FilterList(V("items"), "item", Eq(missing, V("best"))), 0), "index")
    votes = MapSet(V("items"), "item", missing)
    ranked = Argmax(V("options"), "candidate", Count(related))
    covers = MapList(FilterList(V("items"), "item", Covers(missing, V("best"))),
                     "item", get(V("item"), "index"))
    source = FilterList(V("best"), "pos", Eq(at(learned("before"), V("pos")), V("field")))
    copied = IndexedMap(learned("after"), "field", "i", Let("src", source,
                         IfThenElse(Eq(Count(V("src")), L(1)), at(V("row"), at(V("src"), 0)),
                                    at(V("fixed"), V("i")))))
    captured = Exists(covers, "affected", practice_extensions.conflict(
        learned, TRAINING, V("affected"), reserved_at, constant, fixed=True))
    common = dict(index=V("index"), covers=covers, before=V("row"),
                  context=at(A("request", "contexts"), V("index")),
                  groups=at(A("request", "groups"), V("index")))
    result = bind(
        ("best", ranked), ("index", position), ("row", at(A("request", "cases"), V("index"))),
        ("fixed", render(V("row"))), ("carry", copied),
        IfThenElse(Eq(A("request", "status"), L("need_distinct_examples")),
                   record(**common, trial=L(True), use=V("carry")),
                   record(**common, positions=Sort(MapList(V("best"), "j", V("j"))),
                          fixed=IfThenElse(captured, L(None), V("fixed")), carry=V("carry"))))
    ordinary = IfThenElse(And(Gt(Count(V("options")), L(0)), Lte(Count(V("options")), L(128)),
                              Eq(Count(InN("request", "considers_binding")), L(0))), result, L(None))
    return bind(
        ("items", messages("uncertain_constant", "positions")), ("options", votes),
        ("usual", ordinary),
        IfThenElse(Eq(A("request", "status"), L("need_distinct_examples")),
                   Let("first", part_question(V("usual")),
                       IfThenElse(Eq(V("first"), L(None)), word_question(), V("first"))), V("usual")))


def context_prompts():
    # A new role and a missing shared role are both reasons to ask.
    # Cover the most observations first, breaking ties by input order.
    prompts = concat(questions(), questions("new_context"))
    count = Count(get(V("candidate"), "covers"))
    top = Argmax(V("prompts"), "candidate", count)
    tied = FilterList(V("prompts"), "candidate", Eq(count, Count(get(V("top"), "covers"))))
    best = Argmin(tied, "candidate", get(V("candidate"), "index"))
    rest = FilterList(V("prompts"), "candidate", Not(Eq(V("candidate"), V("first"))))
    ordered = bind(("top", top), ("first", best), concat(Vec(V("first")), rest))
    return Let("prompts", prompts, IfThenElse(And(Eq(A("pattern", "method"), L("recall")),
                                                  Gt(Count(V("prompts")), L(1))), ordered, V("prompts")))


def edit_question():
    # In an unfamiliar context the observation itself still matches
    # exactly. Offer the one supported output. The same question cannot
    # settle a choice between carrying a value and fixing a constant.
    candidates = A("request", "uncertain")
    first = at(candidates, 0)
    prompt = Let("index", get(first, "index"),
                 record(index=V("index"), covers=get(first, "covers"), use=learned("after"),
                        before=at(A("request", "cases"), V("index")),
                        context=at(A("request", "contexts"), V("index")),
                        groups=at(A("request", "groups"), V("index"))))
    return IfThenElse(And(Eq(A("pattern", "method"), L("recall")), Gt(Count(candidates), L(0)),
                          Eq(Count(InN("request", "considers_binding")), L(0))), prompt, constant_question())


def predict():
    candidate = Let("output", render(V("case")),
                    IfThenElse(Eq(V("case"), V("output")), record(status=L("unchanged")),
                               record(status=L("prediction"), output=V("output"))))
    missing = MapList(learned("structure"), "test",
                      {"type": "Difference", "a": at(V("test"), 1),
                       "b": across(at(V("test"), 0), V("case"))})
    scoped = Let("missing", missing,
                 IfThenElse(Exists(V("missing"), "loss", Gt(Count(V("loss")), L(0))),
                            record(status=L("uncertain_scope"), missing=V("missing")), candidate))
    classify = IfThenElse(
        Covers(values(learned("before")), values(V("case"))),
        Let("divergent", disagreements(V("case")),
            IfThenElse(Gt(Count(V("divergent")), L(0)),
                       record(status=L("need_contrast"), positions=V("divergent")),
                       IfThenElse(Eq(A("pattern", "method"), L("frame")), frame_prediction(), scoped))),
        uncertain_constant())
    return IfThenElse(recognized(V("case")), classify, record(status=L("outside_pattern")))


def root_span(groups, size):
    root = at(groups, 0)
    return And(Gt(Count(groups), L(1)), Eq(at(root, 0), L(0)), Eq(at(root, 1), size))


def outer_limits(groups, size):
    # Preorder makes each outermost child precede its descendants. Only
    # a whole child is a possible start or end of the demonstrated edit.
    limits, group = V("limits"), V("group")
    start, end = at(group, 0), at(group, 1)
    extend = Vec(end, Append(at(limits, 1), start), Append(at(limits, 2), Minus(size, end)))
    return {"type": "Fold", "source": Slice(groups, L(1), L(None)), "init": Vec(L(0), Vec(), Vec()),
            "acc_name": "limits", "var_name": "group", "body": IfThenElse(Lte(at(limits, 0), start), extend, limits)}


def edit_frame(example=None, limits=None, *, preceding=False):
    # Retain the longest unchanged beginning and end that both trees
    # allow. An insertion/deletion needs a nonempty anchor on both sides.
    def field(key):
        return A("ex", key) if example is None else get(example, key)

    before, after = field("before"), field("after")
    old, new = field("groups"), field("result_groups")
    left, right = V("left"), V("right")
    old_size, new_size = Count(before), Count(after)

    def common(index, limit, *requirements):
        same = {"type": "Intersect", "a": MapSet(at(V("old"), index), "p", V("p")),
                "b": MapSet(at(V("new"), index), "p", V("p"))}
        if limits is not None:
            bound = get(limits, "left" if index == 1 else "right")
            requirements = (*requirements, Or(Eq(limits, L(None)), Lte(V("n"), bound)))
        options = FilterList(same, "n", And(Lte(V("n"), limit), *requirements))
        return Argmax(options, "n", V("n"), L(-1))

    def surrounding(groups, size):
        children = Slice(groups, L(1), L(None))
        end = Minus(size, right)
        earlier = FilterList(children, "g", Lte(at(V("g"), 1), left))
        later = FilterList(children, "g", Lte(end, at(V("g"), 0)))
        return Vec(earlier, shifted_groups(later, Minus(L(0), end)))

    def crosses(groups, size):
        def spans(offset):
            return And(Gt(offset, at(V("g"), 0)), Gt(at(V("g"), 1), offset))
        return Exists(Slice(groups, L(1), L(None)), "g", Or(spans(left), spans(Minus(size, right))))

    valid = And(root_span(old, old_size), root_span(new, new_size),
                Eq(at(at(old, 0), 2), at(at(new, 0), 2)), Not(Eq(before, after)),
                Gt(left, L(-1)), Gt(right, L(-1)), Not(crosses(old, old_size)), Not(crosses(new, new_size)),
                Eq(surrounding(old, old_size), surrounding(new, new_size)))
    # For a pure insertion the same separator may be on either side
    # of the addition. Measure the suffix first to keep the prior child.
    change = residual(reverse(before), reverse(after)) if preceding else residual(before, after)
    first, second = (("right", 2), ("left", 1)) if preceding else (("left", 1), ("right", 2))
    extent = Plus(V(first[0]), V("n"))
    return bind(
        ("change", change), ("old", outer_limits(old, old_size)), ("new", outer_limits(new, new_size)),
        (first[0], common(first[1], Count(get(V("change"), "left")))),
        (second[0], common(second[1], Count(get(V("change"), "right")), Gt(old_size, extent), Gt(new_size, extent))),
        record(valid=valid, left=left, right=right))


def prior_neighbour():
    # Require the same complete change in every demonstration, with
    # different children immediately afterwards. If either alignment
    # would split a group, retain the ordinary frame.
    earlier, later = V("earlier"), V("later")

    def excerpt(frame, key):
        fields = A("ex", key)
        return Slice(fields, get(frame, "left"), Minus(Count(fields), get(frame, "right")))

    prior, extended, following = V("prior"), V("extended"), V("following")
    separate = Lte(Minus(Count(A("ex", "before")), get(earlier, "right")), get(later, "left"))
    grows = And(get(earlier, "valid"), Gt(Count(extended), Count(prior)), Lte(Count(extended), L(128)),
                Eq(Slice(extended, L(0), Count(prior)), prior))
    # The final child can be followed by separators also used between
    # children. Matching the beginning first may consume that evidence.
    # Preserve the entire closing slice when the reverse reading fits.
    def last(fields, groups):
        boundary = Minus(Count(A("ex", fields)), get(earlier, "right"))
        return Not(Exists(Slice(A("ex", groups), L(1), L(None)), "child", Gt(at(V("child"), 1), boundary)))

    closed = And(grows, Not(get(later, "valid")), Gt(get(earlier, "right"), L(0)),
                 last("before", "groups"), last("after", "result_groups"))
    tail = Slice(A("ex", "before"), Minus(Count(A("ex", "before")), get(earlier, "right")), L(None))
    retained = And(grows, get(later, "valid"), separate,
                   Eq(Slice(V("prepended"), Minus(Count(V("prepended")), Count(following)), L(None)), following))
    row = bind(("earlier", edit_frame(preceding=True)), ("later", edit_frame()),
               ("prior", excerpt(earlier, "before")), ("extended", excerpt(earlier, "after")),
               ("following", excerpt(later, "before")), ("prepended", excerpt(later, "after")),
               record(example=V("ex"), bounds=earlier, valid=retained, change=Vec(prior, extended), next=following,
                      closing=IfThenElse(closed, tail, L(None))))
    rows, item = V("sites"), V("item")
    agreed = Eq(Count(MapSet(rows, "item", get(item, "change"))), L(1))
    middle = And(Not(Exists(rows, "item", Not(get(item, "valid")))),
                 Gt(Count(MapSet(rows, "item", get(item, "next"))), L(1)))
    closing, frame = get(item, "closing"), get(item, "bounds")
    final = And(Not(Exists(rows, "item", Eq(closing, L(None)))),
                Eq(Count(MapSet(rows, "item", closing)), L(1)),
                Gt(Count(MapSet(EXAMPLES, "ex", A("ex", "before"))), L(1)))
    # Keep the different prefixes so withdrawing the only contrasting
    # example cannot turn two identical records into fresh evidence.
    leading = Let("source", get(item, "example"), Slice(A("source", "before"), L(0), get(frame, "left")))
    at_end = record(valid=L(True), left=get(frame, "left"), right=get(frame, "right"),
                    closing=closing, leading=leading)
    keep = MapList(rows, "item", Vec(get(item, "example"), IfThenElse(functions.present(closing), at_end, frame)))
    return Let("sites", MapList(EXAMPLES, "ex", row), IfThenElse(And(agreed, Or(middle, final)), keep, Vec()))


def context_plan():
    # Capture evidence once, while every demonstration is still whole.
    # A value that varies in the change can be supplied by a field
    # outside it. Preserve every matching source, including aliases.
    n = Count(EXAMPLES)
    complete = And(UNFRAMED, Lte(Count(A("ex", "before")), L(512)), Lte(Count(A("ex", "after")), L(512)))
    shapes = MapSet(EXAMPLES, "ex", Vec(A("ex", "groups"), A("ex", "result_groups")))
    bounded = And(Gt(n, L(1)), Lte(n, L(64)), Not(Exists(EXAMPLES, "ex", Not(complete))))
    eligible = And(bounded, uniform("before"), uniform("after"), Eq(Count(shapes), L(1)))
    changes = MapList(EXAMPLES, "ex", residual())
    beginning = MinOver(V("changes"), "c", Count(get(V("c"), "left")), L(0))
    ending = MinOver(V("changes"), "c", Count(get(V("c"), "right")), L(0))
    exposed = FilterList(columns("right"), "pos",
                         And(Lte(V("beginning"), V("pos")), Gt(V("end"), V("pos"))))
    routes = MapList(exposed, "pos", sources(V("inputs"), V("pos"), "after"))
    copied = FilterList(V("inputs"), "col", Exists(V("routes"), "route", In(V("col"), V("route"))))
    first = Argmin(V("copied"), "i", V("i"))
    last = Argmax(V("copied"), "i", V("i"))
    bounds = record(left=first, right=Minus(Count(at(V("left"), 0)), Plus(last, L(1))))
    evidence = bind(
        ("left", PAntiUnifyWitness(MapList(EXAMPLES, "ex", A("ex", "before")))),
        ("right", PAntiUnifyWitness(MapList(EXAMPLES, "ex", A("ex", "after")))),
        ("changes", changes), ("beginning", beginning), ("end", Minus(Count(at(V("right"), 0)), ending)),
        ("inputs", columns("left")), ("routes", routes), ("copied", copied),
        IfThenElse(Gt(Count(V("copied")), L(0)), bounds, L(None)))
    # Never widen through a malformed edge or an unmatched neighbour.
    same = And(Eq(Count(V("frames")), L(1)), Eq(get(Pick(V("frames")), "valid"), L(True)))
    check = Let("frames", MapSet(EXAMPLES, "ex", edit_frame()), IfThenElse(same, evidence, L(None)))
    grows = Gt(Count(A("ex", "after")), Count(A("ex", "before")))
    consider = And(bounded, Eq(V("limits"), L(None)), Not(Exists(EXAMPLES, "ex", Not(grows))))
    plan = bind(("training", OBSERVED), ("limits", IfThenElse(eligible, check, L(None))),
                record(members=OBSERVED, limits=V("limits"), prior=IfThenElse(consider, prior_neighbour(), Vec())))
    prior = A("practice", "frame_plan")
    return IfThenElse(Eq(get(prior, "members"), OBSERVED), prior, plan)


def instructed_frame():
    # A pure addition can be taught relative to either neighbour.
    # When the two complete readings disagree, require the teacher
    # to name a field of just one of them. Do this before trimming,
    # even for examples delivered in separate sessions.
    fields, frame = A("ex", "before"), V("candidate")
    part = Slice(fields, get(frame, "left"), Minus(Count(fields), get(frame, "right")))
    named = Exists(part, "cell", In(at(V("cell"), 1), V("words")))
    both = Vec(edit_frame(), edit_frame(preceding=True))
    valid = FilterList(both, "candidate", get(frame, "valid"))
    distinct = MapSet(valid, "candidate", frame)
    short = IfThenElse(Gt(Count(V("readings")), L(1)),
                       FilterList(V("readings"), "candidate", named), V("readings"))
    return bind(("words", values(A("ex", "instruction"))), ("readings", distinct), ("chosen", short),
                IfThenElse(Eq(Count(V("chosen")), L(1)), Pick(V("chosen")), record(valid=L(False))))


def frame_rule():
    # Reduce only observations explicitly offered for learning inside a
    # larger record. The resulting pair goes through ordinary induction.
    frame = A("ex", "frame")
    left, right = get(frame, "left"), get(frame, "right")
    plan = A("practice", "frame_plan")
    earlier = FilterList(get(plan, "prior"), "row", Eq(at(V("row"), 0), V("ex")))
    measure = Let("prior", earlier, IfThenElse(Eq(Count(V("prior")), L(1)), at(at(V("prior"), 0), 1),
                                              edit_frame(limits=get(plan, "limits"))))
    measure = practice_surround.single_child(measure, located, root_span, shifted_groups)
    effects = [["set_attr", "practice", "frame_plan", T(IfThenElse(INSTRUCTED, L(None), context_plan()))],
               ["set_attr", "ex", "frame", T(IfThenElse(INSTRUCTED,
                   practice_local_names.capture(instructed_frame(), word_for), measure))],
               ["set_attr", "ex", "predecessor", T(practice_two_changes.observe())],
               ["set_attr", "ex", "chain", T(practice_chain.observe())],
               ["set_attr", "ex", "neighbours", T(practice_neighbours.observe())]]
    for name, key in (("before", "groups"), ("after", "result_groups")):
        row, groups = A("ex", name), A("ex", key)
        end = Minus(Count(row), right)
        root = Vec(L(0), Minus(end, left), at(at(groups, 0), 2))
        nested = FilterList(Slice(groups, L(1), L(None)), "g",
                            And(Lte(left, at(V("g"), 0)), Lte(at(V("g"), 1), end)))
        shape = concat(Vec(root), shifted_groups(nested, Minus(L(0), left)))
        effects.extend([
            ["set_attr", "ex", key, T(IfThenElse(get(frame, "valid"), shape, groups))],
            ["set_attr", "ex", name, T(IfThenElse(get(frame, "valid"), Slice(row, left, end), row))],
        ])
    return {
        "name": "binding_isolate", "match": [PRACTICE, ["practice", "binding_example", "ex"]],
        "where": And(OWNER, UNFRAMED), "effects": effects,
    }


def nearest_owner(context):
    # A reader reports a role followed by that role with a name.
    # Compare the first such observation from the inside out. An
    # outer namesake cannot rescue a change of the inner owner.
    role, name = V("enclosing"), V("named")
    parts = {"type": "Split", "text": name, "sep": L(" ")}
    matches = Let("parts", parts, And(Gt(Count(V("parts")), L(1)), Eq(at(V("parts"), 0), role)))
    pair = IfThenElse(Eq(role_kind(name), L(None)), matches, Eq(at(name, 0), role))
    candidates = ZipWith(context, Slice(context, L(1), L(None)), "enclosing", "named",
                         IfThenElse(pair, name, L(None)))
    return at(FilterList(candidates, "owner", Not(Eq(V("owner"), L(None)))), 0)


def inside_fields():
    # In a described edit the first fields come from the instruction.
    # These are part of the learned relation but never take up space
    # in the document being searched.
    return IfThenElse(INSTRUCTED, Slice(learned("before"), learned("length"), L(None)), learned("before"))


def inside_template():
    # One record permits a question. A prediction needs two complete
    # records with a common arrangement on each side, nested groups included.
    before, after = A("sample", "groups"), A("sample", "result_groups")
    same = And(Eq(A("ex", "groups"), before), Eq(A("ex", "result_groups"), after))
    trial = Eq(A("request", "status"), L("need_distinct_examples"))
    ready = Or(Eq(A("pattern", "method"), L("recall")),
               And(Eq(A("pattern", "method"), L("record")),
                   Exists(learned("routes"), "r", Gt(Count(V("r")), L(0)))))
    endings = MapSet(OBSERVED, "ex", get(A("ex", "frame"), "closing"))
    leading = MapSet(OBSERVED, "ex", get(A("ex", "frame"), "leading"))
    complete = Or(Eq(get(A("sample", "frame"), "closing"), L(None)),
                  And(Eq(A("pattern", "method"), L("recall")), Gt(Count(leading), L(1)), Not(In(L(None), leading))))
    described = And(INSTRUCTED, Eq(learned("span"), L(None)),
                    Not(Exists(OBSERVED, "ex", Not(Eq(A("ex", "isolate"), L(True))))))
    useful = And(Not(FOCUSED), Not(Eq(A("practice", "unit"), L(None))), Eq(Count(endings), L(1)), complete,
                 Or(trial, ready, described),
                 Exists(inside_fields(), "field", constant(V("field"))),
                 root_span(before, Count(inside_fields())), root_span(after, Count(learned("after"))),
                 Eq(at(at(before, 0), 2), at(at(after, 0), 2)), Not(Exists(OBSERVED, "ex", Not(same))))
    scope = IfThenElse(trial, SetT(), Let("training", OBSERVED, shared_containers()))
    # The two-sided cue can identify a place to insert. It cannot
    # authorise a substitution in an unfamiliar enclosing scope.
    n, m = Count(learned("before")), Count(learned("after"))
    insert = And(Gt(m, n), Or(Eq(Slice(learned("after"), L(0), n), learned("before")),
                                Eq(Slice(learned("after"), Minus(m, n), L(None)), learned("before"))))
    local = And(insert, Eq(A("pattern", "method"), L("recall")), Eq(V("chain"), L(None)))
    # A surviving record on the right sometimes has a known neighbour
    # on its left. Reuse the observation made before trimming the example.
    before_right = And(Gt(m, n), Eq(Slice(learned("after"), Minus(m, n), L(None)), learned("before")),
                       Not(Eq(Slice(learned("after"), L(0), n), learned("before"))))
    # For a one-example insertion, even an exact match can be a field
    # left untouched next to the addition. Across owners, require
    # a location, two intact neighbours or a checked question.
    check = IfThenElse(And(trial, insert, effects.TESTING), practice_checks.failing_parent("request"), L(None))
    template = Let("chain", IfThenElse(INSTRUCTED, L(None), practice_chain.common(OBSERVED)),
                   record(before=before, after=after, scope=scope, trial=trial, chain=V("chain"), check=check,
                          owner=IfThenElse(And(trial, insert), nearest_owner(A("sample", "context")), L(None)),
                          prior=IfThenElse(And(trial, before_right), A("sample", "predecessor"), L(None)),
                          closing=get(A("sample", "frame"), "closing"),
                          neighbours=IfThenElse(local, practice_neighbours.common(OBSERVED), L(None))))
    return Let("sample", Pick(OBSERVED), IfThenElse(useful, template, L(None)))


def inner_changes(part):
    # Keep the demonstrated and observed values side by side.
    pairs = ZipWith(learned("before"), part, "old", "new", Vec(V("old"), V("new")))
    return FilterList(pairs, "p", Not(Eq(at(V("p"), 0), at(V("p"), 1))))


def traceable(part):
    # A varying input must have a unique origin. It may be used several
    # times. Do not let its new value capture a literal in the example.
    before, after = learned("before"), learned("after")
    left, right = at(V("pair"), 0), at(V("pair"), 1)
    ambiguous = Or(Not(In(left, after)),
                   Not(Eq(Count(FilterList(before, "f", Eq(V("f"), left))), L(1))),
                   In(right, before), In(right, after))
    return Let("moved", inner_changes(part),
               And(Gt(Count(V("moved")), L(0)), Gt(Count(before), Count(V("moved"))),
                   Not(Exists(V("moved"), "pair", ambiguous))))


def inner_trial():
    routes = FilterList(V("moved"), "p", Eq(at(V("p"), 0), V("cell")))
    copy = Let("source", routes, IfThenElse(Eq(Count(V("source")), L(1)),
                                           at(at(V("source"), 0), 1), V("cell")))
    return Let("moved", inner_changes(V("case")), record(
        status=L("prediction"), output=MapList(learned("after"), "cell", copy)))


def shifted_groups(groups, offset):
    return MapList(groups, "child", Vec(Plus(at(V("child"), 0), offset),
                                        Plus(at(V("child"), 1), offset), at(V("child"), 2)))


def contained_layout(fields, groups, given):
    # A group crossing either edge stays in the comparison. Its offset
    # or length cannot match a complete child of the example.
    start = V("start")
    end = Plus(start, Count(inside_fields()))
    overlaps = And(Gt(at(V("child"), 1), start), Gt(end, at(V("child"), 0)))
    touching = FilterList(Slice(groups, L(1), L(None)), "child", overlaps)
    relative = shifted_groups(touching, Minus(L(0), start))
    expected = shifted_groups(Slice(given, L(1), L(None)), L(0))
    compatible = And(root_span(groups, Count(fields)), Eq(at(at(groups, 0), 2), at(at(given, 0), 2)),
                     Gt(Count(fields), Count(inside_fields())))
    return compatible, relative, expected


def contained_sites(fields, groups):
    start, given = V("start"), get(A("request", "template"), "before")
    end = Plus(start, Count(inside_fields()))
    compatible, relative, expected = contained_layout(fields, groups, given)
    part = V("part")
    trial = get(A("request", "template"), "trial")
    confirmed = And(Covers(learned("before"), part), Eq(Count(disagreements(part)), L(0)))
    trace = Or(Eq(part, learned("before")), And(Eq(layout(part), V("layout")), traceable(part)))
    subject = at(A("request", "subjects"), V("case_index"))
    described = And(Covers(inside_fields(), part), Eq(relative, V("expected")),
                    bind(("case", part), ("combined", concat(A("request", "instruction"), part)),
                         instruction_fits(given, subject)))
    ordinary = And(IfThenElse(trial, trace, confirmed), Eq(relative, V("expected")), recognized(part))
    fits = Let("part", Slice(fields, start, end), IfThenElse(INSTRUCTED, described, ordinary))
    starts = MapSet(groups, "child", at(V("child"), 0))
    matches = FilterList(starts, "start", And(Lte(end, Count(fields)), fits))
    # An intact copy gives a more specific question than substitutions
    # in neighbouring records. This can only narrow a one-example trial.
    identical = FilterList(V("matches"), "start", Eq(Slice(fields, start, end), learned("before")))
    offer = Let("identical", identical,
                IfThenElse(Eq(Count(V("identical")), L(1)), V("identical"), V("matches")))
    search = bind(("expected", expected), ("layout", IfThenElse(trial, layout(learned("before")), L(None))),
                  ("matches", matches), Sort(IfThenElse(And(trial, Gt(Count(V("matches")), L(1))),
                                                      offer, V("matches"))))
    repeat = practice_chain.sites(fields, groups, learned("before"), given, shifted_groups,
                                  And(Eq(Count(disagreements(part)), L(0)), recognized(part)))
    use = IfThenElse(Eq(get(A("request", "template"), "chain"), L(None)), search, repeat)
    expected_sides = get(A("request", "template"), "neighbours")
    local = practice_neighbours.matches(fields, groups, start, end, expected_sides)
    # A second copy of the anchor in this unit makes the intent
    # ambiguous, even if only one copy has familiar neighbours.
    sites = Let("potential", use, IfThenElse(And(functions.present(expected_sides),
                Eq(Count(V("potential")), L(1))), FilterList(V("potential"), "start", local), V("potential")))
    # Require one occurrence and the same final bytes. Moving the
    # example into the middle is a different operation.
    closing = get(A("request", "template"), "closing")
    fits_end = And(Eq(Count(V("sites")), L(1)), Let("start", at(V("sites"), 0),
                   Eq(Slice(fields, end, L(None)), closing)))
    checked = Let("sites", sites, IfThenElse(Or(Eq(closing, L(None)), fits_end), V("sites"), Vec()))
    return IfThenElse(compatible, checked, Vec())


def binding_terms(fields, groups):
    terms = MapSet(fields, "pair", identifier(V("pair")))
    if groups is None:
        return terms
    # In a Python terminal observation, an attribute's final identifier
    # and a keyword's label are not local reads. Keep the base object,
    # the value of the keyword and every other occurrence of the name.
    role = at(V("group"), 2)
    labels = FilterList(groups, "group", In(role, Vec(L("attribute"), L("keyword_argument"))))
    slots = MapSet(labels, "group", IfThenElse(Eq(role, L("attribute")),
                   Minus(at(V("group"), 1), L(1)), at(V("group"), 0)))
    kind = StringConcat(L("python/"), A("practice", "unit"), L("/identifier"))
    selected = And(Eq(at(V("pair"), 0), kind), Not(In(V("i"), V("slots"))))
    names = IndexedMap(fields, "pair", "i", IfThenElse(selected, identifier(V("pair")), L(None)))
    python = Eq(at({"type": "Split", "text": at(at(fields, 0), 0), "sep": L("/")}, 0), L("python"))
    return IfThenElse(python,
        Let("slots", slots, MapSet(FilterList(names, "n", Not(Eq(V("n"), L(None)))), "n", V("n"))),
        terms)


def unobserved_locals(fields):
    # A compiler reports a local even before its first assignment.
    # Do not introduce the first use of a non-parameter local here.
    # An earlier occurrence is evidence, not proof of definite assignment.
    scope = at(get(A("request", "document"), "local_scopes"), V("case_index"))
    names = MapSet(learned("local_words"), "i", payload(A("request", "instruction"), V("i")))
    earlier = Slice(fields, L(0), V("start"))
    groups = at(A("request", "groups"), V("case_index"))
    assigned = And(In(V("name"), at(V("scope"), 0)), Not(In(V("name"), at(V("scope"), 1))))
    late = FilterList(names, "name", And(assigned, Not(In(V("name"), V("seen")))))
    return Let("scope", scope, IfThenElse(And(INSTRUCTED, Gt(Count(learned("local_words")), L(0)),
                                                Eq(Count(V("scope")), L(2))),
                                         Let("seen", binding_terms(earlier, groups), late), SetT()))


def conflicting_bindings(fields, replacement, *, contained=True):
    def difference(a, b):
        return {"type": "Difference", "a": a, "b": b}

    def local(names, environment):
        return {"type": "Intersect", "a": names, "b": environment}

    template = V("bounds")
    visible = reserved_at(V("case_index"))
    before = binding_terms(Slice(fields, V("start"), V("end")), get(template, "before") if contained else None)
    after = binding_terms(replacement, get(template, "after") if contained else None)
    # Keep locals used later, and identify exactly which introduced
    # names have different bindings in any of the demonstrations.
    later = MapSet(Slice(fields, V("end"), L(None)), "pair", identifier(V("pair")))
    lost = local(local(difference(V("old"), V("new")), visible), later)
    different = Not(Eq(In(V("name"), A("ex", "reserved")), In(V("name"), visible)))
    # The instruction can supply a new local by role. Its presence
    # and position in the output are verified on the inner record
    # before assembling this wider result. Constants keep the old test.
    named = And(INSTRUCTED, Exists(learned("local_words"), "i",
                Eq(payload(A("request", "instruction"), V("i")), V("name"))))
    conflict = FilterList(difference(V("new"), V("old")), "name",
                          And(Not(named), Exists(OBSERVED, "ex", different)))
    inner = enclosed_changes(Slice(fields, V("start"), V("end")), replacement, contained=contained)
    names = Union(inner, Union(lost, MapSet(conflict, "name", V("name"))))
    if contained:
        # A copied statement can rebind one of the two added names.
        # Refuse to reuse the same local across a write we cannot prove safe.
        additions = concat(get(learned("wrap"), "left"), get(learned("wrap"), "right"))
        overlap = local(local(MapSet(additions, "p", identifier(V("p"))), V("old")), visible)
        names = Union(names, IfThenElse(get(template, "surround"), overlap, SetT()))
        names = Union(names, unobserved_locals(fields))
    return bind(("old", before), ("new", after), Sort(MapList(names, "name", V("name"))))


def repeated_addition(fields, groups, replacement):
    # An existing sibling may be separated by another item or a comment.
    # Check complete children individually. The same tokens nested in a
    # different parent are not evidence that this addition is present.
    original, revised = V("original"), V("revised")
    n, size = Count(original), Count(revised)
    delta = Minus(size, n)
    appended = Eq(Slice(revised, L(0), n), original)
    prepended = Eq(Slice(revised, delta, L(None)), original)
    tree = get(V("bounds"), "after")
    spans = ZipWith(at(V("limits"), 1), at(V("limits"), 2), "a", "b", Vec(V("a"), Minus(size, V("b"))))
    i, j = at(V("span"), 0), at(V("span"), 1)
    added = Or(And(V("append"), Lte(n, i)), And(V("prepend"), Lte(j, delta)))
    shape = practice_surround.portion(tree, i, j, shifted_groups)
    found = practice_surround.already(fields, groups, V("added"), V("expected"), shifted_groups, located)
    same = bind(("added", Slice(revised, i, j)), ("expected", practice_surround.children(shape)), found)
    check = Let("limits", outer_limits(tree, size), Exists(FilterList(spans, "span", added), "span", same))
    compare = bind(("append", appended), ("prepend", prepended), IfThenElse(
        Or(V("append"), V("prepend")), check, L(False)))
    return bind(("original", Slice(fields, V("start"), V("end"))), ("revised", replacement),
                IfThenElse(And(Gt(size, n), Lte(size, L(256)), root_span(tree, size)), compare, L(False)))


def local_evidence():
    within = Eq(A("request", "within"), L(True))
    return IfThenElse(within, get(A("request", "template"), "neighbours"), learned("neighbours"))


def local_review():
    return And(functions.present(local_evidence()), Not(effects.TESTING),
               Eq(get(A("request", "document"), "targets"), L(None)))


def replace_part(fields, groups):
    start, end, inner = V("start"), V("end"), V("inner")
    unfamiliar = And(Eq(A("pattern", "method"), L("recall")), Eq(get(inner, "status"), L("new_context")))
    replacement = IfThenElse(unfamiliar, learned("after"), get(inner, "output"))
    result = concat(concat(Slice(fields, L(0), start), replacement), Slice(fields, end, L(None)))
    move = Minus(Count(replacement), Minus(end, start))
    root = Vec(L(0), Plus(Count(fields), move), at(at(groups, 0), 2))
    left = FilterList(groups, "g", Lte(at(V("g"), 1), start))
    right = FilterList(groups, "g", Lte(end, at(V("g"), 0)))
    template = V("bounds")
    children = Slice(get(template, "after"), L(1), L(None))
    prefix = IfThenElse(Eq(get(template, "chain"), L(None)), concat(Vec(root), left),
                        practice_chain.prefix(groups, start, end, move))
    arrangement = concat(concat(prefix, shifted_groups(children, start)),
                         shifted_groups(right, move))
    window = record(start=start, end=end, groups=arrangement)
    output = IfThenElse(INSTRUCTED, record(status=L("prediction"), output=result, window=window,
                                          result_groups=arrangement),
                        record(status=L("prediction"), output=result, window=window))
    # Keep the small aligned pair separate from the whole body used
    # to check the rendered choice and its address.
    fragment = record(before=Slice(fields, start, end), use=replacement,
                      groups=get(template, "before"), result_groups=get(template, "after"),
                      relocation=get(template, "relocation"))
    owner = nearest_owner(at(A("request", "contexts"), V("case_index")))
    review = record(status=L("review_site"), window=window,
                    option=record(fragment=fragment, use=result, check=get(template, "check"),
                                  source_owner=get(template, "owner"), target_owner=owner))
    point = record(start=start, end=end)
    prompt = record(status=L("select_site"), window=point)
    local = record(status=L("select_site"), window=point, proposal=record(
        status=L("prediction"), output=result, window=window, result_groups=arrangement))
    exact = And(get(template, "trial"), Eq(Slice(fields, start, end), learned("before")))
    marked = record(status=L("select_site"), window=point, exact=review)
    accepted = And(Eq(A("request", "answered"), L(True)), Eq(A("request", "choice"), L("use")),
                   Eq(A("request", "answered_index"), V("case_index")),
                   Exists(N("request", "answers_binding"), "previous",
                          Eq(get(A("previous", "question"), "use"), result)))
    targets = get(A("request", "document"), "targets")
    expected = get(template, "owner")
    # Two intact neighbours in owners of the same kind are enough
    # to ask about the gap. A changed field on either side is not.
    def kind(name):
        return IfThenElse(Eq(role_kind(name), L(None)),
                          at({"type": "Split", "text": name, "sep": L(" ")}, 0), role_kind(name))

    prior, observed = get(template, "prior"), V("observed_owner")
    bracketed = And(exact, Gt(Count(prior), L(0)), functions.present(observed), Eq(kind(expected), kind(observed)),
                    Eq(prior, practice_two_changes.prior(fields, groups, start)))
    # A failing parent may justify asking about one literal copy.
    # It grants neither permission to edit nor authority to select
    # among several copies. unique_copy checks the entire batch.
    checked = And(functions.present(get(template, "check")), functions.present(observed),
                  Eq(kind(expected), kind(observed)))
    changed_owner = And(get(template, "trial"), Eq(targets, L(None)), functions.present(expected),
                        Let("observed_owner", owner, Not(Or(Eq(expected, observed), bracketed, checked))))
    decision = choose(
        (Gt(Count(V("conflicts")), L(0)), record(status=L("uncertain_exception"), reasons=L("reserved"),
                                                 bindings=V("conflicts"))),
        (changed_owner, record(status=L("uncertain_scope"), missing=Vec(SetT(expected)), containers=L(True),
                               source_owner=expected, exact_copy=exact)),
        (And(INSTRUCTED, functions.present(learned("exchange"))),
         practice_local_names.question(learned("exchange"), reserved_at(V("case_index")), output,
                                       payload, replacement_names)),
        # A requested experiment may test this exact reconstruction.
        # Only a complete measurement can release the chosen preview.
        # It never becomes an answer or an example.
        (And(Or(effects.TESTING, INSTRUCTED), Eq(A("request", "status"), L("supported")), Not(unfamiliar)), output),
        (local_review(), local),
        (Eq(targets, L(None)), choose((accepted, output), (exact, marked), default=prompt)),
        (Or(get(template, "trial"), unfamiliar), IfThenElse(Eq(Count(targets), L(1)), review, prompt)),
        default=output)
    return choose(
        (Not(Or(Eq(get(inner, "status"), L("prediction")), unfamiliar)), inner),
        (Gt(Count(located(fields, replacement, free=True)), L(0)), record(status=L("target_present"))),
        (repeated_addition(fields, groups, replacement), record(status=L("target_present"))),
        default=Let("conflicts", conflicting_bindings(fields, replacement), decision))


def inside_prediction():
    fields, groups = V("case"), at(A("request", "groups"), V("case_index"))
    context = containers(at(A("request", "contexts"), V("case_index")))
    lost = {"type": "Difference", "a": get(A("request", "template"), "scope"), "b": context}
    # A local match amidst unfamiliar surroundings can be displayed
    # for review. The ordinary scope still governs a direct prediction.
    visible = reserved_at(V("case_index"))
    blocked = record(status=L("uncertain_exception"), reasons=L("reserved"),
                     missing=missing_binding(visible, V("out")))
    exchange = practice_local_names.check(learned("exchange"), visible, V("out"), payload,
                                          added_locals, scope_fields)
    allowed = IfThenElse(functions.present(learned("exchange")), exchange, instructed_bindings(visible, V("out")))
    described = bind(("combined", concat(A("request", "instruction"), V("case"))),
                     ("out", instructed_result(V("case"))),
                     IfThenElse(allowed, within_scope(V("out")), blocked))
    proposal = choose((INSTRUCTED, described),
                      (local_review(), record(status=L("prediction"), output=learned("after"))),
                      (get(A("request", "template"), "trial"), inner_trial()),
                      (Eq(A("pattern", "method"), L("recall")), recall()), default=predict())
    apply = bind(
        ("start", at(V("hits"), 0)), ("end", Plus(V("start"), Count(inside_fields()))),
        ("inner", Let("case", Slice(fields, V("start"), V("end")),
                      respect_exclusions(proposal))),
        record(start=V("start"), end=V("end"), inner=V("inner"), bounds=A("request", "template")))
    ordinary = Let("hits", contained_sites(fields, groups), choose(
        (Eq(Count(V("hits")), L(0)), record(status=L("outside_pattern"))),
        (Gt(Count(V("hits")), L(1)), record(status=L("multiple_sites"), positions=V("hits"))),
        (And(Gt(Count(lost), L(0)), Not(local_review())),
         record(status=L("uncertain_scope"), missing=Vec(lost), containers=L(True))),
        default=apply))
    surround = practice_surround.apply(fields, groups, learned, context, shifted_groups, root_span, outer_limits)
    subtree = practice_subtree.apply(fields, groups, learned, context, shifted_groups, root_span, constant, recognized)
    move = practice_relocation.apply(fields, groups, learned, context, shifted_groups, located, root_span, recognized)
    plan = choose((Eq(learned("method"), L("relocate")), move),
                  (Eq(learned("method"), L("surround")), surround),
                  (Eq(learned("method"), L("subtree")), subtree), default=ordinary)
    ready = bind(*((key, get(V("plan"), key)) for key in ("start", "end", "inner", "bounds")),
                 replace_part(fields, groups))
    return Let("plan", plan, IfThenElse(Eq(get(V("plan"), "bounds"), L(None)), V("plan"), ready))


def unique_copy():
    # Ask directly only about a literal copy that survived the group
    # and binding checks. Count across all files. A duplicate in a
    # different context still leaves the location to the teacher.
    item = V("candidate")
    offered = functions.present(get(item, "exact"))
    copies = Sum(A("request", "cases"), "row", Count(located(V("row"), learned("before"), free=True)))
    unique = Eq(copies, L(1))
    eligible = And(Eq(Count(FilterList(V("candidates"), "candidate", offered)), L(1)), unique)
    location = In(get(item, "status"), Vec(L("select_site"), L("multiple_sites")))
    answer = choose((offered, get(item, "exact")), (location, record(status=L("outside_pattern"))), default=item)
    return IfThenElse(eligible, MapList(V("candidates"), "candidate", answer), V("candidates"))


def inside_question():
    index = get(V("review"), "index")
    option = get(V("review"), "option")
    question = record(index=index, covers=Vec(index), trial=L(True), use=get(option, "use"),
                      check=get(option, "check"), source_owner=get(option, "source_owner"),
                      target_owner=get(option, "target_owner"),
                      new_context=Eq(A("request", "status"), L("supported")),
                      fragment=get(option, "fragment"), before=at(A("request", "cases"), index),
                      context=at(A("request", "contexts"), index), groups=at(A("request", "groups"), index))
    return Let("offers", messages("review_site", "option"),
               IfThenElse(Eq(Count(V("offers")), L(1)), Let("review", at(V("offers"), 0), question), L(None)))


def recall():
    context = at(A("request", "contexts"), V("case_index"))
    missing = {"type": "Difference", "a": learned("roles"), "b": roles(context)}
    value = at(context, at(V("test"), 0))
    unseen = Not(In(value, at(V("test"), 1)))
    kind = at(V("test"), 2)
    novel = FilterList(learned("provisional"), "test", And(unseen,
                       IfThenElse(Eq(kind, L(None)), Not(Eq(value, L(None))),
                                  Not(And(at(V("test"), 3), Eq(kind, role_kind(value)))))))
    disputed = MapSet(V("novel"), "test", at(V("test"), 0))
    generalise = Let("novel", novel, IfThenElse(Gt(Count(V("novel")), L(0)),
                     record(status=L("new_context"), missing=Vec(disputed)),
                     record(status=L("prediction"), output=learned("after"))))
    return choose(
        (Not(And(Eq(learned("before"), V("case")), recognized(V("case")))),
         record(status=L("outside_pattern"))),
        (Eq(learned("after"), V("case")), record(status=L("unchanged"))),
        default=Let("lost", missing, IfThenElse(Gt(Count(V("lost")), L(0)),
                    record(status=L("uncertain_scope"), missing=Vec(V("lost"))), generalise)))


def messages(status, field):
    values = {field: get(V("answer"), field)}
    item = record(index=V("i"), **values)
    if field == "reasons":
        bindings = get(V("answer"), "bindings")
        item = IfThenElse(Eq(bindings, L(None)), item, record(index=V("i"), bindings=bindings, **values))
    indexed = IndexedMap(A("request", "answers"), "answer", "i",
        IfThenElse(Eq(get(V("answer"), "status"), L(status)),
                   item, L(None)))
    return FilterList(indexed, "message", Not(Eq(V("message"), L(None))))


def questions(status="uncertain_scope"):
    # A confirming observation removes precisely its missing relations from
    # the intersection. Ask about maximal losses. One such observation would
    # also settle every subset. Ties share the first location for display.
    loss = get(V("item"), "missing")
    maximal = FilterList(V("unique"), "need", Not(Exists(V("unique"), "other",
        And(Not(Eq(V("need"), V("other"))), Covers(V("need"), V("other"))))))
    equal = FilterList(V("items"), "item", Eq(loss, V("need")))
    related = FilterList(V("items"), "item", Covers(loss, V("need")))
    fields = ZipWith(learned("structure"), V("need"), "test", "lack",
                     IfThenElse(Gt(Count(V("lack")), L(0)), at(V("test"), 0), Vec()))
    positions = {"type": "Fold", "source": fields, "init": SetT(), "acc_name": "used",
                 "var_name": "part", "body": Union(V("used"), V("part"))}
    number = get(at(equal, 0), "index")
    covered = MapList(related, "item", get(V("item"), "index"))
    scoped = SetT(L("recall"), L("span"), L("repeat"), L("insert"), L("lead"), L("instruction"), L("computed"),
                  L("relocate"), L("surround"), L("subtree"))
    enclosing = Eq(get(at(A("request", "answers"), number), "containers"), L(True))
    prompt = IfThenElse(Or(enclosing, In(A("pattern", "method"), scoped)),
                        record(index=number, roles=Sort(MapList(at(V("need"), 0), "r", V("r"))), covers=covered),
                        record(index=number, positions=Sort(MapList(positions, "pos", V("pos"))),
                               covers=covered))
    if status == "uncertain_scope":
        source_owner = get(at(A("request", "answers"), number), "source_owner")
        # A single missing role can cover many owners. Preserve each
        # address and the evidence available there, even on the same line.
        i = V("site_index")
        detail = record(index=i, owner=nearest_owner(at(A("request", "contexts"), i)),
                        exact=get(at(A("request", "answers"), i), "exact_copy"))
        single = IfThenElse(Eq(Count(V("places")), L(1)), get(at(V("places"), 0), "owner"), L(None))
        owners = Let("places", MapList(covered, "site_index", detail),
                     record(index=number, roles=Vec(source_owner), covers=covered, source_owner=source_owner,
                            target_owner=single, owner_sites=V("places")))
        prompt = IfThenElse(functions.present(source_owner), owners, prompt)
    if status == "new_context":
        current = at(A("request", "contexts"), number)
        unknown = MapList(Sort(MapList(at(V("need"), 0), "i", V("i"))), "i", Vec(V("i"), at(current, V("i"))))
        prompt = record(index=number, novel=unknown, covers=covered)
    return Let("items", messages(status, "missing"),
               Let("unique", MapSet(V("items"), "item", loss),
                   MapList(maximal, "need", prompt)))


def demonstration_question():
    # A nearby record is grounds for a question only. If two edits do
    # different things, look for another record with the same values at
    # the positions one of them changed. Let the teacher decide its fate.
    rows = A("request", "cases")
    shown = A("request", "introduced")
    before, after = A("example", "before"), A("example", "after")
    changed = IndexedMap(before, "field", "j",
                         IfThenElse(Eq(V("field"), at(after, V("j"))), L(None), V("j")))
    known = MapSet(Union(OBSERVED, KEPT), "ex", A("ex", "before"))
    different = Not(In(V("probe"), V("observed")))
    same_cue = Not(Exists(V("changed"), "j",
                          Not(Eq(at(before, V("j")), at(V("probe"), V("j"))))))
    relevant = And(addressed(V("i")), Eq(Count(before), Count(V("probe"))), same_cue, different,
                   Eq(layout(V("probe")), V("layout")))
    distance = Count(FilterList(ZipWith(before, V("probe"), "x", "y", Eq(V("x"), V("y"))),
                                "equal", Not(V("equal"))))
    candidate = record(index=V("i"), distance=distance)
    scores = IndexedMap(rows, "probe", "i", IfThenElse(relevant, candidate, L(None)))
    others = FilterList(scores, "score", Not(Eq(V("score"), L(None))))
    possible = bind(
        ("changed", FilterList(changed, "position", Not(Eq(V("position"), L(None))))),
        ("layout", layout(before)),
        ("nearby", others),
        ("nearest", Argmin(V("nearby"), "item", get(V("item"), "distance"))),
        IfThenElse(And(Gt(Count(V("changed")), L(0)), Gt(Count(V("nearby")), L(0))),
                   record(index=get(V("nearest"), "index"), example=V("number"),
                          count=Count(V("nearby"))), L(None)))
    valid = And(In(V("example"), OBSERVED), Eq(Count(before), Count(after)), Lte(Count(before), L(128)))
    requests = IndexedMap(shown, "example", "number", IfThenElse(valid, possible, L(None)))
    prompts = FilterList(requests, "question", Not(Eq(V("question"), L(None))))
    quiet = And(*(Eq(Count(A("request", key)), L(0)) for key in
                  ("predictions", "uncertain", "ambiguous", "contrasts", "exceptions")))
    eligible = Or(*(Eq(A("request", "status"), L(reason)) for reason in
                    ("unbound_output", "inconsistent_layout", "need_distinct_examples")),
                  And(Eq(A("request", "status"), L("supported")), Eq(A("request", "method"), L("recall"))))
    # Keep the search finite even when the observation stream is large.
    active = And(Not(FOCUSED), Gt(Count(shown), L(0)), Lte(Times(Count(shown), Count(rows)), L(8192)),
                 eligible, quiet)
    return IfThenElse(active, bind(
        ("practice", A("request", "lesson")), ("observed", known),
        Argmax(prompts, "q", get(V("q"), "count"))), L(None))


REVIEW = ["agent", "reviews_bindings", "review"]
SHARED = ("cases", "contexts", "groups", "reservations", "environments")
REVIEW_INPUT = (*SHARED, "trigger", "document", "ordinal")


def linked_library():
    return FilterList(N("agent", "practises_binding"), "practice",
                      And(OWNER, Eq(A("practice", "linked"), L(True)),
                          Eq(A("practice", "unit"), A("review", "unit"))))


def library_ready():
    # Let induction and replay finish first. A second lesson may dissent.
    tested = Exists(N("practice", "has_binding_pattern"), "pattern", And(CURRENT, Not(UNTESTED)))
    return Not(Exists(linked_library(), "practice", Not(tested)))


def find_links():
    matches = And(CURRENT, VERIFIED, Eq(A("pattern", "status"), L("supported")),
                  Not(Eq(linked_input("review"), L(None))))
    return Sort(FilterList(linked_library(), "practice",
                           Exists(N("practice", "has_binding_pattern"), "pattern", matches)))


def release_inputs(finished=None):
    # The review can discard its copy of the observations once the
    # search stops. Keep the original query and document metadata.
    def remaining(field):
        return Vec() if finished is None else IfThenElse(finished, Vec(), A("review", field))

    return [["set_attr", "review", field, T(remaining(field))] for field in SHARED]


def recall_rules():
    selected = A("review", "selected")
    finished = Not(Eq(A("review", "status"), L("pending")))
    yield {
        "name": "binding_find_links", "match": [REVIEW],
        "where": And(Eq(A("review", "owner"), V("agent")), Eq(A("review", "status"), L("recalling")),
                     library_ready()),
        "effects": [
            ["set_attr", "review", "selected", T(find_links())],
            ["set_attr", "review", "size", T(Count(selected))],
            ["set_attr", "review", "status", T(choose(
                (Eq(Count(selected), L(0)), L("no_matching_lesson")),
                (Gt(Count(selected), L(16)), L("too_many_linked_lessons")),
                default=L("pending")))],
            ["set_attr", "review", "outcome", T(IfThenElse(finished, L("needs_clarification"), L(None)))],
        ] + release_inputs(finished),
    }
    yield {
        "name": "binding_consider_link", "match": [REVIEW, PRACTICE],
        "where": And(OWNER, Eq(A("review", "owner"), V("agent")), Eq(A("review", "status"), L("pending")),
                     In(V("practice"), selected),
                     Not(Exists(N("review", "considers_binding"), "m", Eq(A("m", "lesson"), V("practice"))))),
        "effects": [
            ["add_node", "new", "BindingRequest", {
                "owner": T(V("agent")), "lesson": T(V("practice")), "status": "pending", "introduced": T(Vec()),
                **{field: T(A("review", field)) for field in REVIEW_INPUT}}],
            ["add_edge", "review", "considers_binding", "new", {}],
            ["add_edge", "practice", "binding_request", "new", {}],
        ],
    }


def agreement():
    # Each response reads the same observation. A nonmatch is silent.
    # Keep objections and their provenance, even against a majority.
    vote = at(A("member", "answers"), V("i"))
    position = Let("vote", vote,
                   record(lesson=A("member", "lesson"), decision=get(V("vote"), "status"),
                          output=get(V("vote"), "output")))
    claims = FilterList(MapList(V("members"), "member", position), "claim",
                        Not(Eq(get(V("claim"), "decision"), L("outside_pattern"))))
    statuses = MapSet(V("claims"), "claim", get(V("claim"), "decision"))
    outputs = MapSet(V("claims"), "claim", get(V("claim"), "output"))
    keep = SetT(L("unchanged"), L("preserved"), L("target_present"))
    safe = Not(Exists(V("statuses"), "state", Not(In(V("state"), keep))))
    accepted = And(Eq(V("statuses"), SetT(L("prediction"))), Eq(Count(V("outputs")), L(1)))
    decision = bind(
        ("claims", claims), ("statuses", statuses), ("outputs", outputs),
        choose((And(safe, Or(Eq(A("review", "ordinal"), L(None)), Eq(Count(V("statuses")), L(0)))), L(None)),
               (safe, record(index=V("i"), status=L("blocked"))),
               (accepted, record(index=V("i"), output=Pick(V("outputs")))),
               (Eq(V("statuses"), SetT(L("select_site"))), record(index=V("i"), status=L("select_site"))),
               default=record(index=V("i"), objections=V("claims"))))
    return Let("members", Sort(MapList(N("review", "considers_binding"), "member", V("member"))),
               IndexedMap(A("first", "cases"), "case", "i", decision))


def supported_review(*, recheck=False):
    members = N("review", "considers_binding")
    # No cross-document votes, expired lessons or partially populated
    # reviews. Recheck evidence in case a tick stopped between predictions.
    used = N("member", "used_binding_pattern")
    parents = InN("member", "binding_request")
    selected = A("review", "selected")
    lookup = Not(Eq(selected, L(None)))
    reference = IfThenElse(lookup, V("review"), V("first"))
    # A document review can already have archived its large observations
    # by the time the other changes in the batch are ready.
    keys = ("document", "trigger", "ordinal") if recheck else REVIEW_INPUT
    same = Let("reference", reference, And(*(Eq(A("member", k), A("reference", k)) for k in keys)))
    live = bind(
        ("practice", A("member", "lesson")),
        ("pattern", Pick(used)),
        And(OWNER, Eq(parents, SetT(V("practice"))), Eq(Count(used), L(1)),
            In(V("practice"), N("agent", "practises_binding")),
            In(V("pattern"), N("practice", "has_binding_pattern")),
            APPLICABLE, VERIFIED, Eq(A("member", "status"), L("supported")),
            Eq(A("pattern", "status"), L("supported")),
            Eq(Count(A("member", "answers")), Count(A("member", "cases"))),
            Eq(A("pattern", "unit"), A("review", "unit")), same))
    lessons = MapSet(members, "member", A("member", "lesson"))
    complete = And(Eq(Count(lessons), A("review", "size")),
                   Or(Not(lookup), And(library_ready(), Eq(find_links(), selected),
                                       Eq(lessons, MapSet(selected, "p", V("p"))))))
    return And(complete, Eq(Count(members), A("review", "size")),
               Let("first", Pick(members), Not(Exists(members, "member", Not(live)))))


def review_rule():
    members = N("review", "considers_binding")
    supported = supported_review()
    focused = FilterList(members, "member", Not(Eq(A("member", "grouping"), L(None))))
    groups = MapList(Sort(focused), "member",
                     record(lesson=A("member", "lesson"), selection=A("member", "grouping")))
    boundaries = {"type": "Fold", "source": members, "init": Vec(), "acc_name": "all_checks",
                  "var_name": "member", "body": concat(V("all_checks"), A("member", "boundaries"))}
    answers = A("review", "decisions")
    blocked = Not(Eq(A("review", "status"), L("supported")))
    conflicts = FilterList(answers, "entry", Not(Eq(get(V("entry"), "objections"), L(None))))
    edits = FilterList(answers, "entry", Not(Eq(get(V("entry"), "output"), L(None))))
    locations = FilterList(answers, "entry", Eq(get(V("entry"), "status"), L("select_site")))
    matches = FilterList(answers, "entry", Not(Eq(V("entry"), L(None))))
    return {
        "name": "binding_agree", "match": [REVIEW],
        "where": And(Eq(A("review", "owner"), V("agent")), Eq(A("review", "status"), L("pending")),
                     Eq(Count(members), A("review", "size")),
                     Not(Exists(members, "member", Eq(A("member", "outcome"), L(None))))),
        "effects": [
            ["set_attr", "review", "status", T(IfThenElse(supported, L("supported"), L("unsupported_review")))],
            ["set_attr", "review", "decisions", T(IfThenElse(blocked, Vec(), Let("first", Pick(members), agreement())))],
            ["set_attr", "review", "groupings", T(IfThenElse(blocked, Vec(), groups))],
            ["set_attr", "review", "boundaries", T(IfThenElse(blocked, Vec(), boundaries))],
            ["set_attr", "review", "predictions", T(edits)],
            ["set_attr", "review", "disputes", T(conflicts)],
            ["set_attr", "review", "locations", T(locations)],
            ["set_attr", "review", "matched_sites", T(IfThenElse(Eq(A("review", "ordinal"), L(None)),
                Vec(), MapList(matches, "entry", get(V("entry"), "index"))))],
            ["set_attr", "review", "decisions", T(Vec())],
            ["set_attr", "review", "outcome", T(choose(
                (Gt(Count(A("review", "predictions")), L(0)), L("preview")),
                (Or(blocked, Gt(Count(A("review", "disputes")), L(0)),
                    Gt(Count(A("review", "locations")), L(0))), L("needs_clarification")),
                default=L("no_change")))],
        ] + release_inputs(),
    }


def batch_rules():
    # Each change uses the existing recall and agreement path. Keep the
    # batch pending until all of those reviews have reached an outcome.
    review_set = N("batch", "checks_binding")
    ordinal = Count(review_set)
    changes = A("batch", "changes")
    match = [["agent", "submits_changes", "batch"]]
    waiting = And(Eq(A("batch", "owner"), V("agent")), Eq(A("batch", "status"), L("pending")))
    yield {
        "name": "binding_read_change", "match": match,
        "where": And(waiting, Gt(Count(changes), ordinal)),
        "effects": [
            ["add_node", "next", "BindingReview", {
                "method": "linked", "status": "recalling", "owner": T(V("agent")), "ordinal": T(ordinal),
                "trigger": T(at(changes, ordinal)),
                **{k: T(A("batch", k)) for k in (*SHARED, "unit", "document")}}],
            ["add_edge", "agent", "reviews_bindings", "next", {}],
            ["add_edge", "batch", "checks_binding", "next", {}],
        ],
    }
    # Every key must have one agreed destination. A preserved or
    # already-present row still counts against uniqueness.
    index = A("review", "ordinal")
    sites = A("review", "matched_sites")
    consistent = And(
        Eq(A("review", "owner"), V("agent")), In(V("review"), N("agent", "reviews_bindings")),
        Eq(InN("review", "checks_binding"), SetT(V("batch"))),
        Eq(A("review", "document"), A("batch", "document")), Eq(A("review", "unit"), A("batch", "unit")),
        Eq(A("review", "trigger"), at(changes, index)), supported_review(recheck=True))
    reason = choose(
        (Not(Eq(A("review", "status"), L("supported"))), A("review", "status")),
        (Not(consistent), L("stale_review")),
        (Eq(Count(sites), L(0)), L("no_destination")),
        (Gt(Count(sites), L(1)), L("multiple_destinations")),
        (Gt(Count(A("review", "locations")), L(0)), L("no_shared_key")),
        (Not(Eq(Count(A("review", "predictions")), L(1))), L("withheld")),
        default=L("ready"))
    ordered = Sort(MapList(review_set, "review", V("review")))
    links = MapList(ordered, "review", record(source=index, lessons=A("review", "selected"),
                                              sites=sites, reason=reason))
    prepared = A("batch", "links")
    unique = MapSet(prepared, "item", at(get(V("item"), "sites"), 0))
    sources = MapSet(prepared, "item", get(V("item"), "source"))
    selected = {"type": "Fold", "source": prepared, "init": SetT(), "var_name": "item", "acc_name": "used",
                "body": Union(V("used"), MapSet(get(V("item"), "lessons"), "lesson", V("lesson")))}
    ready = Eq(A("batch", "status"), L("supported"))
    yield {
        "name": "binding_require_keys", "match": match,
        "where": And(waiting, Eq(Count(changes), ordinal), Gt(ordinal, L(0)),
                     Not(Exists(review_set, "review", Eq(A("review", "outcome"), L(None))))),
        "effects": [
            ["set_attr", "batch", "links", T(links)],
            ["set_attr", "batch", "selected", T(Sort(MapList(selected, "lesson", V("lesson"))))],
            ["set_attr", "batch", "status", T(choose(
                (Or(Not(Eq(Count(sources), ordinal)),
                    Exists(prepared, "item", Not(Eq(get(V("item"), "reason"), L("ready"))))),
                 L("unresolved_changes")),
                (Not(Eq(Count(unique), ordinal)), L("overlapping_destinations")), default=L("supported")))],
            ["set_attr", "batch", "predictions", T(IfThenElse(ready,
                MapList(ordered, "review", at(A("review", "predictions"), 0)), Vec()))],
            ["set_attr", "batch", "outcome", T(IfThenElse(ready, L("preview"), L("needs_clarification")))],
        ] + [["set_attr", "batch", k, T(Vec())] for k in SHARED],
    }


def copy_sources(before, vocabulary):
    # Index each unspoken output field by its occurrences in the
    # unchanged input. Keep all possible origins, in particular ties.
    field = V("field")
    kind, value = at(field, 0), at(field, 1)
    # The reader supplies bare grammar kinds while choosing a view
    # and path-qualified kinds once that view becomes the lesson.
    # Compare the split text with Eq. Container membership does not
    # equate a split substring with an interned spelling in this runtime.
    terminal = at(reverse({"type": "Split", "text": kind, "sep": L("/")}), 0)
    role = V("copy_role")
    data = Let("copy_role", terminal, And(Not(Eq(role, L(""))), Not(Eq(role, value)),
                                           Not(Eq(role, L("gap"))), Not(Eq(role, L("relative_gap"))),
                                           Not(Eq(role, L("relative_tail")))))
    possible = And(data, Not(In(value, vocabulary)), Not(In(field, containers(get(V("delta"), "old")))))
    locations = IndexedMap(before, "source", "offset", IfThenElse(Eq(V("source"), field), V("offset"), L(None)))
    positions = FilterList(locations, "i", Not(Eq(V("i"), L(None))))
    return MapList(get(V("delta"), "new"), "field", IfThenElse(possible, positions, Vec()))


def instruction_option():
    # A question, never a prediction. Bind the unique words in a
    # demonstrated change and copy both untouched edges from the new
    # input. A varying width is allowed only before a fixed suffix
    # where nothing was removed. Ambiguous sites have no default.
    words, asked = A("ex", "instruction"), A("request", "instruction")
    before = A("ex", "before")
    owner = A("ex", "subject")
    changed = FilterList(IndexedMap(words, "w", "k", IfThenElse(
        Eq(at(asked, V("k")), V("w")), L(None), at(V("w"), 1))), "w", Not(Eq(V("w"), L(None))))
    named = And(Not(Eq(owner, L(None))), Eq(owner, A("ex", "result_subject")),
                In(at(owner, 1), values(words)))
    inputs = containers(values(before))
    available = IfThenElse(V("named"), Union(inputs, SetT(at(owner, 1))), inputs)
    introduced = containers(values(get(V("delta"), "new")))
    grounded = And(Gt(Count(words), Count(V("changed"))),
                   Covers(V("changed"), Union(V("available"), V("introduced"))),
                   Exists(V("changed"), "name", In(V("name"), V("available"))),
                   Exists(V("changed"), "name", And(In(V("name"), V("introduced")),
                                                     Not(In(V("name"), V("available"))))))

    def substitute_names(fields):
        cell = V("token")
        replacement = Vec(at(cell, 0), payload(asked, V("slot")))
        return MapList(fields, "token", Let("slot", word_for(at(cell, 1)),
                       IfThenElse(Eq(V("slot"), L(None)), cell, replacement)))

    index, case = V("case_index"), V("case")
    subject = at(A("request", "subjects"), index)
    context = at(A("request", "contexts"), index)
    groups = at(A("request", "groups"), index)
    expected = Vec(at(owner, 0), payload(asked, word_for(at(owner, 1))))
    names = IndexedMap(before, "token", "k", Or(
        Not(In(at(V("token"), 1), V("vocabulary"))),
        Eq(at(case, V("k")), at(V("aligned"), V("k")))))
    aligned = And(Eq(layout(case), layout(before)), Covers(containers(A("ex", "groups")), containers(groups)),
                  Eq(Slice(case, V("start"), V("stop")), Slice(V("aligned"), V("start"), V("stop"))))
    tail = get(V("delta"), "right")
    def last(fields, pos):
        return at(fields, Minus(pos, L(1)))

    insertion = And(Gt(Count(tail), L(0)), Gt(V("start"), L(0)), Gt(V("stop"), L(0)),
                    Eq(Slice(case, V("stop"), L(None)), tail),
                    Eq(at(at(case, 0), 0), at(at(before, 0), 0)),
                    Eq(last(case, V("stop")), last(V("aligned"), V("start"))),
                    Not(Exists(V("extra"), "entry", And(In(at(V("entry"), 1), V("changes")),
                                                          In(V("entry"), case)))))
    begin = IfThenElse(V("adding"), V("stop"), V("start"))
    # A question can carry a copied field only if its original
    # position has the same role on this input. Never transplant the
    # teacher's value when it could have come from two different places.
    # Measure from the right so an insertion can keep an identical
    # field at the same offset from its fixed closing sequence.
    position = Plus(at(V("positions"), 0), Minus(Count(case), Count(before)))
    copied = Let("pos", position, IfThenElse(Lte(L(0), V("pos")), at(case, V("pos")), L(None)))
    extra = ZipWith(V("extra"), V("origins"), "field", "positions",
                    IfThenElse(Eq(Count(V("positions")), L(0)), V("field"), copied))
    result = concat(concat(Slice(case, L(0), begin), V("replacement")), Slice(case, V("stop"), L(None)))
    original = IfThenElse(V("adding"), case, scope_fields(case, groups))
    result_fields = IfThenElse(V("adding"), V("output"), scope_fields(V("output"), A("ex", "result_groups")))
    valid = And(Not(Eq(V("output"), case)), Lte(Count(V("output")), L(128)),
                Eq(V("locals"), added_locals(reserved_at(index), original, result_fields, asked)))
    option = record(index=index, covers=Vec(index), trial=L(True), described=L(True),
                    instruction=asked, before=case, use=V("output"), groups=groups, context=context, subject=subject)
    fits = And(IfThenElse(V("adding"), insertion, aligned), Not(In(L(False), names)))
    safe = Or(Not(V("adding")), Eq(V("replacement"), V("extra")), aligned)
    propose = Let("output", result, IfThenElse(valid, option, L(None)))
    compare = Let("stop", Minus(Count(case), Count(tail)), IfThenElse(fits,
                  Let("replacement", extra, IfThenElse(safe, propose, L(None))), L(None)))
    suitable = And(addressed(index), Lte(Count(case), L(128)),
                   Or(Not(V("named")), Eq(subject, expected)),
                   Covers(containers(A("ex", "context")), containers(context)))
    proposals = IndexedMap(A("request", "cases"), "case", "case_index",
                           IfThenElse(suitable, compare, L(None)))
    changes = MapSet(V("changed"), "spelling", payload(asked, word_for(V("spelling"))))
    offer = bind(
        ("changes", changes), ("aligned", substitute_names(before)),
        ("start", Count(get(V("delta"), "left"))), ("adding", Eq(Count(get(V("delta"), "old")), L(0))),
        ("extra", substitute_names(get(V("delta"), "new"))),
        ("origins", copy_sources(before, V("vocabulary"))),
        IfThenElse(Exists(V("origins"), "places", Gt(Count(V("places")), L(1))), L(None),
                   Let("options", FilterList(proposals, "item", Not(Eq(V("item"), L(None)))),
                       IfThenElse(Eq(Count(V("options")), L(1)), at(V("options"), 0), L(None)))))
    ready = And(Eq(Count(words), Count(asked)), Eq(Count(words), Count(V("vocabulary"))),
                Eq(Count(asked), Count(containers(values(asked)))), Not(Eq(V("locals"), L(None))))
    return bind(
        ("ex", Pick(OBSERVED)), ("vocabulary", containers(values(words))),
        ("locals", example_locals(words)),
        IfThenElse(ready, bind(
            ("changed", containers(changed)), ("delta", residual()), ("named", named),
            ("available", available), ("introduced", introduced),
            IfThenElse(grounded, offer, L(None))), L(None)))


def may_ask_instruction():
    return And(INSTRUCTED, Eq(A("pattern", "status"), L("need_distinct_instructions")),
               Not(Eq(A("request", "instruction"), L(None))), Eq(Count(OBSERVED), L(1)),
               Eq(Count(KEPT), L(0)), Eq(Count(InN("request", "considers_binding")), L(0)),
               Lte(Count(A("request", "cases")), L(8192)), Not(Eq(A("request", "within"), L(True))))


def question_identity(name):
    return Vec(A(name, "owner"), A(name, "lesson"), A(name, "question"), A(name, "document"),
               N(name, "used_binding_pattern"), A(name, "question_reserved"), A(name, "within"))


def same_records():
    # Raw batches have no document digest and retain their full input.
    return Or(Not(Eq(A("request", "document"), L(None))), And(*(
        Eq(A("previous", key), A("request", key))
        for key in ("cases", "contexts", "groups", "subjects", "reservations", "environments"))))


def confirmed_instruction(q):
    # Reuse only a sealed question on this lesson, version, site and
    # instruction. For raw records there is no document digest, so
    # compare the complete original batch including competing sites.
    choice = A("request", "choice")
    receipt = A("request", "readback")
    use = And(Eq(choice, L("use")), Or(
        And(Eq(A("request", "document"), L(None)), Eq(receipt, L(None))),
        Eq(get(receipt, "fields"), get(q, "use"))))
    return And(may_ask_instruction(), Eq(A("previous", "status"), L("need_distinct_instructions")),
               Eq(get(q, "described"), L(True)), Eq(get(q, "trial"), L(True)),
               Eq(get(q, "instruction"), A("previous", "instruction")),
               Eq(get(q, "instruction"), A("request", "instruction")), same_records(),
               Eq(get(q, "subject"), at(A("request", "subjects"), get(q, "index"))),
               Or(use, Eq(choice, L("keep"))))


def accepts_answer():
    q = A("previous", "question")
    i = get(q, "index")
    used = N("previous", "used_binding_pattern")
    prior = N("request", "answers_binding")
    choice = A("request", "choice")
    inner = Not(Eq(get(q, "fragment"), L(None)))
    part = IfThenElse(inner, get(q, "fragment"), q)
    example = get(part, "before")
    recall_choice = And(Eq(get(part, "use"), learned("after")), Eq(example, learned("before")),
                        In(choice, SetT(L("use"), L("keep"))))
    moving = Eq(A("pattern", "method"), L("relocate"))
    approved_move = And(inner, Eq(get(q, "trial"), L(True)), same_records(),
                        Eq(get(part, "relocation"), learned("link")), recognized(learned("before")),
                        In(choice, SetT(L("use"), L("keep"))))
    binding_choice = And(Eq(get(q, "use"), L(None)), In(choice, SetT(L("carry"), L("fixed"), L("keep"))),
                         Or(Not(Eq(choice, L("fixed"))), functions.present(get(q, "fixed"))))
    trial = And(single_example(), Eq(A("previous", "status"), L("need_distinct_examples")),
                In(choice, SetT(L("use"), L("keep"))), Not(Eq(get(q, "use"), L(None))))
    word = And(Eq(get(q, "word"), L(True)), single_example(), binding_choice,
               Eq(A("previous", "status"), L("need_distinct_examples")))
    supported = And(Eq(A("pattern", "status"), L("supported")),
                    choose((moving, approved_move), (Eq(A("pattern", "method"), L("recall")), recall_choice),
                           default=binding_choice))
    fresh = And(Eq(get(q, "trial"), L(True)), Not(Eq(get(q, "new_context"), L(True))))
    checked = And(
        OWNER, CURRENT, VERIFIED, practice_scope.current(), practice_layout.current(), Eq(A("request", "owner"), V("agent")),
        Eq(A("request", "lesson"), V("practice")), Eq(Count(prior), L(1)), Eq(Count(used), L(1)),
        In(V("previous"), N("practice", "binding_request")),
        In(V("pattern"), N("practice", "has_binding_pattern")),
        Eq(A("previous", "lesson"), V("practice")),
        Eq(A("previous", "owner"), V("agent")), Not(Eq(q, L(None))),
        Eq(question_identity("previous"), A("previous", "question_proof")), practice_checks.same_parent(),
        Or(Not(effects.TESTING), And(fresh, Eq(choice, L("use")), Or(INSTRUCTED, trial),
                                      Eq(get(A("request", "document"), "targets"), L(None)))),
        Eq(A("previous", "document"), A("request", "document")),
        Eq(A("previous", "within"), A("request", "within")),
        Eq(inner, Eq(A("request", "within"), L(True))),
        Eq(at(A("request", "cases"), i), get(q, "before")),
        Eq(at(A("request", "contexts"), i), get(q, "context")),
        Eq(at(A("request", "groups"), i), get(q, "groups")),
        Eq(reserved_at(i), A("previous", "question_reserved")),
        IfThenElse(INSTRUCTED, confirmed_instruction(q), And(
            IfThenElse(Eq(get(q, "moved"), L(True)),
                       And(Eq(get(q, "trial"), L(True)),
                           Let("exchange", replaced_field(),
                               Eq(get(q, "use"), get(displaced_field(get(q, "before")), "use")))),
                       Or(moving, And(Eq(get(q, "part"), L(None)), recognized(example)),
                          And(Eq(get(q, "trial"), L(True)), Not(Eq(get(q, "part"), L(None)))))),
            Or(word, IfThenElse(fresh, trial, supported)))),
        Not(Exists(InN("previous", "answers_binding"), "reply", Eq(A("reply", "answered"), L(True)))))
    return bind(("previous", Pick(prior)), ("pattern", Pick(used)), checked)


def answer_rules():
    # Recheck on the tick that adds the observation. A stale answer
    # cannot revive a practice, even after a restart or an interruption.
    choice = A("request", "choice")
    pending = And(OWNER, Eq(A("request", "status"), L("answering")), Not(reviewing_sites()))
    match = [PRACTICE, ["practice", "binding_request", "request"]]
    yield {
        "name": "binding_refuse_answer", "match": match,
        "where": And(pending, Not(accepts_answer())),
        "effects": [
            ["set_attr", "request", "status", "stale_question"],
            ["set_attr", "request", "outcome", "needs_clarification"],
        ],
    }
    for keep, name, edge, kind in (
            (True, "binding_preserve_answer", "binding_keep", "BindingExclusion"),
            (False, "binding_teach_answer", "binding_example", "BindingExample")):
        def item(field):
            return Let("previous", Pick(N("request", "answers_binding")),
                       get(A("previous", "question"), field))

        def local(field, fallback=None):
            default = item(field) if fallback is None else fallback
            return IfThenElse(Eq(item("fragment"), L(None)), default, get(item("fragment"), field))

        # The address belongs to the selected observation. A set of
        # working files still presents only one choice to the teacher.
        path = request_path(item("index"))
        site = request_site(item("index"))
        observation = dict(
            owner=T(V("agent")), before=T(local("before")), context=T(item("context")),
            site=T(site))
        if not keep:
            related = Let("previous", Pick(N("request", "answers_binding")),
                          Let("pattern", Pick(N("previous", "used_binding_pattern")),
                              TRAINING))
            receipt = A("request", "readback")
            observation.update(
                instruction=T(item("instruction")), subject=T(item("subject")),
                separators=T(practice_layout.reading(item("index"))),
                value_kinds=T(at(get(A("request", "document"), "value_kinds"), item("index"))),
                result_subject=T(get(receipt, "subject")), result_reserved=T(get(receipt, "reserved")),
                alongside=T(related), reserved=T(reserved_at(item("index"))), part=T(item("part")),
                chain=T(get(item("fragment"), "relocation")),
                fixed_positions=T(IfThenElse(Eq(choice, L("fixed")), item("positions"), Vec())),
                after=T(choose((Eq(choice, L("use")), local("use")),
                               (Eq(choice, L("carry")), item("carry")), default=item("fixed"))),
                source=T(IfThenElse(Eq(path, L(None)), L(""), path)),
                groups=T(local("groups")), result_groups=T(IfThenElse(
                    And(INSTRUCTED, Not(Eq(receipt, L(None)))), get(receipt, "groups"), local("result_groups", Vec()))))
        yield {
            "name": name, "match": match,
            "where": And(pending, Eq(Eq(choice, L("keep")), L(keep)), accepts_answer()),
            "effects": [
                ["add_node", "label", kind, observation],
                ["add_edge", "practice", edge, "label", {}],
                ["set_attr", "request", "answer_scope",
                 T(IfThenElse(Or(And(Eq(choice, L("use")), Eq(item("trial"), L(True))),
                                 Eq(item("word"), L(True))),
                              MapSet(item("covers"), "i", V("i")), L(None)))],
                ["set_attr", "request", "answered", True],
                ["set_attr", "request", "answered_index", T(item("index"))],
                ["set_attr", "request", "approved_example", T(IfThenElse(effects.TESTING,
                    record(index=item("index"), output=item("use")), L(None)))],
                ["set_attr", "request", "status", "pending"],
            ],
        }


def added_locals(names, before, after, words):
    # Compare positions in the utterance. The names themselves may
    # be entirely different in another environment.
    def local(fields):
        return {"type": "Intersect", "a": containers(values(fields)), "b": V("names")}

    positions = IndexedMap(words, "word", "i", IfThenElse(
        In(at(V("word"), 1), V("added")), V("i"), L(None)))
    valid = And(Covers(V("old"), V("new")), Covers(V("added"), containers(values(words))))
    return bind(
        ("names", names), ("old", local(before)), ("new", local(after)),
        ("added", {"type": "Difference", "a": V("new"), "b": V("old")}),
        IfThenElse(valid, FilterList(positions, "i", Not(Eq(V("i"), L(None)))), L(None)))


def example_locals(words):
    before, after = A("ex", "before"), A("ex", "after")
    aligned = Or(Eq(Count(before), Count(after)), Eq(A("ex", "isolate"), L(True)))
    left = IfThenElse(aligned, scope_fields(before, A("ex", "groups")), before)
    right = IfThenElse(aligned, scope_fields(after, A("ex", "result_groups")), after)
    return added_locals(A("ex", "reserved"), left, right, words)


def instructed_bindings(reserved, output, words=None, roles=None):
    # Only a varying word with a proven output role can authorise
    # introducing a local reference. Removing one is never implicit.
    if words is None:
        words, roles = A("request", "instruction"), A("request", "word_roles")
    named = Exists(roles, "role",
                   And(Eq(get(V("role"), "index"), V("i")), Gt(Count(get(V("role"), "outputs")), L(0))))
    return And(Not(Eq(learned("local_words"), L(None))),
               Not(Exists(learned("local_words"), "i", Not(named))),
               Eq(learned("local_words"), added_locals(reserved, instruction_fields(V("case"), "groups"),
                                                       instruction_fields(output, "result_groups"), words)))


def missing_binding(reserved, output):
    # Only say what is missing when providing that one name, without
    # changing anything else, resolves the observed binding conflict.
    needed = MapSet(learned("local_words"), "i", payload(A("request", "instruction"), V("i")))
    absent = {"type": "Difference", "a": needed, "b": reserved}
    supplied = Union(reserved, V("absent"))
    subject = at(A("request", "subjects"), V("case_index"))
    resolved = And(Eq(Count(V("absent")), L(1)), instructed_bindings(supplied, output))
    return Let("absent", absent, IfThenElse(
        resolved, record(value=Pick(V("absent")), subject=subject), L(None)))


def word_for(value):
    indexes = IndexedMap(A("ex", "instruction"), "word", "pos",
                         IfThenElse(Eq(at(V("word"), 1), value), V("pos"), L(None)))
    found = FilterList(indexes, "pos", Not(Eq(V("pos"), L(None))))
    return Let("positions", found, IfThenElse(Eq(Count(V("positions")), L(1)), at(V("positions"), 0), L(None)))


def enclosing_word():
    # A word may name the enclosing record without ever appearing in
    # the field being edited. Require that correspondence to vary too.
    subject = A("ex", "subject")
    entry = record(kind=at(subject, 0), index=word_for(at(subject, 1)))
    valid = And(Not(Eq(subject, L(None))), Eq(subject, A("ex", "result_subject")))
    seen = MapSet(EXAMPLES, "ex", IfThenElse(valid, entry, L(None)))
    shared = And(Gt(Count(MapSet(EXAMPLES, "ex", subject)), L(1)), Eq(Count(V("seen")), L(1)),
                 Not(Eq(get(Pick(V("seen")), "index"), L(None))))
    ordinary = Let("seen", seen, IfThenElse(shared, Pick(V("seen")), L(None)))
    return practice_units.declaration_word(EXAMPLES, ordinary)


def replacement_names(names, old, new):
    return Union({"type": "Difference", "a": names, "b": SetT(old)}, SetT(new))


def name_change():
    # Here an observed field names the record itself. A word may
    # replace it only when the same exchange of names was observed
    # in the surrounding environment in every demonstration.
    before, after = A("ex", "before"), A("ex", "after")
    old, new = payload(before, 0), payload(after, 0)
    names, result = A("ex", "reserved"), A("ex", "result_reserved")
    owner = A("ex", "subject")
    kind = at(owner, 0)
    valid = And(Eq(Count(before), L(1)), Eq(layout(before), layout(after)), Not(Eq(old, new)),
                Not(Eq(owner, L(None))), Eq(at(owner, 1), old), Eq(A("ex", "result_subject"), Vec(kind, new)),
                In(old, names), Not(In(new, names)), Eq(result, replacement_names(names, old, new)))
    evidence = record(kind=kind, old=word_for(old), new=word_for(new))
    choices = MapSet(EXAMPLES, "ex", IfThenElse(valid, evidence, L(None)))
    unique = And(Eq(Count(V("choices")), L(1)), Not(In(L(None), V("choices"))),
                 Gt(Count(MapSet(EXAMPLES, "ex", old)), L(1)), Gt(Count(MapSet(EXAMPLES, "ex", new)), L(1)),
                 Not(Eq(get(V("change"), "old"), L(None))), Not(Eq(get(V("change"), "new"), L(None))))
    return bind(("choices", choices), ("change", Pick(V("choices"))), IfThenElse(unique, V("change"), L(None)))


def name_question(reserved, output):
    # A declaration is not sufficient evidence for changing a caller.
    # Check the literal spellings across all supplied inputs as well
    # as the local names. Deliberately count comments and strings too.
    effect = learned("rename")
    words = A("request", "instruction")
    old, new = payload(words, get(effect, "old")), payload(words, get(effect, "new"))
    kind = get(effect, "kind")
    subject = at(A("request", "subjects"), V("case_index"))
    valid = And(Eq(subject, Vec(kind, old)), Eq(payload(V("case"), 0), old), Eq(payload(output, 0), new),
                In(old, reserved), Not(In(new, reserved)),
                practice_local_names.visible_occurrences(get(effect, "old"), get(effect, "new"), L(1)))
    expected = record(subject=Vec(kind, new), reserved=replacement_names(reserved, old, new))
    review = record(status=L("select_site"), proposal=V("proposal"), rename=expected)
    return IfThenElse(valid, review, record(status=L("uncertain_exception"), reasons=L("name_in_use")))


def introduced_binding():
    # Each lesson must agree on the word that becomes available.
    before, after = A("ex", "reserved"), A("ex", "result_reserved")
    extra = {"type": "Difference", "a": after, "b": before}
    stable = And(Not(Eq(after, L(None))), Covers(before, after), Eq(Count(extra), L(1)))
    slots = MapSet(EXAMPLES, "ex", IfThenElse(stable, word_for(Pick(extra)), L(None)))
    effect = record(kind=get(V("enclosing"), "kind"), subject=get(V("enclosing"), "index"), result=Pick(V("slots")))
    valid = And(Not(Eq(V("enclosing"), L(None))), Eq(Count(V("slots")), L(1)), Not(In(L(None), V("slots"))))
    return Let("slots", slots, IfThenElse(valid, effect, L(None)))


def named_prefix():
    # A different spelling may be the same word position. Use those
    # references only to locate the opening part shared by the examples.
    # The ordinary correspondence learner then sees the actual values.
    field = V("field")
    word = Eq(at(field, 1), at(V("word"), 1))
    slots = FilterList(IndexedMap(A("ex", "instruction"), "word", "i",
                                 IfThenElse(word, V("i"), L(None))), "i", Not(Eq(V("i"), L(None))))
    marked = Let("slots", slots, IfThenElse(Eq(Count(V("slots")), L(0)), field,
                                              Vec(at(field, 0), V("slots"))))
    return Count(common_prefix(MapList(EXAMPLES, "ex", MapList(A("ex", "before"), "field", marked))))


def unique_kinds():
    # A fresh key can distinguish a new entry from a duplicate. A
    # column in which values already repeat cannot justify that test.
    kinds = containers(layout(get(Pick(V("deltas")), "new")))
    same = FilterList(A("ex", "after"), "field", Eq(at(V("field"), 0), V("kind")))
    repeats = Let("same", same, Gt(Count(V("same")), Count(containers(V("same")))))
    return FilterList(kinds, "kind", Not(Exists(EXAMPLES, "ex", repeats)))


def singular_markers(fields, groups, stop):
    # Inside a varying stretch, a named cell can keep its role and
    # value while moving to an entirely different offset. Ignore
    # repeated cells and ranges spanning multiple fields.
    start, end = at(V("part"), 0), at(V("part"), 1)
    atomic = FilterList(groups, "part", And(Eq(end, Plus(start, L(1))), Lte(end, stop)))
    cells = MapList(atomic, "part", Vec(at(V("part"), 2), at(fields, start)))
    occurs = FilterList(V("cells"), "other", Eq(V("other"), V("cell")))
    return Let("cells", cells, containers(FilterList(V("cells"), "cell", Eq(Count(occurs), L(1)))))


def instruction_insertion():
    # For a pure insertion the shared end supplies an exact offset
    # from the right edge. The old sequence is never reconstructed.
    def aligned(key):
        return Eq(Count(MapSet(V("deltas"), "d", layout(get(V("d"), key)))), L(1))

    inserted = And(Eq(Count(get(V("d"), "old")), L(0)), Gt(Count(get(V("d"), "new")), L(0)))
    suffix = at(PAntiUnifyWitness(MapList(V("deltas"), "d", get(V("d"), "right"))), 0)
    fits = And(Gt(V("head"), L(0)),
               Not(Exists(V("deltas"), "d", Lte(Count(get(V("d"), "left")), Plus(V("head"), Count(V("near")))))))
    before = A("ex", "before")
    stop = Minus(Count(before), Count(V("tail")))
    common = AntiUnify(MapList(EXAMPLES, "ex", singular_markers(before, A("ex", "groups"), stop)))
    result = record(head=V("head"), near=V("near"), tail=V("tail"), unique=unique_kinds(), markers=common)
    shape = bind(("head", named_prefix()), ("near", reverse(shared_boundary("left"))),
                 ("tail", suffix), IfThenElse(fits, result, L(None)))
    valid = And(Not(Exists(V("deltas"), "d", Not(inserted))), aligned("new"), aligned("right"),
                Gt(Count(MapSet(V("deltas"), "d", Count(get(V("d"), "left")))), L(1)),
                Gt(Count(shared_boundary("right")), L(0)))
    return Let("deltas", MapList(EXAMPLES, "ex", residual()), IfThenElse(valid, shape, L(None)))


def opening(fields, span):
    return IfThenElse(Eq(span, L(None)), fields, Slice(fields, L(0), get(span, "head")))


def insertion_point(fields, span):
    return Minus(Count(fields), Count(get(span, "tail")))


def demonstrated_instruction():
    # Project an ordinary record pair or an aligned opening and the
    # observed addition onto the same induction and replay rules.
    before, after, span = A("ex", "before"), A("ex", "after"), V("span")

    def inside(key, start, stop):
        contained = And(Lte(start, at(V("part"), 0)), Lte(at(V("part"), 1), stop))
        return containers(shifted_groups(FilterList(A("ex", key), "part", contained), Minus(L(0), start)))

    prepared = record(before=concat(A("ex", "instruction"), V("initial")),
                      after=Slice(after, V("start"), V("stop")),
                      groups=inside("groups", L(0), Count(V("initial"))),
                      result_groups=inside("result_groups", V("start"), V("stop")))
    return bind(("initial", opening(before, span)),
                ("start", IfThenElse(Eq(span, L(None)), L(0), insertion_point(before, span))),
                ("stop", IfThenElse(Eq(span, L(None)), Count(after), insertion_point(after, span))), prepared)


def instruction_relation():
    words = A("ex", "instruction")
    count = MapSet(EXAMPLES, "ex", Count(words))
    bad = Or(Eq(Count(words), L(0)), Not(Eq(A("ex", "follow"), L(None))),
             Gt(Count(A("ex", "before")), L(128)), Gt(Count(A("ex", "after")), L(128)))
    masks = MapSet(EXAMPLES, "ex", example_locals(words))

    def shared(key):
        return AntiUnify(MapList(EXAMPLES, "ex", get(V("ex"), key)))

    fit = bind(("scope", shared_containers()), ("length", Pick(V("lengths"))),
               ("masks", masks), ("local_words", IfThenElse(Eq(Count(V("masks")), L(1)), Pick(V("masks")), L(None))),
               ("enclosing", enclosing_word()), ("effect", introduced_binding()), ("rename", name_change()),
               ("exchange", practice_local_names.learn(EXAMPLES, payload, scope_fields)),
               ("training", MapList(EXAMPLES, "ex", demonstrated_instruction())),
               ("groups", shared("groups")), ("result_groups", shared("result_groups")), induce(instructed=True))

    def failed(reason):
        return record(method=L("instruction"), reason=L(reason))

    align = bind(
        ("fixed", And(uniform("before"), uniform("after"))),
        ("span", IfThenElse(V("fixed"), L(None), instruction_insertion())),
        IfThenElse(Or(V("fixed"), Not(Eq(V("span"), L(None)))), fit, failed("inconsistent_layout")))
    classify = choose(
        (Or(Gt(Count(EXAMPLES), L(64)), Exists(EXAMPLES, "ex", bad)), failed("unsupported_instruction")),
        (Lte(Count(MapSet(EXAMPLES, "ex", words)), L(1)), failed("need_distinct_instructions")),
        (Not(Eq(Count(V("lengths")), L(1))), failed("inconsistent_layout")),
        default=align)
    # A flat template cannot justify editing a second definition.
    # Even if every teaching pair has equal width, prefer a replay
    # that accounts for both definitions and the binding between them.
    projected = practice_forwarding.acquire(EXAMPLES, V("lengths"), constant, shared_containers(),
                                           lambda name: practice_completion.plain_word(name, characters),
                                           shifted_groups)
    reason = get(V("initial_fit"), "reason")
    nested = Exists(EXAMPLES, "ex", functions.present(A("ex", "child_scopes")))
    try_pair = Or(nested, In(reason, Vec(L("unsupported_instruction"), L("inconsistent_layout"))))
    use = Let("projection", projected,
              IfThenElse(functions.present(V("projection")), V("projection"), V("initial_fit")))
    return bind(("lengths", count), ("initial_fit", classify), IfThenElse(try_pair, use, V("initial_fit")))


def instruction_roles():
    # Report the positions justified by all demonstrations. Record
    # indices start at zero on each side, independent of phrase length.
    width = learned("length")
    index = V("i")
    source = And(Lte(width, V("j")), Exists(learned("aliases"), "group",
                 And(In(index, V("group")), In(V("j"), V("group")))))
    inputs = IndexedMap(learned("before"), "f", "j", IfThenElse(source, Minus(V("j"), width), L(None)))
    outputs = IndexedMap(learned("routes"), "route", "j", IfThenElse(In(index, V("route")), V("j"), L(None)))

    def present(seq):
        return FilterList(seq, "pos", Not(Eq(V("pos"), L(None))))

    scope = learned("enclosing")
    plain = record(index=index, inputs=V("inputs"), outputs=V("outputs"))
    named = record(index=index, inputs=V("inputs"), outputs=V("outputs"), subject=get(scope, "kind"))
    from_scope = And(Eq(index, get(scope, "index")), Eq(Count(V("inputs")), L(0)))
    role = bind(("inputs", present(inputs)), ("outputs", present(outputs)), IfThenElse(from_scope, named, plain))
    fixed = present(IndexedMap(Slice(learned("before"), L(0), width), "word", "i",
                               IfThenElse(constant(V("word")), L(None), role)))
    position = dict(index=learned("slot"), inputs=Vec(), outputs=Vec())
    parameter = functions.present(get(learned("forwarding"), "parameter"))
    carried = IfThenElse(parameter, record(**position, parameter=L(True)), record(**position, forwarding=L(True)))
    return IfThenElse(functions.present(learned("forwarding")), Vec(carried), fixed)


def fits_insertion(fields, groups):
    span = learned("span")
    tail, near = get(span, "tail"), get(span, "near")
    at_end = Slice(fields, V("stop"), L(None))
    matches = And(Gt(V("stop"), Plus(get(span, "head"), Count(near))),
                  Eq(Slice(fields, Minus(V("stop"), Count(near)), V("stop")), near),
                  Covers(tail, at_end),
                  Covers(get(span, "markers"), singular_markers(fields, groups, V("stop"))))
    return Or(Eq(span, L(None)), And(Lte(Count(fields), L(256)), Let("stop", insertion_point(fields, span), matches)))


def instructed_result(fields):
    # The same reconstruction checks the demonstrations and the new
    # case. At least one changing value must serve as a fresh key.
    span, extra = learned("span"), V("extra")
    variable = Gt(Count(at(learned("routes"), V("i"))), L(0))
    # A named, one-field marker that occurs only once in every
    # demonstrated result is evidence against appending it twice.
    # Anonymous punctuation alone cannot establish a new entry.
    standalone = Exists(learned("result_groups"), "part", And(
        Eq(at(V("part"), 0), V("i")), Eq(at(V("part"), 1), Plus(V("i"), L(1)))))
    distinct = In(at(V("cell"), 0), get(span, "unique"))
    key = And(variable, distinct)
    fresh = IndexedMap(extra, "cell", "i", choose(
        (key, Not(In(V("cell"), fields))),
        (And(distinct, standalone, In(V("cell"), fields)), L(False)), default=L(None)))
    supported = And(In(L(True), V("fresh")), Not(In(L(False), V("fresh"))))
    inserted = concat(concat(Slice(fields, L(0), V("stop")), extra), Slice(fields, V("stop"), L(None)))
    growth = bind(("fresh", fresh), ("stop", insertion_point(fields, span)),
                  IfThenElse(supported, inserted, L(None)))
    return Let("extra", render(V("combined"), across_kinds=True), IfThenElse(Eq(span, L(None)), extra, growth))


def instruction_replay():
    words = A("ex", "instruction")
    conflict = Exists(EXAMPLES, "ex", Exists(EXAMPLES, "other", And(
        Eq(words, A("other", "instruction")), Eq(A("ex", "before"), A("other", "before")),
        Not(Eq(A("ex", "after"), A("other", "after"))))))
    before = A("ex", "before")
    test = bind(("combined", concat(words, opening(before, learned("span")))),
                ("output", instructed_result(before)),
                And(fits_insertion(before, A("ex", "groups")), Not(Eq(V("output"), L(None))),
                    same_fields(V("output"), A("ex", "after"))))
    unused = And(Eq(Count(get(V("role"), "inputs")), L(0)), Eq(Count(get(V("role"), "outputs")), L(0)),
                 Eq(get(V("role"), "subject"), L(None)))
    # Do not drop an arbitrary observed variable. It must be named in
    # the request or copied into the result, possibly to another role.
    width = learned("length")
    explained = Or(Exists(learned("routes"), "route", In(V("i"), V("route"))),
                   Exists(V("roles"), "role", In(Minus(V("i"), width), get(V("role"), "inputs"))))
    lost = IndexedMap(learned("before"), "field", "i",
                      And(Lte(width, V("i")), Not(constant(V("field"))), Not(explained)))
    verify = choose(
        (Eq(Count(V("roles")), width), L("need_instruction_context")),
        (Exists(V("roles"), "role", unused), L("unexplained_word")),
        (In(L(True), lost), L("unexplained_field")),
        (Exists(EXAMPLES, "ex", Not(test)), L("replay_failed")),
        default=L("supported"))
    return choose(
        (conflict, L("contradictory_examples")),
        (Not(Eq(learned("reason"), L(None))), learned("reason")),
        # Acquisition reconstructed every example, including the groups.
        (functions.present(learned("forwarding")), L("supported")),
        (unbound(A("pattern", "relation")), L("unbound_output")),
        default=Let("roles", instruction_roles(), verify))


def understands(words):
    phrase = Slice(learned("before"), L(0), learned("length"))
    indices = FilterList(V("group"), "i", Gt(learned("length"), V("i")))
    different = Gt(Count(MapSet(indices, "i", at(words, V("i")))), L(1))
    return And(Eq(Count(words), learned("length")), Covers(phrase, words),
               Not(Exists(learned("aliases"), "group", different)))


def instruction_fits(groups, subject, *, declarations=False):
    fields, enclosing = V("combined"), learned("enclosing")
    expected = Vec(get(enclosing, "kind"), payload(fields, get(enclosing, "index")))
    match = Eq(subject, expected)
    if declarations:
        match = practice_units.declaration_match(enclosing, expected, V("case_index"), match)
    addressed = Or(Eq(enclosing, L(None)), match)
    return And(addressed, recognized(fields), Covers(values(learned("before")), values(fields)),
               Covers(learned("groups"), containers(groups)), Eq(Count(disagreements(values(fields))), L(0)),
               fits_insertion(V("case"), groups))


def instruction_prediction():
    outside = record(status=L("outside_pattern"))
    span, case = learned("span"), V("case")
    aligned = instruction_fits(at(A("request", "groups"), V("case_index")),
                               at(A("request", "subjects"), V("case_index")), declarations=True)
    point = insertion_point(case, span)
    detail = IfThenElse(Eq(span, L(None)), L(None),
                        record(start=point, end=Plus(point, Count(learned("after")))))
    required = IfThenElse(Eq(span, L(None)), learned("result_groups"),
                          shifted_groups(learned("result_groups"), point))
    proposed = Let("output", instructed_result(case), choose(
        (Eq(V("output"), L(None)), record(status=L("target_present"))),
        (same_fields(V("output"), case), record(status=L("unchanged"))),
        default=within_scope(V("output"), review=True, result_groups=required, insertion=detail)))
    return Let("combined", concat(A("request", "instruction"), opening(case, span)),
               IfThenElse(aligned, proposed, outside))


def possible_location(answer):
    # Keep the single proposal available for a checked question. The
    # placement rule still has to establish scope before requesting a test.
    eligible = And(Eq(A("request", "testing"), L(True)), Eq(get(answer, "rename"), L(None)))
    return IfThenElse(eligible, record(status=L("select_site"), proposal=answer, possible=L(True)),
                      record(status=L("select_site")))


def possible_results():
    # A unique remaining source need not be the desired occurrence.
    # The proposed record may already exist, or the same destination
    # may have been supplied in a different enclosing record. Preserve
    # the other answer fields when asking whether to proceed.
    predicted = get(V("a"), "output")
    identical = same_fields(V("peer"), V("proposal"))
    subject = at(A("request", "subjects"), V("source"))
    other = at(A("request", "subjects"), V("j"))
    elsewhere = Or(Not(Eq(other, subject)), Not(Eq(request_path(V("j")), request_path(V("source")))))
    outputs = get(V("role"), "outputs")
    destination = And(Eq(Count(get(V("role"), "inputs")), L(0)), Gt(Count(outputs), L(0)))
    named = FilterList(A("request", "word_roles"), "role", destination)
    disagrees = Exists(V("names"), "role", Exists(outputs, "pos",
                        Not(Eq(at(V("peer"), V("pos")), at(V("proposal"), V("pos"))))))
    scope = learned("enclosing")
    expected = Vec(get(scope, "kind"), payload(A("request", "instruction"), get(scope, "index")))
    named_scope = Eq(get(scope, "declaration"), L(True))
    here = practice_units.declaration_match(scope, expected, V("j"), L(True))
    matches = And(Or(named_scope, elsewhere), Gt(Count(V("names")), L(0)), Covers(learned("after"), V("peer")),
                  Covers(learned("result_groups"), containers(at(A("request", "groups"), V("j")))),
                  Not(disagrees))
    conflict = And(Not(Eq(V("source"), V("j"))), Eq(Count(V("proposal")), Count(V("peer"))),
                   here, Or(identical, matches))
    peers = IndexedMap(A("request", "cases"), "peer", "j", IfThenElse(conflict, V("j"), L(None)))
    found = bind(("source", at(V("sites"), 0)), ("a", at(A("request", "answers"), V("source"))),
                 ("proposal", predicted), ("names", named),
                 FilterList(peers, "j", Not(Eq(V("j"), L(None)))))
    sites = MapList(messages("prediction", "status"), "m", get(V("m"), "index"))
    eligible = And(Eq(get(A("request", "document"), "targets"), L(None)),
                   Eq(A("request", "answer_scope"), L(None)), Eq(learned("span"), L(None)),
                   Or(Eq(scope, L(None)), named_scope))
    return IfThenElse(eligible, Let("sites", sites,
                      IfThenElse(Eq(Count(V("sites")), L(1)), found, Vec())), Vec())


def overlapping_predictions():
    # Readings are in source order. If two requested ranges overlap,
    # at least one consecutive pair overlaps. Byte offsets are local
    # to one file. The text adapter also checks for overlap on output.
    extents = get(A("request", "document"), "extents")
    prediction = Eq(get(V("a"), "status"), L("prediction"))
    span = Vec(request_path(V("j")), at(extents, V("j")))
    entries = IndexedMap(V("candidates"), "a", "j", IfThenElse(prediction, span, L(None)))
    selected = FilterList(entries, "item", Not(Eq(V("item"), L(None))))
    first, second = V("earlier"), V("later")
    intersects = And(Eq(at(first, 0), at(second, 0)), Gt(at(at(first, 1), 1), at(at(second, 1), 0)))
    checks = ZipWith(V("spans"), Slice(V("spans"), L(1), L(None)), "earlier", "later", intersects)
    return And(Not(Eq(extents, L(None))), Let("spans", selected, In(L(True), checks)))


def reviewing_sites():
    prior = Pick(N("request", "answers_binding"))
    scope = get(A("previous", "question"), "site_sets")
    return And(Eq(A("request", "status"), L("answering")),
               Let("previous", prior, Not(Eq(scope, L(None)))))


def site_options():
    # Offer sets of compatible proposals, preserving their original
    # order. A set may describe a whole file, an enclosing record or
    # a grammatical role. Collapse identical choices across these views.
    doc, answers = A("request", "document"), A("request", "answers")
    sites = MapList(messages("select_site", "status"), "m", get(V("m"), "index"))
    indexes = V("indexes")

    def holder(i):
        return Vec(request_path(i), at(get(doc, "origins"), i), at(A("request", "subjects"), i))

    def related(key):
        members = FilterList(indexes, "other", Eq(key(V("i")), key(V("other"))))
        return MapSet(indexes, "i", members)

    groups = Union(related(request_path), Union(related(holder),
                   related(lambda i: at(A("request", "contexts"), i))))
    # Two units can have identical local context and different heads.
    # Let the teacher address just those starting with the same field.
    heads = related(lambda i: at(at(A("request", "cases"), i), 0))
    groups = Union(groups, IfThenElse(local_review(), heads, SetT()))
    proper = And(Gt(Count(V("group")), L(1)), Not(Eq(V("group"), indexes)))
    distinct = Sort(MapList(FilterList(groups, "group", proper), "group", V("group")))
    code = StringConcat(L("group-"), ToJsonString(Plus(V("number"), L(1))))
    choices = IndexedMap(concat(Vec(indexes), distinct), "group", "number",
                         record(choice=code, covers=V("group")))
    i = V("i")
    item = record(index=i, before=at(A("request", "cases"), i),
                  subject=at(A("request", "subjects"), i), context=at(A("request", "contexts"), i),
                  groups=at(A("request", "groups"), i), reserved=reserved_at(i),
                  proposal=get(at(answers, i), "proposal"))
    # Expose only what stayed fixed, including the observed separators.
    sides = V("sides")
    middle = concat(concat(at(sides, 1), learned("before")), at(sides, 2))
    cue = Let("sides", local_evidence(), IfThenElse(functions.present(sides),
              Vec(at(sides, 0), middle, at(sides, 3)), L(None)))
    question = record(described=INSTRUCTED, instruction=A("request", "instruction"), index=at(indexes, 0), cue=cue,
                      can_omit=Gt(Count(indexes), L(1)), site_items=MapList(indexes, "i", item), site_sets=choices)
    first = at(indexes, 0)
    selected = at(answers, first)
    effect = get(selected, "rename")
    rename = And(Eq(Count(indexes), L(1)), Not(Eq(effect, L(None))))
    option = record(described=L(True), instruction=A("request", "instruction"), index=first,
                    use=get(get(selected, "proposal"), "output"), rename=effect,
                    site_items=MapList(indexes, "i", item), site_sets=Vec(record(choice=L("use"), covers=indexes)))
    clear = And(Lte(Count(indexes), L(64)), Not(Eq(A("request", "overlap"), L(True))),
                Eq(A("request", "answer_scope"), L(None)),
                Not(Exists(answers, "a", In(get(V("a"), "status"),
                    SetT(L("uncertain_scope"), L("uncertain_exception"), L("prediction"))))))
    eligible = IfThenElse(local_review(), And(Gt(Count(indexes), L(0)),
        Not(Exists(answers, "a", Eq(get(V("a"), "status"), L("multiple_sites"))))), Gt(Count(indexes), L(1)))
    several = And(eligible, Eq(get(doc, "targets"), L(None)),
                  Eq(learned("rename"), L(None)), Eq(learned("exchange"), L(None)))
    uncertain = MapList(messages("uncertain_scope", "status"), "m", get(V("m"), "index"))
    review = Let("indexes", uncertain, practice_units.context_review(
        indexes, item, lambda text: practice_completion.plain_word(text, characters)))
    groups = IfThenElse(clear, choose((rename, option), (several, question), default=L(None)), L(None))
    return Let("indexes", sites, IfThenElse(And(INSTRUCTED, Eq(Count(indexes), L(0))), review, groups))


def approved_sites():
    # Only an exact replay of the old question can supply the selected
    # proposals. A reply never creates an example or changes the lesson.
    prior = N("request", "answers_binding")
    q = A("request", "option")
    choices = FilterList(get(q, "site_sets"), "pick", Eq(get(V("pick"), "choice"), A("request", "choice")))
    effect, receipt = get(q, "rename"), A("request", "readback")
    verified = Or(Eq(effect, L(None)), And(Eq(get(q, "use"), get(receipt, "fields")),
                  Eq(get(effect, "subject"), get(receipt, "subject")),
                  Or(Eq(get(effect, "groups"), L(None)), Eq(get(effect, "groups"), get(receipt, "groups"))),
                  Eq(get(effect, "reserved"), get(receipt, "reserved"))))
    valid = And(Or(INSTRUCTED, local_review()), VERIFIED, Eq(A("request", "status"), L("supported")),
                Eq(A("request", "owner"), V("agent")), Eq(A("request", "lesson"), V("practice")),
                Eq(Count(prior), L(1)), In(V("previous"), N("practice", "binding_request")),
                Eq(A("previous", "owner"), V("agent")), Eq(A("previous", "lesson"), V("practice")),
                Eq(A("previous", "status"), L("supported")),
                Eq(A("previous", "outcome"), L("needs_clarification")),
                Eq(N("previous", "used_binding_pattern"), SetT(V("pattern"))),
                Eq(question_identity("previous"), A("previous", "question_proof")),
                Eq(A("previous", "document"), A("request", "document")), same_records(),
                Eq(A("previous", "instruction"), A("request", "instruction")),
                Not(Eq(q, L(None))), Eq(A("previous", "question"), q), verified,
                Not(Exists(InN("previous", "answers_binding"), "other", Eq(A("other", "answered"), L(True)))))
    # The reviewer may narrow one displayed group. An omission is not
    # an example, a learned exception, or permission for a different site.
    skipped, group = A("request", "omit"), V("covered")
    subset = FilterList(group, "i", Not(In(V("i"), skipped)))
    inside = And(get(q, "can_omit"), Eq(effect, L(None)), Gt(Count(group), Count(skipped)),
                 Eq(Count(skipped), Count(MapSet(skipped, "i", V("i")))),
                 Not(Exists(skipped, "i", Not(In(V("i"), group)))))
    answer = Let("covered", get(at(V("selection"), 0), "covers"),
                 IfThenElse(functions.present(skipped), IfThenElse(inside, subset, Vec()), group))
    confirmed = Let("selection", choices, IfThenElse(Eq(Count(V("selection")), L(1)), answer, Vec()))
    return Let("previous", Pick(prior), IfThenElse(valid, confirmed, Vec()))


def instruction_sites():
    # A phrase identifies an operation. Require a site when no word
    # identifies an input, or when several locations still fit.
    answers = V("candidates")
    candidate = Eq(get(V("a"), "status"), L("prediction"))
    repeated = Gt(Count(FilterList(answers, "a", candidate)), L(1))
    specific = Or(Not(Eq(learned("enclosing"), L(None))),
                  Exists(A("request", "word_roles"), "role", Gt(Count(get(V("role"), "inputs")), L(0))))
    # Naming a body leaves open which occurrence should change.
    # A second compatible use in an unfamiliar context still
    # requires the instructor to decide.
    named = Eq(get(learned("enclosing"), "declaration"), L(True))
    uncertain = Exists(answers, "a", In(get(V("a"), "status"), SetT(
        L("uncertain_scope"), L("new_context"), L("uncertain_exception"))))
    narrow = And(Eq(get(A("request", "document"), "targets"), L(None)),
                 Or(repeated, Not(specific), practice_units.indirect_scope(learned("enclosing")),
                    And(named, uncertain)))
    def ask(**properties):
        return IfThenElse(Eq(A("request", "within"), L(True)),
                          record(status=L("select_site"), window=get(V("a"), "window"), **properties),
                          record(status=L("select_site"), **properties))

    reason = IfThenElse(V("overlap"), ask(overlap=L(True)), ask(proposal=V("a")))
    locations = MapList(answers, "a", IfThenElse(candidate, reason, V("a")))
    return Let("overlap", overlapping_predictions(), IfThenElse(Or(narrow, V("overlap")), locations, answers))


def instruction_lessons():
    return FilterList(N("agent", "practises_binding"), "practice", And(OWNER, INSTRUCTED))


def lessons_ready():
    pending = Not(Exists(N("practice", "has_binding_pattern"), "pattern", And(CURRENT, Not(UNTESTED))))
    return Not(Exists(instruction_lessons(), "practice", pending))


def verified_instruction():
    return And(CURRENT, Not(UNTESTED), VERIFIED, Eq(A("pattern", "status"), L("supported")),
               Eq(A("pattern", "method"), L("instruction")),
               Eq(A("pattern", "signature"), signature(learned("before"))))


def suggested_words():
    # Only substitute words which played these roles in all demonstrations.
    # Other variables require an answer, even for a single candidate.
    effect = learned("effect")
    subject, name = get(effect, "subject"), get(effect, "result")
    place = get(V("need"), "subject")

    def role(index, key):
        return Exists(V("roles"), "role", And(Eq(get(V("role"), "index"), index),
                                               Gt(Count(get(V("role"), key)), L(0))))

    match = And(Not(Eq(effect, L(None))), Not(Eq(place, L(None))),
                Eq(get(effect, "kind"), at(place, 0)), Not(Eq(subject, name)),
                Let("roles", instruction_roles(), role(name, "outputs")))
    word = choose((constant(V("word")), at(V("word"), 1)),
                  (Eq(V("i"), subject), at(place, 1)),
                  (Eq(V("i"), name), get(V("need"), "value")), default=L(None))
    words = IndexedMap(Slice(learned("before"), L(0), learned("length")), "word", "i", word)
    return IfThenElse(match, record(lesson=V("practice"), pattern=V("pattern"),
                                    unit=A("pattern", "unit"), words=words), L(None))


def prerequisite_rule():
    patterns = FilterList(N("practice", "has_binding_pattern"), "pattern", verified_instruction())
    option = Let("patterns", patterns, IfThenElse(
        And(Not(Eq(V("practice"), A("request", "lesson"))), Eq(Count(V("patterns")), L(1))),
        Let("pattern", Pick(V("patterns")), suggested_words()), L(None)))
    candidates = FilterList(MapList(V("lessons"), "practice", option), "option", Not(Eq(V("option"), L(None))))
    entry = Let("need", get(V("gap"), "missing"),
                record(index=get(V("gap"), "index"), options=candidates))
    advice = Let("lessons", Sort(instruction_lessons()), MapList(A("request", "needs"), "gap", entry))
    return {
        "name": "binding_prerequisites",
        "match": [PRACTICE, ["practice", "binding_request", "request"],
                  ["request", "used_binding_pattern", "pattern"], MEMORY],
        "where": And(Eq(A("request", "advice"), L(None)), Gt(Count(A("request", "needs")), L(0)),
                     OWNER, INSTRUCTED, Eq(A("request", "owner"), V("agent")),
                     Eq(A("request", "lesson"), V("practice")), verified_instruction(), lessons_ready()),
        "effects": [["set_attr", "request", "advice", T(advice)]],
    }


def applicable_instruction():
    # A candidate may have open output slots. They grant no evidence
    # about its input, site or scope. Reuse the actual matcher on the
    # requested observation and keep the result strictly advisory.
    option, view = V("option"), V("view")
    context = get(view, "context")
    words = MapList(get(option, "words"), "word", Vec(L("word"), V("word")))
    blocked = Exists(A("pattern", "exclusions"), "guard", Gt(Count(
        {"type": "Intersect", "a": V("guard"), "b": V("facts")}), L(0)))
    permitted = Let("facts", facts(V("case"), context), Not(blocked))
    ready = And(OWNER, INSTRUCTED, In(V("practice"), N("agent", "practises_binding")),
                In(V("pattern"), N("practice", "has_binding_pattern")), verified_instruction(),
                Eq(suggested_words(), option), Eq(A("pattern", "unit"), get(view, "unit")),
                Eq(get(V("need"), "subject"), get(view, "subject")), Covers(learned("scope"), containers(context)))
    compatible = And(instruction_fits(get(view, "groups"), get(view, "subject")), permitted,
                     Let("output", instructed_result(V("case")), And(
                         Not(Eq(V("output"), L(None))), Not(same_fields(V("case"), V("output"))),
                         instructed_bindings(get(view, "reserved"), V("output"), V("words"), instruction_roles()))))
    return bind(
        ("practice", get(option, "lesson")), ("pattern", get(option, "pattern")),
        And(Not(Eq(view, L(None))), ready, bind(
            ("case", get(view, "fields")), ("words", words),
            ("combined", concat(V("words"), opening(V("case"), learned("span")))), compatible)))


def check_prerequisites_rule():
    sites = at(at(A("request", "observations"), V("row")), V("column"))
    fits = FilterList(sites, "view", applicable_instruction())
    decide = IfThenElse(Eq(Count(fits), L(1)), V("option"), L(None))
    checked = IndexedMap(get(V("item"), "options"), "option", "column", decide)
    entry = Let("need", get(at(A("request", "needs"), V("row")), "missing"),
                record(index=get(V("item"), "index"),
                       options=FilterList(checked, "value", Not(Eq(V("value"), L(None))))))
    return {
        "name": "binding_check_prerequisites",
        "match": [PRACTICE, ["practice", "binding_request", "request"],
                  ["request", "used_binding_pattern", "pattern"], MEMORY],
        "where": And(Not(Eq(A("request", "observations"), L(None))), Eq(A("request", "checked"), L(None)),
                     OWNER, INSTRUCTED, Eq(A("request", "owner"), V("agent")),
                     Eq(A("request", "lesson"), V("practice")), verified_instruction(), lessons_ready()),
        "effects": [
            ["set_attr", "request", "checked", T(IndexedMap(A("request", "advice"), "item", "row", entry))],
            ["set_attr", "request", "observations", T(L(None))],
        ],
    }


def step_observation():
    # Archive only the relevant row of a participating request. The
    # position of the surrounding object can differ from the row's.
    origins = get(A("request", "document"), "origins")
    index = V("position")

    def cell(key):
        return at(A("request", key), index)

    items = concat(A("request", "needs"), A("request", "predictions"))
    site = record(index=index, size=Count(A("request", "cases")), context=cell("contexts"),
                  fields=cell("cases"), groups=cell("groups"), subject=cell("subjects"), origin=at(origins, index))
    result = record(site=site, available=reserved_at(index))
    observe = Let("position", get(at(V("items"), 0), "index"), result)
    return IfThenElse(Eq(origins, L(None)), L(None),
                      Let("items", items, IfThenElse(Eq(Count(V("items")), L(1)), observe, L(None))))


def live_step(step):
    used = N(step, "used_binding_pattern")
    document = A(step, "document")
    active = And(OWNER, INSTRUCTED, In(V("practice"), N("agent", "practises_binding")),
                 In(V(step), N("practice", "binding_request")), In(V("pattern"), N("practice", "has_binding_pattern")),
                 Eq(A("pattern", "unit"), get(document, "unit")), verified_instruction(),
                 understands(A(step, "instruction")))
    return And(Eq(A(step, "owner"), V("agent")), Eq(Count(used), L(1)),
               Eq(A(step, "status"), L("supported")), Eq(A(step, "method"), L("instruction")),
               Not(Eq(A(step, "step"), L(None))), Not(Eq(get(document, "path"), L(None))),
               Not(Eq(get(document, "sha256"), L(None))), Eq(Count(get(document, "kept")), L(0)),
               Eq(Count(A(step, "locations")), L(0)), Eq(A(step, "question"), L(None)),
               bind(("practice", A(step, "lesson")), ("pattern", Pick(used)), active))


def accepted_offer():
    option = V("option")
    actual = A("plan", "offer")
    words = get(option, "words")
    match = ZipWith(words, actual, "slot", "word", Or(Eq(V("slot"), L(None)), Eq(V("slot"), at(V("word"), 1))))
    ready = And(OWNER, INSTRUCTED, In(V("practice"), N("agent", "practises_binding")),
                In(V("pattern"), N("practice", "has_binding_pattern")), verified_instruction(),
                Eq(suggested_words(), option), understands(actual))
    return And(Eq(Count(words), Count(actual)), Not(In(L(False), match)),
               bind(("practice", get(option, "lesson")), ("pattern", get(option, "pattern")), ready))


def binding_plan():
    # The user chooses how to supply a missing value. Re-evaluate the
    # entire justification each time another observation arrives.
    def decision(status, **fields):
        return record(status=L(status), **fields)

    def document(step, key):
        return get(A(step, "document"), key)

    def site(step):
        return get(A(step, "step"), "site")

    def at_site(step, key):
        return get(site(step), key)

    def available(step):
        return get(A(step, "step"), "available")

    def preview(step):
        return And(live_step(step), Eq(A(step, "outcome"), L("preview")),
                   Eq(Count(A(step, "exceptions")), L(0)), Eq(Count(A(step, "predictions")), L(1)),
                   Eq(at_site(step, "index"), get(at(A(step, "predictions"), 0), "index")),
                   Eq(document(step, "path"), document("initial", "path")))

    observation = at(A("initial", "needs"), 0)
    gap = get(V("need"), "value")
    checked = at(A("initial", "checked"), 0)
    index = at_site("initial", "index")
    blocked = And(live_step("initial"), Eq(A("initial", "outcome"), L("needs_clarification")),
                  Eq(Count(A("initial", "predictions")), L(0)), Eq(Count(A("initial", "exceptions")), L(1)),
                  Eq(Count(A("initial", "needs")), L(1)), Eq(index, get(observation, "index")),
                  Not(Eq(at_site("initial", "origin"), L(None))), Not(In(gap, available("initial"))),
                  Eq(at_site("initial", "subject"), get(V("need"), "subject")))
    options = IfThenElse(Eq(get(checked, "index"), index),
                         FilterList(get(checked, "options"), "option", accepted_offer()), Vec())
    selected = get(V("offer"), "lesson")
    supplied = And(preview("supplier"), Eq(A("supplier", "lesson"), selected),
                   Eq(A("supplier", "instruction"), A("plan", "offer")),
                   In(get(V("offer"), "pattern"), N("supplier", "used_binding_pattern")),
                   Eq(document("initial", "sha256"), document("supplier", "sha256")),
                   Eq(available("supplier"), available("initial")),
                   Eq(at_site("supplier", "subject"), at_site("initial", "subject")),
                   Eq(at_site("supplier", "origin"), at_site("initial", "origin")),
                   Not(Eq(A("plan", "intermediate"), document("initial", "sha256"))))
    completed = And(preview("retry"), Eq(A("retry", "lesson"), A("initial", "lesson")),
                    Eq(N("retry", "used_binding_pattern"), N("initial", "used_binding_pattern")),
                    Eq(A("retry", "instruction"), A("initial", "instruction")),
                    Eq(document("retry", "sha256"), A("plan", "intermediate")),
                    Not(Eq(A("plan", "result"), A("plan", "intermediate"))),
                    Not(Eq(A("plan", "result"), document("initial", "sha256"))),
                    Eq(document("retry", "targets"), document("initial", "targets")),
                    Eq(site("retry"), site("initial")),
                    Eq(available("retry"), Union(available("initial"), SetT(gap))))
    advance = choose(
        (Eq(V("supplier"), L(None)), decision("supply", lesson=selected, words=values(A("plan", "offer")))),
        (Not(supplied), decision("supplier_mismatch")),
        (Eq(V("retry"), L(None)), decision("retry", lesson=A("initial", "lesson"),
                                            words=values(A("initial", "instruction")),
                                            targets=document("initial", "targets"))),
        (completed, decision("preview", value=gap, subject=at_site("initial", "subject"), index=index)),
        default=decision("effect_mismatch"))
    verify = bind(("choices", options), ("offer", at(V("choices"), 0)), choose(
        (Eq(Count(V("choices")), L(0)), decision("unsupported_supply")),
        (Gt(Count(V("choices")), L(1)), decision("ambiguous_supply")), default=advance))
    return bind(("initial", A("plan", "initial")), ("supplier", A("plan", "supply")), ("retry", A("plan", "retry")),
                ("need", get(observation, "missing")),
                IfThenElse(blocked, verify, decision("need_single_gap")))


def plan_rule():
    return {
        "name": "binding_compose", "match": [["agent", "plans_binding", "plan"]],
        "where": And(Eq(A("plan", "owner"), V("agent")), Eq(A("plan", "pending"), L(True))),
        "effects": [["set_attr", "plan", "decision", T(binding_plan())],
                    ["set_attr", "plan", "pending", False]],
    }


def understood_practices(words):
    suitable = And(verified_instruction(), understands(words))
    return FilterList(instruction_lessons(), "practice",
                      Exists(N("practice", "has_binding_pattern"), "pattern", suitable))


def instruction_rule(live):
    # Only the outer instruction ranges over both kinds of lesson. Each
    # step in a sequence still needs a specific, independently verified edit.
    words = A("utterance", "instruction")
    matches, routines = A("utterance", "matches"), A("utterance", "routines")
    count = Plus(Count(matches), Count(routines))
    sequence = Let("routine", at(routines, 0), choose(
        (practice_routines.stale(live, practice_routines.EXAMPLES), L("stale_sequence")),
        (Eq(A("utterance", "checker"), L(True)), L("sequence")), default=L("needs_sequence_checks")))
    return {
        "name": "binding_interpret", "match": [["agent", "issues_instruction", "utterance"]],
        "where": And(Eq(A("utterance", "owner"), V("agent")), Eq(A("utterance", "status"), L("pending")),
                     lessons_ready()),
        "effects": [
            ["set_attr", "utterance", "matches", T(understood_practices(words))],
            ["set_attr", "utterance", "routines", T(practice_routines.matching(words, disagreements))],
            ["set_attr", "utterance", "status", T(choose(
                (Eq(count, L(0)), L("unknown_instruction")),
                (Gt(count, L(1)), L("ambiguous_instruction")),
                (Eq(Count(matches), L(1)), L("selected")), default=sequence))],
        ],
    }


def containing_span():
    # A change must fit one occurrence without moving any of its peers.
    # Prefix and suffix are measured independently. Repetition can make
    # a greedy text alignment extend past the intended parent.
    before, after = V("old"), V("new")
    start, end = at(before, 0), at(before, 1)
    tail = Minus(V("n"), end)
    possible = And(Eq(start, at(after, 0)), Eq(tail, Minus(V("m"), at(after, 1))),
                   Lte(start, V("prefix")), Lte(tail, V("suffix")),
                   Gt(Minus(end, start), L(1)), Lte(Minus(end, start), L(128)),
                   Lte(Minus(at(after, 1), start), L(128)))
    aligned = ZipWith(V("prior"), V("current"), "old", "new",
                      IfThenElse(possible, Vec(before, after), L(None)))
    return FilterList(aligned, "pair", Not(Eq(V("pair"), L(None))))


def corresponding_ranges():
    a, b = V("old"), V("new")
    left = And(Lte(at(a, 1), V("start")), Eq(a, b))
    right = And(Lte(V("end"), at(a, 0)),
                Eq(Plus(at(a, 0), V("shift")), at(b, 0)), Eq(Plus(at(a, 1), V("shift")), at(b, 1)))
    valid = Or(left, right, Eq(Vec(a, b), V("pair")))
    return Not(In(L(False), ZipWith(V("prior"), V("current"), "old", "new", valid)))


def comparable_ranges():
    # Keep the same field kinds. Values lost in the demonstration
    # must still be present, in position, in a proposed peer.
    span = V("span")
    source = V("source")
    peer = Slice(V("before"), at(span, 0), at(span, 1))
    changed = ZipWith(source, V("peer"), "x", "y", Not(Eq(V("x"), V("y"))))
    compatible = And(Eq(layout(V("peer")), V("layout")),
                     Not(Exists(V("cues"), "i", Not(Eq(at(source, V("i")), at(V("peer"), V("i")))))))
    score = Count(FilterList(changed, "different", V("different")))
    comparable = Let("peer", peer, IfThenElse(compatible, score, L(None)))
    possible = And(Not(Eq(at(span, 0), V("start"))), Eq(Minus(at(span, 1), at(span, 0)), V("width")))
    distances = MapList(V("prior"), "span", IfThenElse(possible, comparable, L(None)))
    removed = IndexedMap(source, "f", "i", IfThenElse(In(V("f"), V("target")), L(None), V("i")))
    return bind(("layout", layout(source)), ("cues", FilterList(removed, "i", Not(Eq(V("i"), L(None))))),
                FilterList(distances, "d", And(Not(Eq(V("d"), L(None))), Gt(V("width"), V("d")))))


def evaluate_unit():
    first = at(V("pairs"), 0)
    old, new = at(V("pair"), 0), at(V("pair"), 1)
    peers = Count(FilterList(V("distances"), "d", Eq(V("d"), V("nearest"))))
    rating = record(unit=V("name"), width=V("width"), nearest=V("nearest"), peers=peers,
                    priority=IfThenElse(Lte(V("nearest"), L(1)), L(0), V("nearest")),
                    size=Count(V("prior")), span=old)
    result = bind(("source", Slice(V("before"), V("start"), V("end"))),
                  ("target", Slice(V("after"), V("start"), at(new, 1))),
                  ("distances", comparable_ranges()),
                  ("nearest", MinOver(V("distances"), "d", V("d"), L(-1))),
                  IfThenElse(Gt(Count(V("distances")), L(0)), rating, L(None)))
    position = Count(FilterList(V("prior"), "span", Gt(V("start"), at(V("span"), 0))))
    requested = record(unit=V("name"), index=position, width=V("width"), size=Count(V("prior")),
                       occurrences=Vec(V("prior"), V("current")))
    described = Not(Eq(A("view", "instruction"), L(None)))
    test = bind(("pair", first), ("start", at(old, 0)), ("end", at(old, 1)),
                ("width", Minus(V("end"), V("start"))),
                IfThenElse(corresponding_ranges(), IfThenElse(described, requested, result), L(None)))
    decide = Let("pairs", containing_span(), IfThenElse(Eq(Count(V("pairs")), L(1)), test, L(None)))
    allowed = And(Or(described, Gt(Count(V("prior")), L(1))), Lte(Count(V("prior")), L(8193)),
                  Eq(Count(V("prior")), Count(V("current"))))
    return bind(("name", at(V("entry"), 0)), ("prior", at(V("entry"), 1)),
                ("current", {"type": "DictGet", "dict": A("view", "revised"), "key": V("name")}),
                IfThenElse(allowed, decide, L(None)))


def best(source, key, rank=Argmin):
    value = get(V("item"), key)
    winner = rank(source, "item", value)
    return Let("winner", winner, FilterList(source, "item", Eq(value, get(V("winner"), key))))


def copied_values(before):
    # Keep the evidence even when two places could supply the
    # value. Choosing a narrower view could hide both positions
    # and turn a possible copy into a misleading literal.
    origins = copy_sources(before, containers(V("words")))
    copied = ZipWith(get(V("delta"), "new"), origins, "field", "positions",
                     IfThenElse(Gt(Count(V("positions")), L(0)), at(V("field"), 1), L(None)))
    return Count(containers(FilterList(copied, "value", Not(Eq(V("value"), L(None))))))


def projection_rating():
    # The view determines which individual values the learner can see.
    # A cue must identify something already present. At least one other
    # word must account for a new field in the change itself.
    view = V("observation")
    root = at(get(A("view", "selection"), "options"), get(view, "index"))
    subject = get(view, "subject")
    same = And(Not(Eq(subject, L(None))), Eq(subject, get(view, "result_subject")))
    owner = IfThenElse(same, at(subject, 1), L(None))
    inputs = FilterList(V("words"), "word", Or(Eq(V("word"), V("owner")), In(V("word"), V("prior"))))
    added = FilterList(V("words"), "word", And(In(V("word"), V("new")), Not(In(V("word"), V("prior")))))
    support = And(Gt(Count(V("inputs")), L(0)), Gt(Count(V("added")), L(0)))
    before, after = get(view, "before"), get(view, "after")
    uses = FilterList(values(after), "value", In(V("value"), V("added")))
    rating = record(unit=get(view, "unit"), width=get(V("range"), "width"), size=get(V("range"), "size"),
                    seen=Count(Union(containers(V("inputs")), containers(V("added")))),
                    uses=Count(uses), copies=copied_values(before),
                    fields=Plus(Count(before), Count(after)), terminals=get(view, "terminals"),
                    depth=get(view, "depth"), field=get(view, "field"),
                    evidence=Vec(get(V("range"), "occurrences"), before, after, get(view, "groups")))
    valid = And(Not(Eq(V("range"), L(None))), Lte(Count(before), L(128)), Lte(Count(after), L(128)))
    assess = bind(("prior", containers(values(before))), ("owner", owner),
                  ("delta", residual(before, after)), ("new", containers(values(get(V("delta"), "new")))),
                  ("inputs", inputs), ("added", added), IfThenElse(support, rating, L(None)))
    return Let("range", root, IfThenElse(valid, assess, L(None)))


def projection_rule():
    # Preserve the words first, then the evidence for values copied
    # from the surrounding record. Among equally informative readings
    # prefer narrow ones that expose more uses of the supplied values.
    ratings = MapList(A("view", "observations"), "observation", projection_rating())
    names = Sort(MapList(V("finalists"), "item", get(V("item"), "unit")))
    distinct = MapSet(V("finalists"), "item", get(V("item"), "evidence"))
    selected = record(status=L("selected"), unit=at(V("names"), 0), alternatives=V("names"),
                      words=get(V("top"), "seen"), copies=get(V("top"), "copies"),
                      width=get(V("top"), "width"), size=get(V("top"), "size"))
    ranking = bind(
        ("visible", best(V("rated"), "seen", Argmax)),
        ("sources", best(V("visible"), "copies", Argmax)), ("small", best(V("sources"), "width")),
        ("uses", best(V("small"), "uses", Argmax)), ("opaque", best(V("uses"), "terminals")),
        ("compact", best(V("opaque"), "fields")),
        ("direct", best(V("compact"), "depth")), ("finalists", best(V("direct"), "field")),
        ("names", names), ("top", at(V("finalists"), 0)),
        IfThenElse(Eq(Count(distinct), L(1)), selected,
                   record(status=L("ambiguous_unit"), alternatives=V("names"))))
    choose_view = bind(
        ("words", values(A("view", "instruction"))),
        ("rated", FilterList(ratings, "item", Not(Eq(V("item"), L(None))))),
        IfThenElse(Gt(Count(V("rated")), L(0)), ranking, record(status=L("need_unit"), alternatives=Vec())))

    def measure(pair):
        return practice_surround.single_child(edit_frame(pair), located, root_span, shifted_groups, pair)

    decision = IfThenElse(Eq(A("view", "within"), L(True)), practice_units.select(measure, best), choose_view)
    decision = IfThenElse(Eq(get(A("view", "selection"), "structures"), L(True)),
                          practice_structure.select(best, layout, columns, sources, constant, frame_explains, residual), decision)
    return {
        "name": "binding_choose_projection", "match": [["agent", "compares_ranges", "view"]],
        "where": And(Eq(A("view", "owner"), V("agent")),
                     Eq(get(A("view", "selection"), "status"), L("inspect")),
                     Not(Eq(A("view", "observations"), L(None)))),
        "effects": [["set_attr", "view", "selection", T(decision)],
                    ["set_attr", "view", "observations", T(L(None))]],
    }


def unit_ranking():
    # Prefer an exact or one-field analogue. Among those, keep as
    # much shared context as possible, then more comparable occurrences
    # and fewer unrelated ones. Never break a tie by map traversal.
    key = get(V("entry"), "unit")

    def boundaries(side):
        return {"type": "DictGet", "dict": A("view", side), "key": key}

    names = Sort(MapList(V("finalists"), "entry", key))
    distinct = MapSet(V("finalists"), "entry", Vec(boundaries("original"), boundaries("revised")))
    top = Pick(FilterList(V("finalists"), "entry", Eq(key, at(V("names"), 0))))
    selected = record(status=L("selected"), unit=at(V("names"), 0), alternatives=V("names"),
                      width=get(V("top"), "width"), nearest=get(V("top"), "nearest"),
                      peers=get(V("top"), "peers"), size=get(V("top"), "size"))
    return bind(
        ("near", best(V("candidates"), "priority")), ("wide", best(V("near"), "width", Argmax)),
        ("close", best(V("wide"), "nearest")), ("many", best(V("close"), "peers", Argmax)),
        ("finalists", best(V("many"), "size")), ("names", names), ("top", top),
        IfThenElse(Eq(Count(distinct), L(1)), selected,
                   record(status=L("ambiguous_unit"), alternatives=V("names"))))


def calculated_unit(entries):
    # A collection of different edits may share a smaller unit than
    # any surrounding record. Require one stable role, an exact cover
    # by named one-field ranges and a live explanation of every edit.
    prior, current = at(V("entry"), 1), {"type": "DictGet", "dict": A("view", "revised"),
                                        "key": at(V("entry"), 0)}
    first = at(V("range"), 0)
    whole = Eq(at(V("range"), 1), Plus(first, L(1)))
    covers = In(Vec(at(V("delta"), 0), Plus(at(V("delta"), 0), L(1))), prior)
    valid = And(Lte(Count(prior), L(8192)), Eq(prior, current),
                Not(Exists(V("changes"), "delta", Not(covers))), Not(Exists(prior, "range", Not(whole))))
    offered = FilterList(entries, "entry", valid)
    views = MapList(offered, "entry", record(unit=at(V("entry"), 0), spans=prior, size=Count(prior)))
    names = Sort(MapList(V("best"), "item", get(V("item"), "unit")))
    distinct = MapSet(V("best"), "item", get(V("item"), "spans"))
    chosen = record(status=L("selected"), unit=at(V("names"), 0), alternatives=V("names"),
                    width=L(1), examples=Count(V("changes")), size=get(at(V("best"), 0), "size"))
    ranked = bind(("best", best(V("views"), "size")), ("names", names),
                  IfThenElse(Eq(Count(distinct), L(1)), chosen,
                             record(status=L("ambiguous_unit"), alternatives=V("names"))))
    result = Let("views", views, IfThenElse(Gt(Count(V("views")), L(0)), ranked, L(None)))

    old, new = at(V("delta"), 1), at(V("delta"), 2)
    left, right = at(old, 1), at(new, 1)
    text = functions.present({"type": "ParseInt", "text": left})
    explains = Eq(evaluated_input(left, V("text")), right)
    consistent = Exists(unary_library(), "op", Not(Exists(V("changes"), "delta", Not(explains))))
    sides = [MapSet(V("changes"), "delta", at(side, 0)) for side in (old, new)]
    different = [Gt(Count(MapSet(V("changes"), "delta", value)), L(1)) for value in (left, right)]
    supported = And(Gt(Count(V("changes")), L(1)), Lte(Count(V("changes")), L(64)),
                    Eq(Count(Union(*sides)), L(1)), *different,
                    Let("delta", at(V("changes"), 0), Let("text", text, consistent)))
    paired = ZipWith(V("before"), V("after"), "a", "b",
                     IfThenElse(Eq(V("a"), V("b")), L(None), Vec(V("a"), V("b"))))
    positions = IndexedMap(paired, "p", "i", IfThenElse(functions.present(V("p")),
                           Vec(V("i"), at(V("p"), 0), at(V("p"), 1)), L(None)))
    changes = FilterList(positions, "delta", functions.present(V("delta")))
    eligible = And(Eq(A("view", "instruction"), L(None)), Eq(V("n"), V("m")),
                   Gt(Count(functions.STUDIES), L(0)))
    return IfThenElse(eligible, Let("changes", changes, IfThenElse(supported, result, L(None))), L(None))


def unit_rule():
    before, after = A("view", "before"), A("view", "after")
    entries = {"type": "DictItems", "seq": A("view", "original")}
    candidates = FilterList(MapList(entries, "entry", evaluate_unit()), "choice", Not(Eq(V("choice"), L(None))))
    ordinary = bind(
        ("shift", Minus(V("m"), V("n"))),
        ("prefix", prefix_size(V("before"), V("after"))),
        ("suffix", prefix_size(reverse(V("before")), reverse(V("after")))),
        ("candidates", candidates),
        IfThenElse(Eq(Count(V("candidates")), L(0)),
                   record(status=L("need_unit"), alternatives=Vec()),
                   IfThenElse(Eq(A("view", "instruction"), L(None)), unit_ranking(),
                              record(status=L("inspect"), options=V("candidates")))))
    automatic = bind(
        ("computed", calculated_unit(entries)),
        choose((functions.present(V("computed")), V("computed")),
               (Eq(A("view", "separate"), L(True)), record(status=L("need_unit"), alternatives=Vec())),
               default=ordinary))
    inspect = And(Eq(A("view", "structures"), L(True)), Eq(A("view", "instruction"), L(None)),
                  Eq(get(V("selection"), "status"), L("need_unit")))
    fallback = Let("selection", automatic, IfThenElse(inspect, practice_units.inspect(entries, structures=True),
                                                      V("selection")))
    infer = bind(
        ("before", before), ("after", after), ("n", Count(V("before"))), ("m", Count(V("after"))),
        IfThenElse(Eq(A("view", "within"), L(True)), practice_units.inspect(entries), fallback))
    chosen = IfThenElse(functions.present(A("view", "declaration")), practice_units.declaration(),
                        IfThenElse(Eq(before, after), record(status=L("unchanged"), alternatives=Vec()), infer))
    return {
        "name": "binding_choose_unit", "match": [["agent", "compares_ranges", "view"]],
        "where": And(Eq(A("view", "owner"), V("agent")), Eq(A("view", "selection"), L(None))),
        "effects": [
            ["set_attr", "view", "selection", T(chosen)],
            *[["set_attr", "view", field, T(L(None))] for field in ("before", "after", "original", "revised")],
        ],
    }


def rules():
    intact = And(VERIFIED, APPLICABLE)
    experiment = effects.requirements(intact)
    yield instruction_rule(experiment[1])
    yield from practice_completion.rules(verified_instruction, instruction_roles, learned, instruction_fits,
                                         characters, understood_practices, missing_roles, contained_layout, shifted_groups)
    yield from practice_comparison.rules(lessons_ready, instruction_lessons, verified_instruction, instruction_roles,
                                         learned, constant)
    yield prerequisite_rule()
    yield check_prerequisites_rule()
    yield plan_rule()
    yield unit_rule()
    yield practice_units.field_rule()
    yield projection_rule()
    yield practice_extensions.rule(practice_structure.complete, layout, residual, best)
    yield from practice_scope.rules()
    yield from practice_rows.rules(residual, induce(rows=True), constant, unbound, render, disagreements, same_fields)
    yield from practice_rows.feedback()
    yield practice_layout.rule()
    yield observations.rule()
    yield from practice_placements.rules(*experiment, practice_sequences.authorised(), request_path, same_fields)
    yield practice_placements.decline_changed_lesson(*effects.requirements(Not(intact)), request_path)
    yield from practice_routines.rules(experiment[1], lessons_ready(), induce(routine=True),
                                       constant, unbound, render, disagreements, same_fields)
    yield from practice_sequences.rules(experiment[1], understood_practices, lessons_ready())
    yield from effects.rules(*experiment)
    yield from practice_checks.rules(And(VERIFIED, APPLICABLE), question_identity)
    yield practice_callers.rule()
    yield frame_rule()
    yield from answer_rules()
    training = TRAINING
    retry = And(FOCUSED, Not(A("pattern", "used_focus")))
    linked = Eq(A("pattern", "linked"), L(True))
    surround = Eq(learned("method"), L("surround"))
    subtree = Eq(learned("method"), L("subtree"))
    relocating = Eq(learned("method"), L("relocate"))
    paired = Eq(learned("method"), L("paired_span"))
    contained = Or(surround, subtree, relocating, paired)
    clear = And(Not(Or(INSTRUCTED, linked, FOCUSED)), Eq(Count(KEPT), L(0)),
                Not(Eq(A("practice", "unit"), L(None))))
    available = And(clear, Eq(A("pattern", "status"), L("inconsistent_layout")))
    mismatch = And(Eq(A("pattern", "status"), L("supported")), Eq(A("pattern", "method"), L("span")))
    try_move = And(Or(available, And(clear, mismatch)), Not(contained))
    move = practice_relocation.learn(shifted_groups, located, root_span, shared_containers())
    pair = practice_two_changes.learn(residual, root_span, common_prefix, reverse, located,
                                      shifted_groups, shared_containers())
    wrap = practice_surround.learn(located, root_span, shifted_groups, layout, shared_containers(), constant)
    rewrite = practice_subtree.learn(layout, shared_containers(), constant, root_span, shifted_groups)
    try_wrap = Or(available, And(clear, Eq(A("pattern", "status"), L("need_insertion_context"))))
    trial = Let("wrap", wrap, IfThenElse(And(available, Eq(V("wrap"), L(None))), rewrite, V("wrap")))
    prediction = choose((contained, record(status=L("outside_pattern"))), (INSTRUCTED, instruction_prediction()),
                        (linked, linked_prediction()),
                        (Eq(A("pattern", "method"), L("computed")), calculated_prediction()),
                        (Eq(A("pattern", "method"), L("span")), local_prediction()),
                        (Eq(A("pattern", "method"), L("repeat")), repeat_prediction()),
                        (Eq(A("pattern", "method"), L("member")), practice_members.predict(reserved_at(V("case_index")), TRAINING, within_scope)),
                        (Eq(A("pattern", "method"), L("insert")), insertion_prediction()),
                        (Eq(A("pattern", "method"), L("word")), word_prediction()),
                        (Eq(A("pattern", "method"), L("lead")), leading_prediction()),
                        (Eq(A("pattern", "method"), L("choice")), choice_prediction()),
                        (Eq(A("pattern", "method"), L("recall")), recall()), default=predict())
    yield {
        "name": "binding_induce", "match": [PRACTICE],
        "where": And(OWNER, READY, Not(Exists(N("practice", "has_binding_pattern"), "pattern", APPLICABLE))),
        "effects": [
            ["add_node", "new", "BindingPattern", {
                "status": "pending", "evidence": T(proof()), "owner": T(V("agent")),
                "unit": T(A("practice", "unit")), "linked": T(A("practice", "linked")),
                "exclusions": T(exclusions())}],
            ["add_edge", "practice", "has_binding_pattern", "new", {}],
        ],
    }
    yield {
        "name": "binding_replay", "match": [PRACTICE, MEMORY],
        "where": And(OWNER, UNTESTED, CURRENT),
        "effects": [
            ["set_attr", "pattern", "used_focus", T(FOCUSED)],
            ["set_attr", "pattern", "relation", T(Let("training", training,
                     choose((INSTRUCTED, instruction_relation()), (linked, linked_relation()), default=relation())))],
            ["set_attr", "pattern", "method",
             T(IfThenElse(Eq(learned("method"), L(None)), L("span"), learned("method")))],
            ["set_attr", "pattern", "name", T({"type": "Str", "value": V("pattern")})],
            ["set_attr", "pattern", "signature", T(signature(learned("before")))],
            ["set_attr", "pattern", "status", T(Let("training", training, replay()))],
            ["set_attr", "pattern", "library", T(IfThenElse(
                And(Not(FOCUSED), Eq(A("pattern", "status"), L("unbound_output")),
                    functions.present(learned("numeric"))),
                unary_library(), L(None)))],
            ["set_attr", "pattern", "relation", T(IfThenElse(functions.present(A("pattern", "library")),
                Let("training", training, calculated_relation()), A("pattern", "relation")))],
            ["set_attr", "pattern", "method", T(IfThenElse(Eq(learned("method"), L("computed")),
                                                    L("computed"), A("pattern", "method")))],
            ["set_attr", "pattern", "status", T(IfThenElse(Eq(A("pattern", "method"), L("computed")),
                                                    L("supported"), A("pattern", "status")))],
            ["set_attr", "pattern", "relation", T(IfThenElse(try_wrap, Let("training", training,
                Let("trial", trial, IfThenElse(functions.present(V("trial")), V("trial"), A("pattern", "relation")))),
                A("pattern", "relation")))],
            ["set_attr", "pattern", "relation", T(IfThenElse(try_move, Let("training", training,
                Let("trial", move, IfThenElse(functions.present(V("trial")), V("trial"), A("pattern", "relation")))),
                A("pattern", "relation")))],
            ["set_attr", "pattern", "relation", T(IfThenElse(And(available, Not(contained)), Let("training", training,
                Let("trial", pair, IfThenElse(functions.present(V("trial")), V("trial"), A("pattern", "relation")))),
                A("pattern", "relation")))],
            ["set_attr", "pattern", "method", T(IfThenElse(contained, learned("method"), A("pattern", "method")))],
            ["set_attr", "pattern", "signature", T(IfThenElse(Or(subtree, relocating), signature(learned("before")),
                                                               A("pattern", "signature")))],
            ["set_attr", "pattern", "status", T(IfThenElse(contained, L("supported"), A("pattern", "status")))],
            ["set_attr", "pattern", "focus", T(IfThenElse(INSTRUCTED, L(None), focus()))],
            ["set_attr", "pattern", "status", T(IfThenElse(retry, L("pending"), A("pattern", "status")))],
            ["set_attr", "pattern", "pending_focus", T(IfThenElse(retry, A("pattern", "focus"), L(None)))],
            ["set_attr", "pattern", "seal", T(IfThenElse(retry, L(None), DECISION))],
        ],
    }
    supported = Eq(A("request", "status"), L("supported"))
    possible = And(Eq(A("request", "status"), L("need_distinct_examples")), single_example())
    incoming = Not(Eq(A("request", "instruction"), L(None)))
    instructed = And(supported, INSTRUCTED)
    proposal = IfThenElse(supported, focused(prediction), second_observation())
    checked = practice_units.protect_context(proposal, respect_reservations)
    guarded = within_answer(respect_exclusions(checked))
    within = Eq(A("request", "within"), L(True))
    context = containers(at(A("request", "contexts"), V("case_index")))
    together = practice_two_changes.predict(located, shifted_groups, context, reserved_at(V("case_index")))
    carried = practice_forwarding.instructed(
        learned, reserved_at(V("case_index")), identifier,
        lambda value: practice_completion.plain_word(value, characters), shifted_groups)
    ordinary = choose((paired, together), (functions.present(learned("forwarding")), carried),
                      default=inside_prediction())
    enclosed = practice_forwarding.at_approved_site(ordinary, reserved_at(V("case_index")), identifier)
    guarded = IfThenElse(within, within_answer(enclosed), guarded)
    adding = And(Not(supported), Not(within), Not(Eq(A("pattern", "unit"), L(None))),
                 Gt(Count(learned("after")), Count(learned("before"))))
    cases = IndexedMap(A("request", "cases"), "case", "case_index",
                       IfThenElse(addressed(V("case_index")), with_spellings(guarded), record(status=L("outside_pattern"))))
    cases = bind(("forwarding", practice_forwarding.approved_region()), ("examples_map", observed_spellings()), cases)
    unmarked = And(within, possible, Eq(get(A("request", "document"), "targets"), L(None)))
    ask_copy = And(unmarked, Or(Not(effects.TESTING), functions.present(get(A("request", "template"), "check"))))
    decisions = Let("candidates", Let("completed", prior_results(), cases),
                    choose((ask_copy, unique_copy()), (instructed, instruction_sites()), default=calculation_sites()))
    reviewing = Eq(A("request", "review_sites"), L(True))
    accepted = Gt(Count(A("request", "answered_indices")), L(0))
    subset = IndexedMap(A("request", "answers"), "a", "i", IfThenElse(
        In(V("i"), A("request", "answered_indices")), get(V("a"), "proposal"), record(status=L("outside_pattern"))))
    yield {
        "name": "binding_predict",
        "match": [PRACTICE, MEMORY, ["practice", "binding_request", "request"]],
        "where": And(OWNER, Or(Eq(A("request", "status"), L("pending")), reviewing_sites()),
                     observations.READY, APPLICABLE, Not(UNTESTED)),
        "effects": [
            ["set_attr", "request", "review_sites", T(reviewing_sites())],
            ["set_attr", "request", "status", T(IfThenElse(And(VERIFIED, practice_scope.current(), practice_layout.current()),
                                                            A("pattern", "status"), L("stale_pattern")))],
            ["set_attr", "request", "status", T(IfThenElse(And(Not(within), Or(supported, possible),
                Exists(OBSERVED, "ex", Or(And(INSTRUCTED, Eq(A("ex", "isolate"), L(True))),
                                           functions.present(get(A("ex", "frame"), "closing"))))),
                L("need_grouped_record"), A("request", "status")))],
            ["set_attr", "request", "template", T(IfThenElse(And(within, Or(supported, possible)),
                choose((paired, A("pattern", "relation")), (surround, learned("wrap")),
                       (functions.present(learned("forwarding")), learned("forwarding")),
                       (Or(subtree, relocating), learned("slot")),
                       default=inside_template()), L(None)))],
            ["set_attr", "request", "status", T(IfThenElse(And(within, Or(supported, possible), Eq(A("request", "template"), L(None))),
                L("need_grouped_record"), A("request", "status")))],
            ["set_attr", "request", "addition", T(IfThenElse(And(supported, linked), linked_input(), L(None)))],
            ["set_attr", "request", "status",
             T(IfThenElse(And(supported, Not(Eq(A("request", "trigger"), L(None))),
                              Eq(A("request", "addition"), L(None))), L("unmatched_change"), A("request", "status")))],
            ["set_attr", "request", "status", T(IfThenElse(And(supported, incoming,
                Not(And(INSTRUCTED, understands(A("request", "instruction"))))),
                L("unknown_instruction"), A("request", "status")))],
            ["set_attr", "request", "word_roles", T(IfThenElse(instructed, instruction_roles(), L(None)))],
            ["set_attr", "request", "option", T(IfThenElse(And(
                Eq(A("request", "status"), L("need_distinct_instructions")), may_ask_instruction()),
                instruction_option(), L(None)))],
            ["set_attr", "request", "output_basis", T(IfThenElse(
                And(instructed, Not(Eq(learned("span"), L(None)))), L("addition"), L(None)))],
            ["set_attr", "request", "answers",
             T(IfThenElse(Or(And(supported, Or(Not(INSTRUCTED), incoming)), possible),
                          bind(("exchange", IfThenElse(supported, L(None), replaced_field())),
                               ("parts", IfThenElse(supported, Vec(), Let("sample", Pick(OBSERVED), named_parts()))),
                               ("word_delta", IfThenElse(adding, residual(learned("before"), learned("after")), L(None))),
                               ("addition", A("request", "addition")), decisions), Vec()))],
            ["set_attr", "request", "overlap", T(And(instructed,
                Exists(A("request", "answers"), "a", Eq(get(V("a"), "overlap"), L(True)))))],
            ["set_attr", "request", "possible_results", T(IfThenElse(And(instructed, Not(within)),
                                                                      possible_results(), Vec()))],
            ["set_attr", "request", "answers", T(IfThenElse(Gt(Count(A("request", "possible_results")), L(0)),
                MapList(A("request", "answers"), "a", IfThenElse(Eq(get(V("a"), "status"), L("prediction")),
                        possible_location(V("a")), V("a"))), A("request", "answers")))],
            ["set_attr", "request", "answers", T(IfThenElse(observations.OBSERVING, observations.select(),
                                                              A("request", "answers")))],
            ["set_attr", "request", "basis", T(L(None))],
            ["set_attr", "request", "option", T(choose((Or(observations.OBSERVING, effects.TESTING), L(None)),
                (Or(instructed, local_review()), site_options()), default=A("request", "option")))],
            ["set_attr", "request", "answered_indices", T(IfThenElse(reviewing, approved_sites(), Vec()))],
            ["set_attr", "request", "answered", T(IfThenElse(reviewing, accepted, A("request", "answered")))],
            ["set_attr", "request", "answers", T(IfThenElse(reviewing, IfThenElse(accepted, subset, Vec()),
                                                               A("request", "answers")))],
            ["set_attr", "request", "status", T(IfThenElse(And(reviewing, Not(accepted)), L("stale_question"),
                                                             A("request", "status")))],
            ["set_attr", "request", "option", T(IfThenElse(reviewing, L(None), A("request", "option")))],
            ["set_attr", "request", "grouping", T(group_report())],
            ["set_attr", "request", "method", T(IfThenElse(within, L("within"), A("pattern", "method")))],
            ["set_attr", "request", "template", T(L(None))],
            ["add_edge", "request", "used_binding_pattern", "pattern", {}],
        ],
    }
    yield {
        "name": "binding_report", "match": [["request", "used_binding_pattern", "pattern"]],
        "where": And(Eq(A("request", "outcome"), L(None)), effects.READY),
        "effects": [
            ["set_attr", "request", "predictions", T(messages("prediction", "output"))],
            ["set_attr", "request", "nested_edit",
             T(practice_units.nested_edit(messages("prediction", "output"), And(VERIFIED, APPLICABLE)))],
            ["set_attr", "request", "result_groups", T(IfThenElse(
                Eq(A("pattern", "method"), L("instruction")), messages("prediction", "result_groups"), Vec()))],
            ["set_attr", "request", "insertions", T(IfThenElse(
                Eq(A("request", "output_basis"), L("addition")), messages("prediction", "insertion"), Vec()))],
            ["set_attr", "request", "boundaries", T(IfThenElse(
                And(Eq(A("pattern", "method"), L("span")), Not(Eq(learned("group"), L(None)))),
                messages("prediction", "boundary"), Vec()))],
            ["set_attr", "request", "contrasts", T(messages("need_contrast", "positions"))],
            ["set_attr", "request", "calculations", T(IfThenElse(Eq(A("pattern", "method"), L("computed")),
                MapList(learned("operators"), "op", A("op", "name")), Vec()))],
            ["set_attr", "request", "conflicts", T(messages("operator_conflict", "choices"))],
            ["set_attr", "request", "ambiguous", T(messages("multiple_sites", "positions"))],
            ["set_attr", "request", "locations", T(messages("select_site", "status"))],
            ["set_attr", "request", "windows", T(IfThenElse(within,
                concat(messages("select_site", "window"), concat(messages("prediction", "window"),
                       messages("review_site", "window"))), Vec()))],
            ["set_attr", "request", "exceptions", T(messages("uncertain_exception", "reasons"))],
            ["set_attr", "request", "needs", T(IfThenElse(Eq(A("pattern", "method"), L("instruction")),
                FilterList(messages("uncertain_exception", "missing"), "gap",
                           Not(Eq(get(V("gap"), "missing"), L(None)))), Vec()))],
            ["set_attr", "request", "step", T(step_observation())],
            ["set_attr", "request", "uncertain", T(context_prompts())],
            ["set_attr", "request", "question", T(choose(
                (functions.present(get(A("request", "option"), "site_sets")), A("request", "option")),
                (within, inside_question()), (Eq(A("pattern", "method"), L("instruction")), A("request", "option")),
                default=Let("practice", A("request", "lesson"), edit_question())))],
            ["set_attr", "request", "option", T(L(None))],
            ["set_attr", "request", "question_reserved",
             T(IfThenElse(Eq(A("request", "question"), L(None)), L(None),
                          reserved_at(get(A("request", "question"), "index"))))],
            ["set_attr", "request", "question_proof",
             T(IfThenElse(Eq(A("request", "question"), L(None)), L(None), question_identity("request")))],
            ["set_attr", "request", "demonstration",
             T(IfThenElse(Eq(A("request", "question"), L(None)), demonstration_question(), L(None)))],
            ["set_attr", "request", "outcome", T(choose(
                (Gt(Count(A("request", "predictions")), L(0)), L("preview")),
                (effects.TESTING, IfThenElse(Eq(get(effects.EFFECT, "status"), L("already_satisfied")),
                                             L("no_change"), L("needs_clarification"))),
                (observations.OBSERVING, IfThenElse(Eq(get(observations.FINDING, "status"), L("all_pass")),
                                                    L("no_change"), L("needs_clarification"))),
                (Gt(Count(A("request", "contrasts")), L(0)), L("needs_clarification")),
                (Gt(Count(A("request", "conflicts")), L(0)), L("needs_clarification")),
                (Gt(Count(A("request", "uncertain")), L(0)), L("needs_clarification")),
                (Gt(Count(A("request", "ambiguous")), L(0)), L("needs_clarification")),
                (Gt(Count(A("request", "exceptions")), L(0)), L("needs_clarification")),
                (Gt(Count(A("request", "locations")), L(0)), L("needs_clarification")),
                (Not(Eq(A("request", "question"), L(None))), L("needs_clarification")),
                (Not(Eq(A("request", "demonstration"), L(None))), L("needs_clarification")),
                (Eq(A("request", "status"), L("supported")), L("no_change")),
                default=L("needs_clarification")))],
        ],
    }
    yield from recall_rules()
    yield review_rule()
    yield from batch_rules()
    # A document can be presented again by digest. Retain the sparse
    # result, positions and link to the evidence. Direct observations
    # without a retrievable source stay available in full.
    yield {
        "name": "binding_archive", "match": [["request", "used_binding_pattern", "pattern"]],
        "where": And(Not(Eq(A("request", "document"), L(None))),
                     Not(Eq(A("request", "outcome"), L(None))),
                     Not(Exists(InN("request", "considers_binding"), "review", Eq(A("review", "outcome"), L(None)))),
                     Not(Eq(A("request", "archived"), L(True)))),
        "effects": [
            ["set_attr", "request", field, T(Vec())] for field in
            ("cases", "contexts", "subjects", "groups", "answers", "reservations", "environments")
        ] + [["set_attr", "request", "archived", True]],
    }


def build_seed():
    grammar = productions(SEED, [
        ("Agent", "submits_changes", "BindingBatch"),
        ("BindingBatch", "checks_binding", "BindingReview"),
        ("Agent", "reviews_bindings", "BindingReview"),
        ("BindingReview", "considers_binding", "BindingRequest"),
        ("Agent", "issues_instruction", "BindingUtterance"),
        ("Agent", "compares_lessons", "BindingComparison"),
        ("Agent", "plans_binding", "BindingPlan"),
        ("Agent", "checks_sequence", "BindingSequence"),
        ("Agent", "practises_sequence", "BindingRoutine"),
        ("Agent", "inspects_calls", "BindingCallReview"),
        ("BindingRequest", "inspect_binding_site", "BindingContrast"),
        ("Agent", "remembers_sequence", "BindingCheck"),
        ("BindingSequence", "assessed_by", "BindingCheck"),
        ("Agent", "compares_rows", "BindingRows"),
        ("BindingRows", "answers_rows", "BindingRows"),
        ("BindingRows", "assessed_by", "BindingCheck"),
        ("Agent", "remembers_rows", "BindingCheck"),
        ("Agent", "compares_ranges", "BindingView"),
        ("BindingView", "answers_scope", "BindingView"),
        ("BindingPractice", "uses_ranges", "BindingView"),
        ("BindingExample", "reads_definition", "BindingView"),
        ("Agent", "practises_binding", "BindingPractice"),
        ("BindingPractice", "binding_example", "BindingExample"),
        ("BindingPractice", "binding_keep", "BindingExclusion"),
        ("BindingPractice", "has_binding_pattern", "BindingPattern"),
        ("BindingPractice", "binding_request", "BindingRequest"),
        ("BindingRequest", "used_binding_pattern", "BindingPattern"),
        ("BindingRequest", "assessed_by", "BindingCheck"),
        ("BindingRequest", "checks_effect", "BindingExperiment"),
        ("BindingPractice", "remembers_check", "BindingCheck"),
        ("BindingRequest", "answers_binding", "BindingRequest"),
    ])
    for edge in grammar:
        owner = V("src") if edge["src"]["type"] == "Agent" else A("src", "owner")
        edge["where"] = Eq(owner, A("tgt", "owner"))
    return {
        "id": SEED, "version": "1.159.0", "depends_on": [functions.SEED],
        "description": "Infer shared bindings across paired observations and request contrasts when roles diverge.",
        "productions": grammar,
        "rules": list(rules()),
    }


if __name__ == "__main__":
    OUT.write_text(seed_text(build_seed()), encoding="utf-8")
