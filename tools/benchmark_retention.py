"""Count syntax parses in two offline Preview repository builds and verifications."""
import ast
from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import repository
import verify_repository


class _EveryMember(repository._SyntaxChecks):
    # A zero budget still validates every source, including repeated bytes.
    MAX_ENTRIES = 0


def _run(output, *, reuse):
    parses = 0

    def count(*args, **kwargs):
        nonlocal parses
        parses += 1
        return ast.parse(*args, **kwargs)

    # Scope instrumentation to repository.py in this standalone process. In
    # particular, package.py still parses the current video sources normally.
    policy = nullcontext() if reuse else patch.object(repository, "_SyntaxChecks", _EveryMember)
    with policy, patch.object(repository, "ast", SimpleNamespace(parse=count)):
        inventory = repository.ROOT / "releases" / "inventory.json"
        repository.build(output, retain_manifest=inventory, channel="preview")
        built = parses
        verified = verify_repository.verify(output, channel="preview")
    return verified, {"build": built, "verify": parses - built}


def measure():
    with tempfile.TemporaryDirectory() as directory:
        baseline = Path(directory) / "baseline"
        preview = Path(directory) / "preview"
        original, before = _run(baseline, reuse=False)
        current, after = _run(preview, reuse=True)
        files = repository._tree_bytes(preview)
        if current != original or files != repository._tree_bytes(baseline):
            raise ValueError("Preview output or verification results differ")
        if any(not 0 < after[step] <= before[step] for step in before):
            raise ValueError("Unexpected syntax parse counts")
        return {"packages": current["packages"], "repository_files": len(files),
                "without_reuse": before, "with_reuse": after}


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
