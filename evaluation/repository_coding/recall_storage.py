"""Count marginal native writes and storage on repeated uses of a confirmed program."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.measure_ocelot_utilisation import checked_values
from substrate.world_adapter import WorldAdapter
from substrate_rs import NodeID
from . import collection_examples as sdk
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


def site(index):
    name = f"maximum{index}"
    marker = f"finished(order.names, counts, {name})"
    expression = f"tuple(layout for layout, end in zip(order.names, counts) if end <= {name})"
    head = f"def show(order, counts, {name}):\n"
    return dict(path=f"screen{index}.py", working=head + f"    return {marker}\n", target_site=2), expression


def train(world):
    equal = dict(inputs=dict(sdk.CASES[0]["inputs"], cap=3), output=["bay"])
    reply = world.learn_function("finished", sdk.PARAMS, [*sdk.CASES[:2], equal], collection=sdk.CONFIG)
    key, = reply["lesson_ids"]
    accepted = world.challenge_function(key, [sdk.CASES[-1]])
    require(accepted["status"] == "confirmed", "need a confirmation")
    return key, NodeID(accepted["request_id"])


def check(world, lesson, prior, index):
    target, expression = site(index)
    reply = world.recall_function(lesson, **target)
    require(reply["status"] == "recalled" and reply["file_status"] == "preview"
            and reply["previous_request"] == prior.value and reply["search"]["tested"] == 0
            and reply["validation"]["count"] == 4 and "+    return " + expression in reply["patch"],
            f"unexpected result on use {index}")
    require(world.s.node(NodeID(lesson))["attrs"]["current"] == prior, "confirmation changed")
    require(checked_values(world, reply["request_id"], [
        ((["oak", "ash", "ash"], [4, 1, 2], 2), ("ash", "ash")), ((["x"], [], 9), ())]), "lost program")
    return reply["patch"]


def measurement(folder):
    points, patches = [], []
    with closing(WorldAdapter(seeds=())) as agent:
        lesson, prior = train(agent)
        trained = agent.s.graph_to_dict()
        for index in range(257):
            if index:
                patches.append(check(agent, lesson, prior, index))
            if index in (0, 1, 32, 256):
                file = folder / f"run-{index}"
                agent.save(file)
                current = agent.s.graph_to_dict()
                added = [n for n in current["nodes"] if n["id"] >= trained["next_id"]]
                counts = Counter("Term" if n["type"].startswith("Term.") else n["type"] for n in added)
                points.append(dict(uses=index, added_nodes=counts,
                                   added_edges=len(current["edges"]) - len(trained["edges"]),
                                   checkpoint=file.stat().st_size, proposals=digest(patches)))
                print(points[-1], flush=True)
    with closing(WorldAdapter.load(file)) as restored:
        replay = check(restored, lesson, prior, 1)
        require(replay == patches[0], "changed result after restart")
        require(restored.challenge_function(lesson, [dict(sdk.CASES[0], output=[])])["status"]
                == "contradictory_examples", "missed counterexample")
        blocked = restored.recall_function(lesson, **site(1)[0])
        require(not blocked["patch"] and not blocked["source"], "overrode the counterexample")
    return dict(points=points, replay=digest(replay), after_conflict=blocked["status"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    with TemporaryDirectory() as tmp:
        print(write(parser.parse_args().output, measurement(Path(tmp))))
