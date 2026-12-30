"""Offline graph terms for reading an incomplete instruction from one witnessed region."""
from scripts import practice_forwarding, practice_keywords as calls
from scripts.practice_checks import present
from scripts.practice_seed_lib import at, bind, choose, concat, get, record
from scripts.track_i_seed_lib import (
    A, And, Count, Covers, Eq, Exists, FilterList, Gt, IfThenElse, In, IndexedMap, L, Let, Lte,
    MapList, MapSet, Minus, N, Not, Or, Pick, Plus, Slice, Sort, Sum, Times, ToJsonString, V, Vec, ZipWith,
)


WITHIN = Eq(A("utterance", "word_within"), L(True))
REQUIRE_FRAME = Eq(A("utterance", "word_frame"), L(True))
TABLES = A("utterance", "line_tables")


def framed(region, failures):
    # Frame numbers are relative to a source file. Another failure
    # may reach this statement without raising an exception here.
    hit = And(Eq(get(region, "path"), get(V("visit"), "path")),
              In(get(region, "line"), get(V("visit"), "frames")))
    return Or(Not(REQUIRE_FRAME), Exists(failures, "visit", hit))


def read(words, source, roles, learned, fits, plain, missing_roles, contained_layout, shift):
    # Input positions supply the words, except for one new name
    # witnessed by a rejected call. Check the entire phrase together.
    marker = Eq(at(V("word"), 1), L("?"))
    gaps = FilterList(IndexedMap(words, "word", "i", IfThenElse(marker, V("i"), L(None))), "j", present(V("j")))
    inputs = get(V("role"), "inputs")
    supplies = And(Eq(get(V("role"), "index"), V("i")), Gt(Count(inputs), L(0)))
    source_slot = at(get(at(FilterList(V("roles"), "role", supplies), 0), "inputs"), 0)
    slots = IndexedMap(words, "word", "i", IfThenElse(marker, source_slot, L(None)))
    known = Not(Exists(V("gaps"), "g", Not(present(at(V("slots"), V("g"))))))
    lessons = N("practice", "binding_example")
    same = And(Eq(A("ex", "isolate"), L(True)), Eq(A("ex", "groups"), V("given")),
               Eq(A("ex", "result_groups"), A("sample", "result_groups")))
    keyword = present(V("argument"))
    supplied = IfThenElse(keyword, calls.supplies_argument(learned), known)
    stored = learned("forwarding")
    possible = And(supplied, Gt(Count(V("gaps")), L(0)), Lte(Count(V("gaps")), L(3)),
                   Not(present(learned("span"))), Not(present(learned("exchange"))),
                   Or(present(stored), Not(Exists(lessons, "ex", Not(same)))))
    readings = A("utterance", "readings")
    row, start = V("reading"), V("start")
    fields, groups = get(row, "fields"), get(row, "groups")
    end = Plus(start, Minus(Count(learned("before")), learned("length")))
    compatible, relative, expected = contained_layout(fields, groups, V("given"))
    shape = Slice(learned("before"), learned("length"), L(None))
    part = Slice(fields, start, end)
    slot = at(V("slots"), V("i"))
    fill = Vec(L("word"), IfThenElse(present(slot), at(at(V("case"), slot), 1), get(V("argument"), "keyword")))
    phrase = IndexedMap(words, "word", "i", IfThenElse(marker, fill, V("word")))
    valid = And(Not(Exists(V("gaps"), "g", Not(plain(at(at(V("phrase"), V("g")), 1))))),
                Let("combined", concat(V("phrase"), V("case")), fits(V("given"), get(row, "subject"))))
    # Terminal observations preserve the line breaks in tokens and gaps.
    breaks = Sum(Slice(fields, L(0), start), "field", {
        "type": "StrCount", "text": at(V("field"), 1), "sub": L("\n")})
    path = IfThenElse(present(get(source, "files")), get(row, "path"), get(source, "path"))
    context = get(row, "context")
    signature = And(Eq(at(context, 0), L("parameters")), Eq(at(context, 1), L("function_definition")))
    owner = Vec(at(get(row, "subject"), 1), at(get(row, "origin"), 0))
    candidate = record(path=path, line=Plus(get(row, "line"), breaks), index=V("row_index"),
                       owner=IfThenElse(Or(signature, keyword), owner, L(None)), origin=get(row, "origin"),
                       start=start, end=end, phrase=V("phrase"))
    offer = bind(("case", part), ("phrase", phrase), IfThenElse(valid, candidate, L(None)))
    matches = And(Lte(end, Count(fields)), Covers(shape, part), Eq(relative, V("expected")))
    starts = Sort(MapList(MapSet(groups, "child", at(V("child"), 0)), "k", V("k")))
    seen = MapList(starts, "start", IfThenElse(matches, offer, L(None)))
    inside = Eq(Count(missing_roles(get(row, "context"))), L(0))
    declaration = And(Eq(at(context, 0), L("function_definition")), Eq(at(context, 1), L("module")),
                      calls.owns(owner))
    valid_site = And(compatible, inside, Or(Not(keyword), declaration))
    row_matches = IfThenElse(valid_site, FilterList(seen, "hit", present(V("hit"))), Vec())
    rows = IndexedMap(readings, "reading", "row_index", row_matches)
    hits = {"type": "Fold", "source": rows, "var_name": "hits", "acc_name": "all_hits",
            "init": Vec(), "body": concat(V("all_hits"), V("hits"))}
    plan = record(status=L("locate"), index=at(V("gaps"), 0), regions=V("regions"),
                  lines=MapList(readings, "reading", get(row, "line")), coverage=Vec(source, source))
    transfer = practice_forwarding.regions(words, readings, lessons, stored, path, owner, declaration, inside,
                                           plain, shift)
    # For a shared request prefer an exact reading at each definition.
    # Preserve document order even if just one requires a wider window.
    done = get(V("seen"), "index")
    occupied = Exists(V("ordinary"), "seen", Eq(done, get(V("extra"), "index")))
    others = FilterList(V("more"), "extra", Not(occupied))
    both = concat(V("ordinary"), others)
    ordered = IfThenElse(Gt(get(at(V("both"), 0), "index"), get(at(V("both"), 1), "index")),
                         {"type": "Reverse", "seq": V("both")}, V("both"))
    expanded = Let("both", both, ordered)
    joint = present(get(V("argument"), "owners"))
    enough = And(Not(joint), Gt(Count(V("ordinary")), L(0)))
    more = Let("more", transfer, IfThenElse(joint, expanded, V("more")))
    extended = Let("ordinary", IfThenElse(present(stored), Vec(), hits), IfThenElse(enough, V("ordinary"), more))
    scan = bind(("expected", expected), ("regions", extended),
                IfThenElse(Gt(Count(V("regions")), L(0)), plan, record(status=L("no_word"))))
    return bind(("roles", roles()), ("argument", calls.ARGUMENT), ("gaps", gaps), ("slots", slots),
                ("sample", Pick(lessons)),
                ("given", A("sample", "groups")), IfThenElse(possible, scan, record(status=L("unsupported_word"))))


