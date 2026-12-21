"""Report remaining local HomeFX release inventory capacity without publishing."""
import argparse
import json
from pathlib import Path

import package
import release_history
import repository


INVENTORY = package.ROOT / "releases" / "inventory.json"


class CapacityError(ValueError):
    """A fixed diagnostic for invalid or inconsistent local release inputs."""


def _usage(used, limit):
    if used > limit:
        raise CapacityError()
    return {"used": used, "limit": limit, "remaining": limit - used}


def audit(proposal=None):
    """Validate a quiescent checkout or its complete staged proposal."""
    try:
        path = INVENTORY if proposal is None else Path(proposal).absolute()
        repository._no_symlinks(path)
        data = repository._safe_file(path.parent, path.name, repository.MAX_INVENTORY)
        history = release_history.verify_history(
            path, previous_inventory_path=INVENTORY if proposal is not None else None)
        # The history verifier already checked every digest, including current
        # package bytes. Count each recorded ZIP once, excluding its sidecars.
        records = repository._inventory(path)
        archive_bytes = sum(source.stat().st_size for _, source in records)
        if (len(records) != history["packages"] or
                data != repository._safe_file(path.parent, path.name, repository.MAX_INVENTORY)):
            raise CapacityError()
        usage = {
            "packages": _usage(len(records), repository.MAX_RETAINED),
            "archive_bytes": _usage(archive_bytes, repository.MAX_RETAINED_BYTES),
            "inventory_bytes": _usage(len(data), repository.MAX_INVENTORY),
        }
        return {"current": history["current"], "usage": usage,
                "exhausted": [key for key, value in usage.items() if value["remaining"] == 0]}
    except Exception:
        raise CapacityError("Local release history verification failed.") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proposal", type=Path, help="Path to a staged proposal's inventory.json")
    parser.add_argument("--json", action="store_true", help="Print machine-readable counts")
    args = parser.parse_args(argv)
    try:
        result = audit(args.proposal)
    except CapacityError as error:
        parser.exit(1, str(error) + "\n")
    if args.json:
        print(json.dumps(result, sort_keys=True))
        return
    for ident, version in result["current"].items():
        print(ident, version)
    for key, metric in result["usage"].items():
        print(key.replace("_", " ").capitalize(), "{used:,} / {limit:,} ({remaining:,} remaining)".format(**metric))
    print("Exhausted limits:", ", ".join(result["exhausted"]) or "none")
    print("Current headroom does not guarantee a future proposal will fit.")


if __name__ == "__main__":
    main()
