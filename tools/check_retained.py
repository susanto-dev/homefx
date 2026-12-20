"""Check hosted Preview repository files and root ZIP/checksum aliases only.

Run from the reviewed release checkout when the deployed Pages artifact has
expired. This scoped diagnostic cannot verify the original deployment.
"""
import argparse
from pathlib import Path
import tempfile
import time

import check_published as published
import package
import release_history
import repository
import verify_repository


INVENTORY = package.ROOT / "releases" / "inventory.json"


def _expected():
    history = release_history.verify_history(INVENTORY)
    with tempfile.TemporaryDirectory(prefix="homefx-retained-") as temporary:
        repo = repository.build(Path(temporary) / "repository", retain_manifest=INVENTORY,
                                channel="preview")
        verified = verify_repository.verify(repo, channel="preview")
        if any(verified[key] != history[key] for key in ("packages", "current")):
            raise ValueError("release inventory mismatch")
        files, _ = verify_repository._snapshot(repo)
    expected = {"repository/" + name: data for name, data in files.items()}
    aliases = {Path(name).name: data for name, data in files.items()
               if name.endswith((".zip", ".zip.sha256"))}
    if len(aliases) != 2 * verified["packages"]:
        raise ValueError("release alias mismatch")
    expected.update(aliases)
    return expected, len(files), verified["packages"]


def check(fetch=None):
    """Verify all local inputs before requesting any hosted bytes."""
    deadline = time.monotonic() + published.TOTAL_TIMEOUT
    try:
        files, repository_files, packages = _expected()
    except Exception:
        raise published.PublishedCheckError("local retained release verification failed") from None
    result = published._compare(files, fetch, deadline)
    return dict(result, packages=packages, repository_files=repository_files,
                aliases=len(files) - repository_files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        result = check()
    except published.PublishedCheckError as error:
        parser.exit(1, "Retained release check failed: " + str(error) + "\n")
    print("Checked {files} hosted files ({bytes} bytes) for {packages} packages, "
          "including {repository_files} repository files and {aliases} root aliases.".format(**result))
    print("Scoped check only. Full Pages artifact verification and device acceptance remain separate.")


if __name__ == "__main__":
    main()