def heard_at(region, failures, count):
    # A default is declared outside the method body. For parameter
    # lessons require a visited line belonging to that code object alone.
    # Neither a same-named method nor a nested function can stand in.
    path, owner = get(region, "path"), get(region, "owner")
    lines = get(V("failure"), "lines")
    table = {"type": "DictGet", "dict": TABLES, "key": path}
    owners = {"type": "DictGet", "dict": V("table"), "key": ToJsonString(V("line"))}
    specific = Let("owners", owners, And(Eq(Count(V("owners")), L(1)), Eq(at(V("owners"), 0), owner)))
    called = Let("table", table, Exists(lines, "line", specific))
    hit = IfThenElse(present(owner), called, In(get(region, "line"), lines))
    visit = And(Eq(path, get(V("failure"), "path")), hit)
    ordinary = And(Eq(Count(FilterList(failures, "failure", visit)), count), framed(region, failures))
    return IfThenElse(present(calls.ARGUMENT), calls.declared_here(region), ordinary)


def joined(plan, origin, expense, over, twice):
    # For a second, different instruction, the failed attempt has
    # already established the caller. Keep that exact proposal at
    # its original address. Only the receiver may supply the new one.
    hit = at(V("matches"), 0)
    previous = Let("survey", A("utterance", "comparison"), A("survey", "previous_comparison"))
    proof = A("prior", "probe")
    original = get(A("earlier", "word_plan"), "region")
    fresh = And(Eq(Count(V("matches")), L(1)), present(previous), present(get(hit, "forwarding")))
    supplied = And(present(get(original, "forwarding")), Eq(get(original, "path"), get(hit, "path")),
                   Eq(get(original, "phrase"), get(proof, "instruction")),
                   Not(Eq(get(original, "phrase"), get(hit, "phrase"))),
                   Eq(at(get(hit, "owner"), 0), get(proof, "receiver")), calls.declared_here(original))
    sorted_pair = IfThenElse(Gt(get(original, "index"), get(hit, "index")), Vec(hit, original), Vec(original, hit))
    combined = bind(("prior", previous), ("earlier", get(proof, "cue")), IfThenElse(supplied, sorted_pair, L(None)))
    sites, item = V("sites"), V("region")
    first, second = at(sites, 0), at(sites, 1)
    phrase = get(hit, "phrase")
    keys = MapSet(sites, "region", get(item, "owner"))
    exact = And(Eq(Count(sites), L(2)), Eq(Count(keys), L(2)),
                Or(present(V("carried_pair")), Eq(phrase, get(second, "phrase"))))
    positions = MapList(sites, "region", get(item, "index"))
    members = MapList(sites, "region", get(origin, "location"))
    lines = MapList(sites, "region", get(item, "line"))
    bundle = record(phrase=phrase, members=sites)
    position = IfThenElse(Eq(first, hit), L(0), L(1))
    location = record(word=get(at(V("parts"), position), "word"), path=get(first, "path"), lines=lines,
                      failed=Count(V("failed")), members=V("parts"))
    index = get(plan, "index")
    entry = record(word=at(at(phrase, index), 1), positions=positions, location=location, region=bundle)
    ready = Let("parts", members,
                record(status=L("compare"), words=Vec(get(location, "word")), index=index, input=index,
                       count=L(1), cost=V("cost"), order=twice(Vec(phrase)), parent=V("parent"),
                       failures=V("failures"), lines=get(plan, "lines"), origins=Vec(entry),
                       region=bundle, location=location))
    result = choose((Not(exact), record(status=L("no_coverage"), cost=L(2))),
                    (over(V("cost")), record(status=L("over_budget"), cost=V("cost"))), default=ready)
    return bind(("carried_pair", IfThenElse(fresh, combined, L(None))),
                ("sites", IfThenElse(present(V("carried_pair")), V("carried_pair"), V("matches"))),
                ("cost", Plus(L(2), expense(sites))), result)


