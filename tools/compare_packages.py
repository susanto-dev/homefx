"""Compare two retained versions of one HomeFX add-on offline."""
import argparse
import hashlib
import json

import package
import release_history
import repository
import verify_repository


INVENTORY = package.ROOT / "releases" / "inventory.json"
GROUPS = ("added", "changed", "removed", "unchanged")


class ComparisonError(ValueError):
    """Fixed diagnostics keep local paths and untrusted input out of reports."""


def _summary(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def _package(record):
    path = INVENTORY.parent / record["path"]
    repository._no_symlinks(path)
    data = repository._safe_file(path.parent, path.name, repository.MAX_PACKAGE)
    info = _summary(data)
    if info["sha256"] != record["sha256"]:
        raise ComparisonError()
    _, members = verify_repository._archive(data, record["id"], record["version"])
    return dict(info, version=record["version"]), members


def compare(addon, before, after):
    """Compare validated member bytes in the requested direction, ignoring ZIP metadata."""
    try:
        records = release_history._read(INVENTORY)
        if before == after or (addon, before) not in records or (addon, after) not in records:
            raise ComparisonError()
        release_history.verify_history(INVENTORY)
        if records != release_history._read(INVENTORY):
            raise ComparisonError()
        source, old = _package(records[addon, before])
        target, new = _package(records[addon, after])
        groups = {key: [] for key in GROUPS}
        for name in sorted(old.keys() | new.keys()):
            if name not in old:
                group = "added"
            elif name not in new:
                group = "removed"
            else:
                group = "unchanged" if old[name] == new[name] else "changed"
            groups[group].append({
                "path": name,
                "before": _summary(old[name]) if name in old else None,
                "after": _summary(new[name]) if name in new else None,
            })
        return {"addon": addon, "before": source, "after": target, "members": groups}
    except Exception:
        raise ComparisonError("Cannot compare packages. Check release history and select "
                              "two distinct retained versions of one add-on.") from None


def _describe(info):
    return f"{info['bytes']} bytes SHA-256 {info['sha256']}" if info else "absent"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid comparison arguments. Use --help for usage.\n")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("addon", help="plugin.video.homefx or repository.homefx")
    parser.add_argument("before", help="Retained source version")
    parser.add_argument("after", help="Retained target version")
    parser.add_argument("--json", action="store_true", help="Print machine-readable report")
    args = parser.parse_args(argv)
    try:
        result = compare(args.addon, args.before, args.after)
    except ComparisonError as error:
        parser.exit(1, str(error) + "\n")
    if args.json:
        print(json.dumps(result, sort_keys=True))
        return
    print(result["addon"])
    for side in ("before", "after"):
        info = result[side]
        print(side.capitalize(), info["version"], _describe(info))
    for name, members in result["members"].items():
        print(f"{name.capitalize()} ({len(members)})")
        for member in members:
            print(" ", member["path"])
            if name == "unchanged":
                print("    Both  ", _describe(member["before"]))
            else:
                print("    Before", _describe(member["before"]))
                print("    After ", _describe(member["after"]))
    print("File comparison only. Upgrade and rollback compatibility require separate review.")


if __name__ == "__main__":
    main()
