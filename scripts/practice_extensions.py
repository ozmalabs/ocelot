"""Offline graph terms for distinguishing an extension from a replacement."""
from scripts.practice_seed_lib import at, bind, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, Lte, MapList,
    MapSet, Not, Or, PAntiUnifyWitness, Plus, T, V, Vec, ZipWith,
)


def repeated(roles, row):
    role = V("role")
    peers = FilterList(row, "item", Eq(at(V("item"), 0), role))
    return MapSet(FilterList(roles, "role", Gt(Count(peers), L(0))), "role", role)


def insertion(before, after, residual):
    # A pure addition preserves every earlier field. If it adds a
    # repeated role, a question about copying that role cannot also
    # make an unrelated, fixed role variable.
    grows = And(Not(Eq(A("practice", "unit"), L(None))), Gt(Count(after), Count(before)),
                Lte(Count(after), L(128)))
    extra = MapSet(get(V("change"), "new"), "item", at(V("item"), 0))
    start = Count(get(V("change"), "left"))
    extension = record(roles=repeated(extra, before), start=start, end=Plus(start, Count(get(V("change"), "new"))))
    # A "fixed" answer may replace an input as well as extending the
    # record. Recover the extension boundary on the demonstrations
    # without that decision. Keep all rows in the actual prediction.
    ordinary = FilterList(V("training"), "ex", Eq(Count(A("ex", "fixed_positions")), L(0)))
    revised = Exists(V("training"), "ex", Gt(Count(A("ex", "fixed_positions")), L(0)))
    original = at(PAntiUnifyWitness(MapList(ordinary, "ex", A("ex", "before"))), 0)
    source = IfThenElse(revised, original, before)
    evidence = bind(("change", residual(source, after)),
                    IfThenElse(Eq(Count(get(V("change"), "old")), L(0)), extension, L(None)))
    return IfThenElse(grows, evidence, L(None))


def conflict(learned, examples, index, reserved_at, constant, *, fixed=False):
    # An inserted opaque value can introduce a new use of a local
    # name. Copying an old literal can do the same when the new input
    # differs. The two choices need different checks.
    change, field = learned("extension"), V("reading")
    i, name = at(field, 0), V("read_name")
    value = at(learned("after"), i)
    enclosed = at(get(A("request", "document"), "enclosed"), index)
    different = Not(Eq(In(name, A("ex", "reserved")), In(name, reserved_at(index))))
    changed = Exists(at(field, 1), "read_name", Or(In(name, enclosed), different))
    if fixed:
        relevant = Exists(V("best"), "p", Eq(value, at(learned("before"), V("p"))))
    else:
        # The previous reading can be opaque, e.g. a whole expression
        # with a new argument. Preserve its obligations too.
        added = And(Not(Eq(change, L(None))), Lte(get(change, "start"), i), Gt(get(change, "end"), i))
        relevant = Or(added, Not(In(value, learned("before"))))
    used = Exists(A("ex", "field_names"), "reading", And(relevant, constant(value), changed))
    return And(Eq(A("pattern", "method"), L("record")), Exists(examples, "ex", used))


def retained(change, template, positions):
    roles = get(change, "roles")
    return Or(Eq(Count(roles), L(0)),
              Not(Exists(positions, "p", Not(In(at(at(template, V("p")), 0), roles)))))


def inspect(choice, residual):
    # Do not stop at a shared opaque value when exactly one named
    # part changed in the same way in every example. Ask to look
    # inside this one reading, retaining the original as the fallback.
    top, chosen = V("top"), V("chosen")
    row = V("row")
    rows = at(get(top, "evidence"), 1)
    before, after, named = at(row, 0), at(row, 1), at(row, 2)
    old, new = get(V("delta"), "old"), get(V("delta"), "new")
    pos = Count(get(V("delta"), "left"))
    single = And(Eq(Count(old), L(1)), Eq(Count(new), L(1)), In(pos, named),
                 Eq(at(at(old, 0), 0), at(at(new, 0), 0)))
    difference = Let("delta", residual(before, after), IfThenElse(single, Vec(pos, old, new), L(None)))
    same = And(Eq(Count(V("changes")), L(1)), Not(In(L(None), V("changes"))))
    option = record(unit=get(top, "root"), indices=get(top, "indices"))
    more = record(status=L("inspect_children"), depth=L(2), options=Vec(option), fallback=chosen, examples=rows)
    unique = And(Eq(Count(V("finalists")), L(1)), Eq(get(chosen, "status"), L("selected")),
                 Eq(get(top, "depth"), L(0)), Eq(get(top, "direct"), L(1)),
                 Eq(get(top, "separators"), L(None)), Gt(Count(rows), L(1)))
    return Let("chosen", choice, IfThenElse(unique,
        Let("changes", MapSet(rows, "row", difference), IfThenElse(same, more, chosen)), chosen))