def locate(plan, over, twice, expense, compare_bindings):
    # Multiple regions need explicit permission, separate completed
    # instructions and a reservation covering every alternative.
    heard = heard_at(V("region"), V("failures"), Count(V("failed")))
    supported = FilterList(get(plan, "regions"), "region", heard)
    n, region = Count(V("matches")), V("region")
    phrase, line = get(region, "phrase"), get(region, "line")
    index = get(plan, "index")
    label = {"type": "Join", "separator": L(" "), "items": MapList(phrase, "word", at(V("word"), 1))}
    lines = MapList(V("matches"), "hit", get(V("hit"), "line"))
    summary = record(candidates=Slice(lines, L(0), L(8)), failed=Count(V("failed")))
    where = dict(word=V("label"), path=get(region, "path"), lines=Vec(line), failed=Count(V("failed")))
    flow = get(region, "forwarding")
    detail = record(after=get(flow, "previous"), receiver=get(flow, "receiver"))
    param = get(flow, "parameter")
    location = choose((present(param), record(**where, owner=get(region, "owner"), parameter=param)),
                      (present(flow), record(**where, owner=get(region, "owner"), forwarding=detail)),
                      (present(get(region, "owner")), record(**where, owner=get(region, "owner"))),
                      default=record(**where))
    origin = Let("label", label,
                 record(word=at(at(phrase, index), 1), positions=Vec(get(region, "index")), location=location,
                        region=region))
    # Two shared readings. Each region keeps one baseline and one
    # changed snapshot in both passes. There is no pair expansion.
    cost = Plus(L(2), Times(L(4), n))
    distinct = Eq(Count(MapSet(V("matches"), "region", phrase)), n)
    status = choose((Eq(n, L(0)), L("no_coverage")),
                    (And(Gt(n, L(1)), Not(compare_bindings)), L("ambiguous_region")),
                    (Gt(n, L(8)), L("too_many_regions")),
                    (Not(distinct), L("ambiguous_region")),
                    (over(cost), L("over_budget")), default=L("compare"))
    blocked = record(status=V("reason"), count=n, cost=IfThenElse(Eq(V("reason"), L("over_budget")), cost, L(2)),
                     location=summary)
    labels = MapList(V("origins"), "o", get(get(V("o"), "location"), "word"))
    first = at(V("origins"), 0)
    compare = Let("origins", MapList(V("matches"), "region", origin),
                  record(status=L("compare"), words=labels, index=index, input=index, count=n,
                         cost=cost, order=twice(MapList(V("matches"), "region", phrase)),
                         parent=V("parent"), failures=V("failures"), lines=get(plan, "lines"), origins=V("origins"),
                         location=IfThenElse(Eq(n, L(1)), get(first, "location"), summary),
                         region=IfThenElse(Eq(n, L(1)), get(first, "region"), L(None))))
    ordinary = Let("reason", status, IfThenElse(Eq(V("reason"), L("compare")), compare, blocked))
    both = joined(plan, origin, expense, over, twice)
    shared = present(get(calls.ARGUMENT, "owners"))
    return Let("matches", supported, IfThenElse(shared, both, ordinary))


