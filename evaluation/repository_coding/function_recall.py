"""Check recall against independent ordered projections and a known SDK caller."""
import argparse
from collections import Counter
from contextlib import closing
import operator
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.measure_ocelot_utilisation import checked_values
from substrate.world_adapter import WorldAdapter
from substrate_rs import NodeID
from . import collection_examples as sdk, collection_orders as orders
from .repair.fixtures import write
from .run import environment, execute, require
from .transfer.inputs import digest


def teaching(args, config, schema, program):
    width = len(config["fields"])

    def item(row):
        inputs = orders.pack(row, width, config["zipped"])
        result = orders.predict(program, row)
        return dict(inputs=dict(zip(args, inputs, strict=True)), output=[] if result is None else [result])

    shown = [item(row) for row in orders.rows(schema, 2)]
    if len(shown) == 1:
        shown.append(dict(inputs={k: [] for k in args}, output=[]))
    # The largest layout has 32 ordered witnesses. Hold out one so
    # the separate confirmation still fits the public input budget.
    if len(shown) == 32:
        fresh = shown.pop()
    else:
        fresh = item(tuple(3 * i - 8 if kind == "integer" else "again" for i, (_, kind) in enumerate(schema)))
    return shown, fresh


def caller(args, config, program):
    # Apart from an explicit marker and the operand order, the learner
    # sees no part of the expected answer. Use a different argument
    # order in the surrounding function.
    names = ["first", "second", "third"][:len(args)]
    declaration = f"def use({', '.join(reversed(names))}):\n    return "
    source = declaration + f"pick({', '.join(names)})\n"
    field, op, left, right = program
    if op == operator.eq and field == right:
        field = left
    width = 2 if config["zipped"] else 1
    data = f"zip({names[0]}, {names[1]})" if config["zipped"] else names[0]
    row = [key for key, _ in config["fields"]]
    columns = row + names[width:]
    expr = f"{row[field]} for {', '.join(row)} in {data}"
    if op:
        symbol = {operator.eq: "==", operator.ne: "!=", operator.lt: "<", operator.gt: ">",
                  operator.le: "<=", operator.ge: ">="}[op]
        expr += f" if {columns[left]} {symbol} {columns[right]}"
    body = f"tuple({expr})" if config["tuple"] else f"[{expr}]"
    return source, declaration + body + "\n"


def materialize(folder, path, source, result):
    target = folder / path
    target.write_text(source)
    execute(folder, {}, ["git", "apply", "--no-index", "-"], data=result["patch"].encode())
    return target.read_text()


def one(folder, args, config, schema, program):
    shown, fresh = teaching(args, config, schema, program)
    source, expected = caller(args, config, program)
    with TemporaryDirectory(dir=folder) as tmp:
        saved = Path(tmp) / "confirmed"
        with closing(WorldAdapter(seeds=())) as world:
            draft = world.learn_function("pick", args, shown, collection=config)
            key, = draft["lesson_ids"]
            check = world.challenge_function(key, [fresh])
            if check["status"] != "confirmed":
                return dict(status=check["status"], draft=draft["status"], given=len(shown))
            world.save(saved)
        with closing(WorldAdapter.load(saved)) as world:
            for rule in ("function_project", "function_search"):
                require(world.inner.remove_rule(world.inner.rule_names().index(rule)), "missing search rule")
            result = world.recall_function(key, path="call.py", working=source, target_site=2)
            require(result["status"] == "recalled" and result["search"]["tested"] == 0, "did not reuse the program")
            require(result["validation"] == check["validation"] and result["source"] == check["source"]
                    and result["previous_request"] == check["request_id"]
                    and world.s.node(NodeID(key))["attrs"]["current"] == NodeID(check["request_id"]), "moved lesson")
            cases = list(orders.additional(schema, config, program))
            require(checked_values(world, result["request_id"], cases), "wrong native result")
    changed = materialize(folder, "call.py", source, result)
    # Execute only the exact fixed expression computed independently above.
    require(changed == expected, f"unexpected patch for {program!r} in {config!r}\n{changed}\n{expected}")
    ns = {"__builtins__": {"tuple": tuple, "zip": zip}}
    exec(compile(changed, "call.py", "exec"), ns)
    for inputs, correct in cases:
        actual = ns["use"](*reversed(inputs))
        require(type(actual) is type(correct) and actual == correct, "incorrect caller result")
    return dict(status="recalled", given=len(shown), preview=digest(changed), cases=digest(cases),
                search=check["search"]["tested"], rechecked=result["validation"]["count"])


