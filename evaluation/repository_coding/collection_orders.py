"""Independently partition one-comparison projections by their observable results."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from itertools import combinations, product
import operator
from pathlib import Path

from scripts.measure_ocelot_utilisation import checked_values
from scripts.practice_collections import witness_inputs
from substrate.world_adapter import WorldAdapter
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


def layouts():
    for zipped, width in ((False, 1), (False, 2), (False, 3), (True, 2)):
        for kinds in product(("text", "integer"), repeat=width):
            for scalars in range(2 if zipped else 3):
                fields = list(zip("abc", kinds))
                args = (["xs", "ys"] if zipped else ["rows"]) + list("pq"[:scalars])
                yield args, dict(fields=fields, zipped=zipped), fields + [(k, "integer") for k in "pq"[:scalars]]


def programs(width, numbers):
    for field in range(width):
        yield field, None, None, None
        for i, j in combinations(numbers, 2):
            if i < width:
                for op in (operator.lt, operator.gt, operator.ne, operator.eq, operator.le, operator.ge):
                    yield field, op, i, j


def predict(program, values):
    field, op, i, j = program
    return values[field] if op is None or op(values[i], values[j]) else None


def rows(schema, n):
    return list(product(*(range(n) if kind == "integer" else [name] for name, kind in schema)))


def pack(row, width, zipped):
    if zipped:
        return [[row[0]], [row[1]], *row[2:]]
    return [[row[0] if width == 1 else list(row[:width])], *row[width:]]


def classes(points, choices):
    signatures = defaultdict(list)
    for i, program in enumerate(choices):
        signatures[tuple(predict(program, row) for row in points)].append(i)
    return list(signatures.values())


def additional(schema, config, program):
    width = len(config["fields"])
    for n in range(6):
        # Unseen values, repeated rows, empty and unequal lengths.
        data = [[(7 * i + k * k + k * n) % 11 - 6 if kind == "integer" else "xyz"[k % 3]
                 for k, (_, kind) in enumerate(schema)] for i in range(n)]
        constants = [n - 3, 2 - n][:len(schema) - width]
        if data:
            data.append(data[0])
        selected = [v for row in data if (v := predict(program, row[:width] + constants)) is not None]
        if config["zipped"]:
            columns = [[row[k] for row in data] for k in range(2)]
            columns[n % 2].append(columns[n % 2][0] if data else ("u" if schema[n % 2][1] == "text" else -3))
        else:
            columns = [[row[0] if width == 1 else row[:width] for row in data]]
        yield (*columns, *constants), tuple(selected) if config["tuple"] else selected


def exercise(args, config, schema, probes, values, choices):
    errors = []
    for i, program in enumerate(choices):
        examples = [dict(inputs=data, output=[] if v is None else [v])
                    for data, v in zip(probes, (predict(program, row) for row in values), strict=True)]
        # With no integers there is only one witness. The teaching
        # protocol still requires two distinct demonstrations.
        if len(examples) == 1:
            examples.append(dict(inputs={k: [] for k in args}, output=[]))
        with closing(WorldAdapter(seeds=())) as world:
            result = world.learn_function("projection", args, examples, collection=config)
            if not (result["search"] and result["search"]["tested"] == len(choices) and result["search"]["matches"] == 1
                    and result["status"] == "draft" and result["validation"]["count"] == len(examples)
                    and checked_values(world, result["request_id"], additional(schema, config, program))):
                errors.append(dict(program=i, status=result["status"], search=result["search"]))
    return errors


def evaluate():
    counts = Counter()
    outcomes = []
    failures = []
    for args, config, schema in layouts():
        width = len(config["fields"])
        numbers = [i for i, (_, kind) in enumerate(schema) if kind == "integer"]
        choices = list(programs(width, numbers))
        # Every weak ordering of k integer inputs is represented on k ranks.
        ranks = rows(schema, max(2, len(numbers)))
        bits = rows(schema, 2)
        expected = [dict(zip(args, pack(row, width, config["zipped"]), strict=True)) for row in bits]
        with closing(WorldAdapter(seeds=())) as world:
            trial = world.s.add_node("FunctionTrial", dict(collection=config, parameters=args))
            actual = world.inner.evaluate(witness_inputs(), {"trial": trial})
        require(actual == expected, f"unexpected questions for {schema!r}")
        groups = classes(ranks, choices)
        require(classes(bits, choices) == groups, f"missed a distinction on {schema!r}")
        for group in groups:
            if len(group) > 1:
                left, right = (choices[i] for i in group)
                require(left[1:] == right[1:] and left[1] == operator.eq and left[2:] == (left[0], right[0]),
                        "different programs coincide on every ordering")
        counts.update(layouts=1, programs=len(choices), distinct=len(groups), witness_rows=len(bits),
                      rank_rows=len(ranks), equality_aliases=len(choices) - len(groups))
        outcomes.append((args, config, groups))
        for as_tuple in (False, True):
            spec = dict(config, tuple=as_tuple)
            errors = exercise(args, spec, schema, actual, bits, choices)
            counts.update(lessons=len(choices), passed=len(choices) - len(errors))
            if errors:
                failures.append(dict(parameters=args, config=spec, errors=errors))
        print(args, config, counts["passed"], counts["lessons"], flush=True)
    return dict(counts=counts, partitions=digest(outcomes), failures=failures, extra_cases_per_lesson=6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(write(parser.parse_args().output, evaluate()))
