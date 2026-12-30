"""Offline terms for explaining failures with measured single and paired changes."""
from scripts.practice_seed_lib import at, bind, concat, get, record
from scripts.track_i_seed_lib import (
    And, Append, Count, Eq, Exists, FilterList, Gt, IfThenElse, In, L, MapList, MapSet, Not, Or, V, Vec,
)


def explain(failed, singles, pairs):
    # For one original failure, a pair gives no extra evidence if
    # either of its members already sufficed on its own. Two remaining
    # explanations cannot be distinguished by these measurements.
    row = V("witness")
    remaining = get(row, "failed")
    clean = Not(Exists(remaining, "loss", Not(In(V("loss"), V("original_losses")))))
    repaired = Not(In(V("problem"), remaining))
    fixes = FilterList(V("clean_singles"), "witness", repaired)
    smaller = Exists(get(row, "sites"), "site", In(V("site"), V("sufficient")))
    linked = FilterList(V("clean_pairs"), "witness", And(repaired, Not(smaller)))
    explanation = bind(
        ("fixes", fixes),
        ("sufficient", MapSet(V("fixes"), "witness", at(get(row, "sites"), 0))),
        ("witnesses", concat(V("fixes"), linked)),
        IfThenElse(Eq(Count(V("witnesses")), L(1)),
                   record(check=V("problem"), sites=get(at(V("witnesses"), 0), "sites")), L(None)))
    return bind(("original_losses", failed),
                ("clean_singles", FilterList(singles, "witness", clean)),
                ("clean_pairs", FilterList(pairs, "witness", clean)),
                MapList(V("original_losses"), "problem", explanation))


def required(singles, reasons):
    # Keep the stable order and identity of the measured singletons.
    site = at(get(V("single"), "sites"), 0)
    needed = Exists(reasons, "reason", In(site, get(V("reason"), "sites")))
    return MapList(FilterList(singles, "single", needed), "single", site)


def remaining(sites):
    # Include the entire set. The empty set, every singleton and every
    # cross-step pair have already been measured. Called only within
    # the size bound, after checking all ranges are mutually disjoint.
    extra = MapList(V("subsets"), "subset", Append(V("subset"), V("site")))
    power = {"type": "Fold", "source": sites, "var_name": "site", "acc_name": "subsets",
             "init": Vec(Vec()), "body": concat(V("subsets"), extra)}
    subset = V("subset")
    same = Eq(get(at(subset, 0), "step"), get(at(subset, 1), "step"))
    missing = Or(Gt(Count(subset), L(2)), And(Eq(Count(subset), L(2)), same))
    return FilterList(power, "subset", missing)


def unchanged(original, singles, combined, selected):
    # A changed check can appear only in combination. Compare every
    # observed group with the same group minus this one placement.
    # The smaller measurement must exist and agree on the failed names.
    row = V("outcome")
    group = get(row, "sites")
    failures = get(row, "failed")
    site = V("candidate")

    def key(sites, failed):
        return Vec(MapSet(sites, "s", V("s")), MapSet(failed, "f", V("f")))

    empty = record(sites=Vec(), failed=original)
    known = MapSet(Append(V("observations"), empty), "outcome", key(group, failures))
    neighbours = FilterList(V("observations"), "outcome", In(site, group))
    smaller = FilterList(group, "member", Not(Eq(V("member"), site)))
    differs = Not(In(key(smaller, failures), V("known")))
    silent = And(Not(In(site, selected)), Gt(Count(V("nearby")), L(0)),
                 Not(Exists(V("nearby"), "outcome", differs)))
    question = bind(("candidate", at(get(V("single"), "sites"), 0)), ("nearby", neighbours),
                    IfThenElse(silent, record(site=site, comparisons=Count(V("nearby"))), L(None)))
    return bind(("singles", singles), ("observations", concat(V("singles"), combined)), ("known", known),
                FilterList(MapList(V("singles"), "single", question), "q", Not(Eq(V("q"), L(None)))))