def grid(folder):
    totals = Counter()
    failures, measured = [], []
    for args, config, schema in orders.layouts():
        ints = [i for i, (_, kind) in enumerate(schema) if kind == "integer"]
        choices = list(orders.programs(len(config["fields"]), ints))
        for form in (False, True):
            spec = dict(config, tuple=form)
            group = []
            for i, program in enumerate(choices):
                result = one(folder, args, spec, schema, program)
                totals.update(lessons=1, demonstrations=result["given"], confirmations=1)
                totals[result["status"]] += 1
                if result["status"] != "recalled":
                    failures.append(dict(args=args, spec=spec, number=i, **result))
                else:
                    totals.update(tested_at_confirmation=result["search"], rechecked=result["rechecked"],
                                  native_cases=6, python_cases=6, new_labels=0, tested_at_recall=0)
                group.append(result)
            measured.append((args, spec, digest(group)))
        print(args, config["fields"], totals["lessons"], totals["recalled"], flush=True)
    return dict(counts=totals, evidence=digest(measured), failures=failures)


def boundary(sdk_tree, inclusive, check):
    # Give both teachers the same name, input layout and new caller.
    # They differ on the treatment of equality in their examples.
    point = dict(sdk.CASES[0]["inputs"], cap=3)
    label = ["bay"] if inclusive else []
    fresh = dict(inputs=dict(layouts=["ink", "red", "wax"], ends=[4, 0, 5], cap=4),
                 output=["ink", "red"] if inclusive else ["red"])
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        saved = folder / "confirmed"
        with closing(WorldAdapter(seeds=())) as agent:
            start = agent.learn_function("finished", sdk.PARAMS, sdk.CASES[:2], collection=sdk.CONFIG, probes=[point])
            key, = start["lesson_ids"]
            require(start["question"]["inputs"] == point, "different question")
            draft = agent.answer_function(start["request_id"], label)
            require(draft["status"] == "draft", "expected a draft")
            approval = agent.challenge_function(key, [fresh])
            require(approval["status"] == "confirmed", "expected the same program on a fresh input")
            agent.save(saved)
        reviewed, gap = sdk.prepare(folder, sdk_tree)
        gap = gap.removesuffix("\n\ndef finished(layouts, ends, cap):\n    return ()\n")
        site = dict(path=sdk.MODULE, working=gap, target_site="301:38")
        with closing(WorldAdapter.load(saved)) as agent:
            out = agent.recall_function(key, **site)
            require(out["status"] == "recalled" and out["validation"]["count"] == 4, "expected recall")
            points = list(sdk.fresh(inclusive))
            require(checked_values(agent, out["request_id"], points), "wrong unseen results")
        actual = materialize(folder, sdk.MODULE, gap, out)
        expected = reviewed.replace("layouts, ends)\n                                           if end",
                                    "layouts, ends) if end")
        variant = expected if inclusive else expected.replace("if end <= cap", "if end < cap")
        require(actual == variant, "outside the two reviewed variants")
        grade = dict(correct_for_sdk=actual == expected, fresh=len(points), labels=4, new_labels=0,
                     rechecked=out["validation"]["count"], tested=out["search"]["tested"],
                     earlier_tested=approval["search"]["tested"], marker=site["target_site"],
                     source=out["source"], changed=digest(actual))
        if check:
            env = environment(folder)
            env["PYTHONPATH"] = str(folder / "python")
            grade["suite"] = sdk.suite(folder, env, actual)
        return grade


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", help="also run the two known SDK variants")
    args = parser.parse_args()
    grades = {key: boundary(args.sdk, flag, args.check) for key, flag in (("inclusive", True), ("strict", False))}
    print(grades, flush=True)
    with TemporaryDirectory() as tmp:
        results = grid(Path(tmp))
    print(write(args.report, dict(sdk_revision=sdk.REVISION, sdk=grades, projections=results)))


if __name__ == "__main__":
    main()
