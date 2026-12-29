"""Select file changes disconnected from the choice of any grammar unit."""
from __future__ import annotations

import argparse
from pathlib import Path
import warnings

from domains import code_practice as code
from . import method_history as methods
from .mixed_history import HUNK, OPTIONS
from .run import require
from .transfer.inputs import digest, git

BASE = "83ece218"


def split(before, after, spans):
    """Show exactly the first replacement, leaving all other bytes as in the parent."""
    if not 1 <= len(spans) <= 64:
        return "count"
    if any(removed == 0 or added == 0 for _, removed, _, added in spans):
        return "not_replacements"
    # Use Git's LF-delimited physical lines, including the final newline.
    def lines(text):
        parts = text.split("\n")
        return [x + "\n" for x in parts[:-1]] + ([parts[-1]] if parts[-1] else [])

    old, new = lines(before), lines(after)
    result = old.copy()
    for a, n, b, m in reversed(spans):
        result[a - 1:a - 1 + n] = new[b - 1:b - 1 + m]
    require("".join(result) == after, "diff did not reconstruct the file")
    a, n, b, m = spans[0]
    a, b = a - 1, b - 1
    first = ["".join(old[a:a + n]), "".join(new[b:b + m])]
    return "".join(old[:a] + new[b:b + m] + old[a + n:]), first


def load(repo, entry):
    path, parent, revision = (entry[k] for k in ("path", "parent", "id"))
    try:
        before, after = [methods.blob(repo, rev, path) for rev in (parent, revision)]
        patch = git(repo, "diff", *OPTIONS, "--no-color", "--diff-algorithm=myers", "--no-indent-heuristic",
                    "--unified=0", "--inter-hunk-context=0", parent, revision, "--", path)
        spans = [(int(a), int(n or "1"), int(b), int(m or "1")) for a, n, b, m in HUNK.findall(patch)]
        item = split(before, after, spans)
        if isinstance(item, str):
            return item
        working, first = item
        language = code.LANGUAGE[Path(path).suffix]
        for text in (before, working, after):
            code._tree(text, language, "study")
            code._local_symbols(text, language)
    except (ValueError, RecursionError):
        return "unavailable"
    public = dict(path=path, unit=None, parent=before, working=working)
    return dict(public=public, count=len(spans), example=digest(first), teaching_bytes=len(first[1].encode())), after


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        methods.prepare(args.siblings, args.folder, loader=load, base=BASE)
