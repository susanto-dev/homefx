"""Identify downloaded HomeFX Preview and repository ZIPs by exact bytes offline."""
import argparse
import hashlib
from itertools import islice
import json
from pathlib import Path
import warnings

import compare_packages
import release_history
import repository


class IdentificationError(ValueError):
    """Keep private paths and unknown file contents out of reports."""


def identify(paths):
    """Match a batch of local files against one verified, quiescent checkout."""
    try:
        inputs = list(islice(paths, repository.MAX_RETAINED + 1))
        if not 1 <= len(inputs) <= repository.MAX_RETAINED:
            raise IdentificationError()
        inventory = compare_packages.INVENTORY
        records = release_history._read(inventory)
        # Parser warnings from retained sources can quote archive contents.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            current = release_history.verify_history(inventory)["current"]
        by_digest = {record["sha256"]: key for key, record in records.items()}
        if len(by_digest) != len(records):
            raise IdentificationError()

        matches = []
        for position, name in enumerate(inputs, 1):
            path = Path(name).absolute()
            repository._no_symlinks(path)
            # Never open a downloaded file as an archive or trust its name.
            data = repository._safe_file(path.parent, path.name, repository.MAX_PACKAGE)
            digest = hashlib.sha256(data).hexdigest()
            addon, version = by_digest[digest]
            matches.append({"position": position, "addon": addon, "version": version,
                            "current": current[addon], "sha256": digest, "bytes": len(data)})
        if records != release_history._read(inventory):
            raise IdentificationError()
        return matches
    except Exception:
        raise IdentificationError("Cannot identify all packages. Check local files and release history.") from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid identification arguments. Use --help for usage.\n")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("paths", metavar="ZIP", nargs="+",
                        help=f"Local files to match in order (up to {repository.MAX_RETAINED})")
    parser.add_argument("--json", action="store_true", help="Print machine-readable results")
    args = parser.parse_args(argv)
    try:
        matches = identify(args.paths)
    except IdentificationError as error:
        parser.exit(1, str(error) + "\n")
    if args.json:
        print(json.dumps(matches, sort_keys=True))
        return
    for match in matches:
        print("{position}. {addon} {version} (checkout {current}) {bytes} bytes SHA-256 {sha256}".format(**match))
    print("Local byte matches only. Verify the installation and rollback compatibility separately.")


if __name__ == "__main__":
    main()