def spelling(fields):
    return {"type": "Join", "separator": L(""), "items": MapList(fields, "f", at(V("f"), 1))}


def extension(layout, residual):
    trial, example = V("trial"), V("example")
    pairs = get(trial, "pairs")
    before, after = get(example, "before"), get(example, "after")
    old, new = get(V("delta"), "old"), get(V("delta"), "new")
    pos = Count(get(V("delta"), "left"))
    slot = V("slot")
    inserted = FilterList(get(example, "result_named"), "slot", And(Lte(pos, slot), Gt(Plus(pos, Count(new)), slot)))
    added = at(at(after, at(V("extra"), 0)), 0)
    previous = FilterList(get(example, "named"), "slot", Eq(at(at(before, slot), 0), added))
    # One existing member and one or more new members can expose a
    # repeated role. A mixture of different roles does not identify
    # which fields an answer about the inputs should be allowed to vary.
    additions = MapSet(V("extra"), "slot", at(at(after, slot), 0))
    exact = And(Eq(spelling(at(V("coarse"), 0)), spelling(before)),
                Eq(spelling(at(V("coarse"), 1)), spelling(after)),
                Eq(Count(old), L(0)), Eq(Count(additions), L(1)), Gt(Count(previous), L(0)))
    body = record(position=pos, extra=new, roles=layout(before),
                  names=get(example, "named"), result_names=get(example, "result_named"), role=added)
    small = And(Gt(Count(after), Count(before)), Lte(Count(after), L(128)))
    evaluate = bind(("delta", residual(before, after)), ("extra", inserted), IfThenElse(exact, body, L(None)))
    results = ZipWith(get(A("view", "selection"), "examples"), pairs, "coarse", "example",
                      IfThenElse(small, evaluate, L(None)))

    # A different operator cannot stand in for a different input.
    # Require at least one fixed named role outside the new member's role.
    first = get(at(pairs, 0), "before")
    fixed = Not(Exists(pairs, "example", Not(Eq(at(before, slot), at(first, slot)))))
    label = Exists(get(at(pairs, 0), "named"), "slot",
                   And(Not(Eq(at(at(first, slot), 0), get(at(V("checks"), 0), "role"))), fixed))
    requested = A("view", "selection")
    root = get(get(requested, "fallback"), "unit")
    path = {"type": "Join", "separator": L("/"), "items": concat(Vec(root), get(trial, "opened"))}
    within = And(Gt(get(trial, "depth"), L(0)), Lte(get(trial, "depth"), get(requested, "depth")),
                 Eq(get(trial, "unit"), path))
    support = And(within, Eq(Count(pairs), Count(V("checks"))),
                  Not(In(L(None), V("checks"))), Eq(Count(MapSet(V("checks"), "check", V("check"))), L(1)),
                  label)
    size = Plus(Count(first), Count(get(at(pairs, 0), "after")))
    rating = record(unit=get(trial, "unit"), depth=get(trial, "depth"), fields=size)
    return Let("checks", results, IfThenElse(support, rating, L(None)))


def rule(complete, layout, residual, best):
    selected, readings = A("view", "selection"), A("view", "observations")
    previous = get(selected, "fallback")
    variants = get(at(readings, 0), "variants")
    ratings = MapList(variants, "trial", extension(layout, residual))
    candidates = FilterList(ratings, "item", Not(Eq(V("item"), L(None))))
    unit = get(at(V("best"), 0), "unit")
    deeper = record(unit=unit, alternatives=Vec(unit), fields=get(at(V("best"), 0), "fields"),
                    refined=get(previous, "unit"))
    pick = {"type": "DictMerge", "a": previous, "b": deeper}
    # Decline an ambiguous refinement. Both readings use the same
    # original sites. Do not change an occurrence or scope decision.
    valid = And(Eq(Count(readings), L(1)), complete(get(selected, "options"), readings))
    choose = bind(("rated", candidates), ("best", best(V("rated"), "depth")),
                  IfThenElse(Eq(Count(V("best")), L(1)), pick, previous))
    return {
        "name": "binding_refine_projection", "match": [["agent", "compares_ranges", "view"]],
        "where": And(Eq(A("view", "owner"), V("agent")),
                     Eq(get(selected, "status"), L("inspect_children")), Not(Eq(readings, L(None)))),
        "effects": [["set_attr", "view", "selection", T(IfThenElse(valid, choose, previous))],
                    ["set_attr", "view", "observations", T(L(None))]],
    }
