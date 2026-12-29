"""Cost of asking one question. Use the same script on both revisions."""
from contextlib import closing
import json
from time import perf_counter, process_time

from substrate.world_adapter import WorldAdapter


def main():
    for count, literals in [(3, []), (2, [-3, 7]), (3, [-3, 7]), (3, [-3, 7, 17])]:
        names = list("xyz"[:count])
        examples = [dict(inputs=dict(zip(names, row)), output=label)
                    for row, label in [((-6, -4, 17), True), ((9, 2, -3), False)]]
        with closing(WorldAdapter(seeds=())) as world:
            start, clock = perf_counter(), process_time()
            response = world.learn_function("fits", names, examples, predicate=True, choices=literals)
            cpu, elapsed = process_time() - clock, perf_counter() - start
            print(json.dumps(dict(parameters=count, boundaries=literals, question=response["question"],
                                  cpu=round(cpu, 4), wall=round(elapsed, 4)), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
