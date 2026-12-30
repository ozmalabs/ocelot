"""Graph terms for choosing an observation by the bindings it can explain."""
from scripts import practice_extensions, practice_layout, practice_scope
from scripts.practice_seed_lib import at, bind, concat, get, record
from scripts.practice_units import NEED
from scripts.track_i_seed_lib import (
    A, And, Argmax, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, Let, Lte, MapList,
    MapSet, Minus, Not, PAntiUnifyWitness, Plus, Sort, Sum, V, Vec, ZipWith,
)


def complete(options, observations):
    name = get(V("option"), "unit")
    trials = get(V("reading"), "variants")
    positions = MapList(get(V("trial"), "pairs"), "sample", get(V("sample"), "index"))
    opened = get(V("trial"), "opened")
    depth = IfThenElse(Eq(opened, L(None)), L(True), Eq(Count(opened), get(V("trial"), "depth")))
    missing = Not(And(depth, Eq(positions, get(V("option"), "indices"))))
    received = And(Eq(get(V("reading"), "unit"), name), Gt(Count(trials), L(0)),
                   Eq(Count(trials), Count(MapSet(trials, "trial", get(V("trial"), "unit")))),
                   Not(Exists(trials, "trial", missing)))
    valid = ZipWith(options, observations, "option", "reading", received)
    return And(Eq(Count(options), Count(observations)), Not(Exists(valid, "ok", Not(V("ok")))))


def rate(layout, columns, sources, constant, frame_explains):
    # Use the same witness paths and typed source check as induction.
    # Each varying output must be explainable in every pair. A narrower
    # reading cannot win by hiding a variable which would be discarded.
    pair, records = V("sample"), V("training")
    old, new = get(pair, "before"), get(pair, "after")
    shapes = MapSet(records, "sample", Vec(layout(old), layout(new), get(pair, "named")))
    change = And(Gt(Count(old), L(0)), Gt(Count(new), L(0)), Lte(Count(old), L(128)), Lte(Count(new), L(128)),
                 Not(Eq(old, new)))
    aligned = And(Eq(Count(shapes), L(1)), Not(Exists(records, "sample", Not(change))))
    prior, result = at(V("left"), 0), at(V("right"), 0)
    # Require an observed named part shared by all the input records.
    # Punctuation or an empty separator alone cannot identify the job.
    cue = Exists(get(at(records, 0), "named"), "slot",
                 And(Gt(Count(prior), V("slot")), Lte(L(0), V("slot")), constant(at(prior, V("slot")))))
    targets = MapList(columns("right"), "pos", sources(V("inputs"), V("pos"), "after", linked=True))
    dropped = Not(Exists(V("routes"), "r", In(V("src"), V("r"))))
    direct = And(Not(Exists(V("inputs"), "src", dropped)),
                 Not(Exists(V("routes"), "r", Eq(Count(V("r")), L(0)))))
    supported = And(cue, Gt(Count(V("inputs")), L(0)), IfThenElse(V("direct"), L(True), frame_explains(prior)))
    spans = get(V("option"), "occurrences")
    index = get(pair, "index")
    # A whole field can conceal repeated uses of a varying input.
    # Preserve those equalities when the expanded observation still
    # explains the same changes. Exclude punctuation and separators.
    repeated = Gt(Count(FilterList(V("route"), "source", In(V("source"), get(at(records, 0), "named")))), L(1))
    aliases = Exists(V("routes"), "route", repeated)

    def width(side):
        interval = at(at(spans, side), index)
        return Minus(at(interval, 1), at(interval, 0))

    rating = record(unit=get(V("trial"), "unit"), depth=get(V("trial"), "depth"),
                    opened=get(V("trial"), "opened"), separators=get(V("preserved"), "separators"),
                    value_kinds=get(V("preserved"), "value_kinds"),
                    examples=Count(records), size=get(V("option"), "size"),
                    direct=IfThenElse(V("direct"), L(1), L(0)),
                    aliases=IfThenElse(aliases, L(1), L(0)),
                    pattern=prior, routes=V("routes"), indices=get(V("option"), "indices"), root=get(V("option"), "unit"),
                    width=Sum(records, "sample", Plus(width(0), width(1))), fields=Plus(Count(prior), Count(result)),
                    evidence=Vec(spans, MapList(records, "sample", Vec(old, new, get(pair, "named"))),
                                 get(V("preserved"), "separators"), get(V("preserved"), "value_kinds")))
    bindings = bind(
        ("left", PAntiUnifyWitness(MapList(records, "sample", old))),
        ("right", PAntiUnifyWitness(MapList(records, "sample", new))),
        ("inputs", columns("left")), ("routes", targets), ("direct", direct),
        IfThenElse(supported, rating, L(None)))
    pairs = get(V("trial"), "pairs")
    return bind(("preserved", practice_layout.inspect(pairs)),
                ("training", IfThenElse(Eq(V("preserved"), L(None)), pairs, get(V("preserved"), "pairs"))),
                IfThenElse(aligned, bindings, L(None)))


def select(best, layout, columns, sources, constant, frame_explains, residual):
    options, readings = get(A("view", "selection"), "options"), A("view", "observations")
    candidates = MapList(get(V("reading"), "variants"), "trial",
                         rate(layout, columns, sources, constant, frame_explains))
    ratings = ZipWith(options, readings, "option", "reading", candidates)
    rows = {"type": "Fold", "source": ratings, "var_name": "group", "acc_name": "all", "init": Vec(),
            "body": concat(V("all"), V("group"))}
    distinct = MapSet(V("finalists"), "item", get(V("item"), "evidence"))
    names = Sort(MapList(V("finalists"), "item", get(V("item"), "unit")))
    selected = record(status=L("selected"), unit=at(V("names"), 0), alternatives=V("names"), structures=L(True),
                      examples=get(V("top"), "examples"), fields=get(V("top"), "fields"),
                      size=get(V("top"), "size"), width=get(V("top"), "width"))
    selected = practice_layout.include(selected, V("top"))
    # Keep an explanation by whole fields whenever one exists.
    # Questions about role membership alone cannot settle a tie
    # between two different text boundaries.
    whole = Eq(get(V("top"), "direct"), L(1))
    choice = IfThenElse(whole, selected, {"type": "DictMerge", "a": selected, "b": record(frame=L(True))})
    tie = IfThenElse(whole, practice_scope.inspect(), record(status=L("ambiguous_unit"), alternatives=V("names")))
    ranked = bind(
        ("bound", best(V("rated"), "direct", Argmax)),
        ("many", best(V("bound"), "examples", Argmax)), ("small", best(V("many"), "width")),
        ("faithful", best(V("small"), "aliases", Argmax)),
        ("compact", best(V("faithful"), "fields")), ("finalists", best(V("compact"), "depth")),
        ("names", names), ("top", at(V("finalists"), 0)),
        IfThenElse(Eq(Count(distinct), L(1)),
                   practice_extensions.inspect(practice_scope.coincident(choice, whole), residual), tie))
    rated = FilterList(rows, "item", Not(Eq(V("item"), L(None))))
    return IfThenElse(complete(options, readings),
                      Let("rated", rated, IfThenElse(Gt(Count(V("rated")), L(0)), ranked, NEED)), NEED)
