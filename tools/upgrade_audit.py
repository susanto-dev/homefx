"""Review one HomeFX add-on's retained upgrade or rollback path offline."""
import argparse
import ast
import hashlib
import json
import warnings

import compare_packages
import release_history
import repository


VIDEO = "plugin.video.homefx"
ROUTES = "resources/lib/routes.py"
PRIVATE = "resources/lib/trakt_widget_routes.py"
LABELS = {"ROUTES": "Preview routes", "LIST_FILTERS": "Preview list filters",
          "_FIELDS": "private widget signatures"}
WATCH = {"default.py": "entry code", ROUTES: "widget URL parser",
         "resources/lib/state.py": "demo profile storage"}


class AuditError(ValueError):
    """Fixed errors keep private paths and untrusted archive contents out of reports."""


def _literal(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) <= 128


def _set(node):
    if (isinstance(node, ast.Set) and len(node.elts) <= 256 and all(map(_literal, node.elts))):
        return frozenset(item.value for item in node.elts)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "set" and not node.args and not node.keywords):
        return frozenset()
    return None


def _signatures(node):
    if not isinstance(node, ast.Dict) or len(node.keys) > 256:
        return None
    result = {}
    for key, value in zip(node.keys, node.values):
        fields = _set(value)
        if not _literal(key) or key.value in result or fields is None:
            return None
        result[key.value] = fields
    return set(result.items())


def _declarations(data, names):
    """Read simple module-level declarations only, never import archived code."""
    result = dict.fromkeys(names)
    if not data or len(data) > 128 * 1024:
        return result
    seen = set()
    for node in ast.parse(data.decode("utf-8")).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in result:
            continue
        if target.id in seen:
            result[target.id] = None
            continue
        seen.add(target.id)
        reader = _signatures if target.id == "_FIELDS" else _set
        result[target.id] = reader(node.value)
    return result


def _inspect(record):
    _, members = compare_packages._package(record)
    addon, version = record["id"], record["version"]
    manifest = repository._manifest(members["addon.xml"], addon, version)
    metadata = manifest.find("./extension[@point='xbmc.addon.metadata']")
    contract = {"platform": "all" if metadata.findtext("platform") == "all" else "review"}
    declarations, fingerprints = {}, {}
    # Only output manifest values pinned by the retained archive verifier.
    if addon == VIDEO:
        entry = manifest.find("./extension[@point='xbmc.python.pluginsource']")
        dependency = manifest.find("./requires/import[@addon='xbmc.python']")
        legacy = repository._version(version) <= repository.LEGACY_VIDEO_PYTHON_LAST_VERSION
        contract.update(library=entry.get("library"), provides=entry.findtext("provides"),
                        python_api=dependency.get("version"), syntax_policy="3.8" if legacy else "3.11")
        declarations = _declarations(members.get(ROUTES), ("ROUTES", "LIST_FILTERS"))
        if PRIVATE in members:
            declarations.update(_declarations(members[PRIVATE], ("_FIELDS",)))
        else:
            declarations["_FIELDS"] = set()
        fingerprints = {name: hashlib.sha256(members[name]).digest() for name in WATCH if name in members}
    else:
        directory = manifest.find("./extension[@point='xbmc.addon.repository']/dir")
        contract.update(kodi_minimum=directory.get("minversion"), hashes=directory.findtext("hashes"),
                        index=directory.findtext("info"))
    return {"version": version, "contract": contract, "names": declarations, "files": fingerprints}


def _transition(source, target, addon):
    review = []
    for field, value in source["contract"].items():
        if value != target["contract"][field]:
            review.append(field + " changed")
    if "review" in (source["contract"]["platform"], target["contract"]["platform"]):
        review.append("check platform support")
    changes = {}
    if addon == VIDEO:
        for field, label in LABELS.items():
            old, new = source["names"].get(field), target["names"].get(field)
            if old is None or new is None:
                changes[field] = None
                review.append(label + " unknown")
            else:
                changes[field] = {"lost": len(old - new), "gained": len(new - old)}
                if old - new:
                    review.append(f"{label} lost: {len(old - new)}")
                if new - old:
                    review.append(f"{label} lost on reverse move: {len(new - old)}")
        for name, label in WATCH.items():
            if source["files"].get(name) != target["files"].get(name):
                review.append(label + " changed")
    return {"from": source["version"], "to": target["version"],
            "declarations": changes, "review": review}


def audit(addon, before=None, after=None):
    """Check the complete history, then trace inclusive retained versions in numeric order."""
    try:
        path = compare_packages.INVENTORY
        records = release_history._read(path)
        versions = sorted((v for ident, v in records if ident == addon), key=repository._version)
        if not versions:
            raise AuditError()
        if before is not None or after is not None:
            first, last = versions.index(before), versions.index(after)
            if first == last:
                raise AuditError()
            versions = versions[min(first, last):max(first, last) + 1]
            if first > last:
                versions.reverse()
        # Parser warnings can quote untrusted archive members or source lines.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            history = release_history.verify_history(path)
            rows = [_inspect(records[addon, version]) for version in versions]
        if records != release_history._read(path):
            raise AuditError()
        steps = [_transition(a, b, addon) for a, b in zip(rows, rows[1:])]
        direct = _transition(rows[0], rows[-1], addon) if steps else None
        releases = [{"version": row["version"], "contract": row["contract"],
                     "counts": {key: len(value) if value is not None else None
                                for key, value in row["names"].items()}} for row in rows]
        return {"addon": addon, "current": history["current"][addon],
                "releases": releases, "direct": direct, "steps": steps}
    except Exception:
        raise AuditError("Upgrade audit failed. Check release history and retained version selection.") from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid audit arguments. Use --help for usage.\n")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("addon", help="plugin.video.homefx or repository.homefx")
    parser.add_argument("before", nargs="?", help="Installed version (supply both versions or neither)")
    parser.add_argument("after", nargs="?", help="Target version")
    parser.add_argument("--json", action="store_true", help="Print machine-readable report")
    args = parser.parse_args(argv)
    try:
        report = audit(args.addon, args.before, args.after)
    except AuditError as error:
        parser.exit(1, str(error) + "\n")
    if args.json:
        print(json.dumps(report, sort_keys=True))
        return
    print(report["addon"], "current", report["current"], "retained versions in scope", len(report["releases"]))
    previous = None
    for row in report["releases"]:
        if previous != row["contract"]:
            print(row["version"], " ".join(f"{key}={value}" for key, value in row["contract"].items()))
            previous = row["contract"]
    if report["direct"]:
        for label, move in [("Direct", report["direct"])] + [
                ("Step", step) for step in report["steps"] if step["review"] and len(report["steps"]) > 1]:
            print(label, move["from"], "->", move["to"], ", ".join(move["review"]) or "no tracked changes")
    else:
        print("Only one retained version. No transition to compare.")
    print("Static review only. Check saved widget URLs, profiles and Kodi behavior on a device.")


if __name__ == "__main__":
    main()
