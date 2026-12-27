"""Check SDK diagnostics with the original request and a single extra message after review."""
import argparse
import json
from pathlib import Path

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import guidance, guidance_checks as checks, guidance_review as review
from .inputs import version

ORIGINAL = Path(__file__).with_name(guidance.PLANS["ozma-sdk"])
MESSAGE = ORIGINAL.with_name("sdk-limits-message.txt")
REVIEW = "efc2f111f4138e220057b77ab4b97a37fa68eb00256cec03f670cf6729e78176"


def followup(siblings, output):
    project = "ozma-sdk"
    reviewed = (guidance.REPORTS / "reference.json").read_bytes()
    baseline = (guidance.REPORTS / "checks.json").read_bytes()
    require(not output.exists() and sha(reviewed) == REVIEW
            and sha(baseline) == json.loads(reviewed)["checks_sha256"], "use a fresh report and the recorded review")
    row = guidance.selection()[project]
    repo = siblings / project
    path, = row["source"]
    meta, ticket, files, plan = guidance.inputs(siblings, project, row)
    text = version(repo, row["id"], path)
    reference = dict(path=path, before=sha(files[path].encode()), updated=text, after=sha(text.encode()))
    prior = json.loads(reviewed)["results"][project]
    require(reference["after"] == prior["reference_sha256"], "different reference")
    old = json.loads(baseline)["results"][project]
    base = {checks.LAYOUTS: version(repo, row["parent"], checks.SDK_ROOT + checks.LAYOUTS)}
    engine = sha(coding._ENGINE.read_bytes())
    results = {}
    for label, file in (("unchanged", ORIGINAL), ("with_message", MESSAGE)):
        request = file.read_text()
        require(request.replace(',"local_error":"bounded append requires local blocks"', '') == plan,
                "unexpected instruction change")
        answer = coding.discover(ticket, files, instructions=request)
        require(answer["corpus_sha256"] == meta["corpus_sha256"] and answer["status"] == "proposed",
                "the editor did not propose a change on this parent")
        proposal, = answer["revisions"]
        require(proposal["path"] == path, "wrong source")
        updated = proposal["updated"]
        again = coding.discover(ticket, files | {path: updated}, instructions=request)
        require(again["status"] == "already_satisfied" and not again["patch"], "second proposal")
        verified = checks.sdk(repo, row, ticket, files, answer, plan=file)
        require(all(value == old[key] for key, value in verified.items()), "feature or regression observation changed")
        diagnostic = review.diagnostics(files, base, proposal, reference)
        require(all(diagnostic[key] == prior["diagnostics"][key]
                    for key in ("suite_sha256", "source_sha256", "reference")), "different comparisons")
        results[label] = dict(instruction_bytes=len(file.read_bytes()), instruction_sha256=sha(file.read_bytes()),
                              patch_sha256=sha(answer["patch"].encode()), production_sha256=proposal["after"],
                              repeat=again["status"], identical=updated == text,
                              matches_first_checks=True, diagnostics=diagnostic["proposal"])
        print(label, sum(diagnostic["proposal"].values()), "of", len(diagnostic["proposal"]), flush=True)
    require(sha(coding._ENGINE.read_bytes()) == engine, "changed editor")
    return write(output, dict(schema="ocelot.transfer.guidance_followup.v1", reference_sha256=REVIEW,
                              engine_sha256=engine, inputs=meta, results=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(followup(args.siblings, args.output))