def matches_window(region, option, window):
    doc = A("request", "document")
    index = get(option, "index")
    file = at(get(doc, "sources"), index)
    path = IfThenElse(present(get(doc, "files")), get(at(get(doc, "files"), file), "path"), get(doc, "path"))
    return And(Eq(A("request", "within"), L(True)), Eq(get(region, "index"), index), Eq(get(region, "path"), path),
               Or(Not(present(get(region, "owner"))), Eq(at(get(doc, "origins"), index), get(region, "origin"))),
               Eq(get(region, "start"), get(window, "start")), Eq(get(region, "end"), get(window, "end")))


def same_region(plan, option, window):
    region = get(plan, "region")
    members = get(region, "members")
    anywhere = Exists(members, "member", matches_window(V("member"), option, window))
    return IfThenElse(present(members), anywhere, matches_window(region, option, window))


def scoped(entry, options, *, measured=False):
    members = get(get(entry, "region"), "members")
    option, region = V("item"), V("member")
    window = get(option if measured else get(option, "proposal"), "window")
    checks = ZipWith(members, options, "member", "item", matches_window(region, option, window))
    return And(Eq(Count(options), L(2)), Eq(Count(members), L(2)), Not(In(L(False), checks)))


def permitted(plan, options):
    # Before any test, prevent the completed phrase from reaching
    # another occurrence or multiple locations.
    first = at(options, 0)
    check = same_region(plan, first, get(get(first, "proposal"), "window"))
    one = Or(Eq(Count(options), L(0)), And(Eq(Count(options), L(1)), check))
    return IfThenElse(present(get(get(plan, "region"), "members")), scoped(plan, options), one)


def grounded(plan, selected, entry):
    windows = A("request", "windows")
    item = at(windows, 0)
    single = And(Eq(Count(windows), L(1)), Eq(selected, Vec(get(item, "index"))),
                 heard_at(get(entry, "region"), get(plan, "failures"), Count(get(get(plan, "parent"), "failed"))),
                 same_region(entry, item, get(item, "window")))
    members = get(get(entry, "region"), "members")
    witnessed = Not(Exists(members, "member", Not(calls.declared_here(V("member")))))
    indices = Vec(get(at(members, 0), "index"), get(at(members, 1), "index"))
    pair = And(Eq(selected, indices), witnessed, scoped(entry, windows, measured=True))
    return IfThenElse(present(members), pair, single)
