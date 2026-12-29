"""Probe the alternative region policy after inspecting the published module."""
import argparse
from pathlib import Path

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from ..transfer.inputs import version
from . import regions

COMMAND = "Collect up to 16 regions from changed pixels and clear on error in LocalTiles.update"
EXPECTED = "30124f05f70fda5238a3f7460d155de2e8db7d60e7370da8153082a1d10d7ffe"
CHECKS = Path(__file__).with_name("pixel_checks.rs")
INSPECT = """
impl LocalTiles {
    pub(super) fn retained(&self) -> &[u32] {
        &self.reference
    }
}
"""


def run(siblings, output):
    require(not output.exists(), "choose a fresh output")
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozma"
    files, updated, plan = regions.generate(repo, command=COMMAND, expected=EXPECTED)
    _, coarse, earlier = regions.generate(repo)
    reference = version(repo, regions.REVISION, regions.SOURCE)
    tests = regions.TESTS + reference.split(regions.TESTS)[1]
    extra = CHECKS.read_text()

    def measure(text):
        sources = {**files, "lib.rs": files["lib.rs"] + "\nmod published;\nmod pixel_checks;\n",
                   "tiles.rs": text.split(regions.TESTS)[0] + INSPECT + tests,
                   "published.rs": reference.split(regions.TESTS)[0] + INSPECT, "pixel_checks.rs": extra}
        return regions.test_library(sources)["checks"]

    complete = measure(updated)
    controls = {}
    public = {name for name in complete if not name.startswith("pixel_checks::")}
    require(len(public) == 11 and len(complete) == 14 and all(complete.values()), f"failed differential {complete}")
    for name, old, new in [
        ("never_reset", "self.regions_len = 0;", ""),
        ("earliest_x", "min(x0 + first)", "min(x0)"),
        ("latest_x", "max(x0 + last + 1)", "max(x1)"),
        ("earliest_y", ".1.min(row)", ".1.min(y0)"),
        ("latest_y", "regions_extent.3 = row + 1", "regions_extent.3 = y1"),
        ("merge_across_gaps", "x + w == left", "x + w <= left"),
        ("lose_height", "&& h == rect.3", ""),
        ("disallow_horizontal_merge", "x + w == left", "false"),
        ("lose_previous_run", "regions_overflow = !self.push_regions_run(previous);", ""),
        ("lose_row_end", "regions_overflow = !self.push_regions_run(rect);", ""),
    ]:
        require(updated.count(old) == 1, "mutation target changed")
        partial = updated.replace(old, new)
        replay = coding.propose(COMMAND, {regions.SOURCE: partial})
        require(replay["status"] == "needs_clarification" and not replay["patch"], "incomplete edit accepted")
        observed = measure(partial)
        require(observed.keys() == complete.keys() and not all(observed.values()), f"missed {name}")
        controls[name] = dict(withheld_on_replay=True, published_failures=sum(not observed[k] for k in public),
                              differential_failures=sum(not observed[k] for k in complete.keys() - public))
    previous = measure(coarse)
    require(previous.keys() == complete.keys() and not all(previous.values())
            and all(previous[k] for k in public), "original interpretation should still pass published tests")
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the run")
    return write(output, dict(schema="ocelot.behaviour.pixels.v1", parent=regions.PARENT, id=regions.REVISION,
                              source=regions.SOURCE, rustc=regions.host("rustc", "--version"), engine_sha256=engine,
                              **plan, earlier_sha256=earlier["after_sha256"], earlier_results=previous,
                              results=complete, controls=controls, tests_sha256=sha(tests.encode()),
                              published_sha256=sha(reference.encode()), extra_sha256=sha(extra.encode()),
                              paired_updates=4 * 4097 + 8 * 2048 + 6))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
