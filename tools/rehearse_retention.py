"""Rehearse a full synthetic or staged HomeFX preview locally without publishing."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import warnings

import build_site
import package
import release_capacity
import release_history
import repository
import unpack_site
import verify_repository


VIDEO = "plugin.video.homefx"


class RehearsalError(ValueError):
    """A fixed failure message without paths, file contents or settings."""


def _require(condition):
    if not condition:
        raise RehearsalError()


def _versions(records, current):
    # Reserve a distinct lower version for the over-limit attempt too.
    needed = repository.MAX_RETAINED - len(records) + 1
    result = []
    for patch in range(1, repository.MAX_RETAINED + 2):
        version = "0.0." + str(patch)
        if repository._version(version) >= repository._version(current):
            break
        if (VIDEO, version) not in records:
            result.append(version)
            if len(result) == needed:
                return result
    raise RehearsalError()


def _reject_extra(candidate):
    try:
        repository._write_inventory(candidate)
    except ValueError as error:
        _require(str(error) == "Repository exceeds release count bound")
    else:
        raise RehearsalError()


def _fill(root, records, current):
    # Only copy allowlisted members from the verified current video package.
    candidate = root / "candidate"
    video = candidate / VIDEO
    _, files = repository.inspect_package(video / (VIDEO + "-" + current + ".zip"),
                                          VIDEO, current, package.FILES)
    source = root / "source"
    for name, data in files.items():
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def add(version):
        original = ('version="' + current + '"').encode("ascii")
        replacement = ('version="' + version + '"').encode("ascii")
        (source / "addon.xml").write_bytes(files["addon.xml"].replace(original, replacement, 1))
        archive = package.build(source, video)
        _require(archive.name == VIDEO + "-" + version + ".zip")

    *fillers, overflow = _versions(records, current)
    for version in fillers:
        add(version)
    repository._write_inventory(candidate)
    inventory = candidate / "release-inventory.json"
    full = release_history._read(inventory)
    _require(len(full) == repository.MAX_RETAINED)
    _require(all(full[key]["sha256"] == record["sha256"] for key, record in records.items()))
    add(overflow)
    _reject_extra(candidate)
    _require(release_history._read(inventory) == full)
    # The preview consumes only the full inventory. Remove the temporary extra pair.
    extra = video / (VIDEO + "-" + overflow + ".zip")
    extra.unlink()
    extra.with_suffix(".zip.sha256").unlink()
    return inventory, full


def _measure(root, inventory, current, records):
    site = build_site.build_site(root / "site", retain_manifest=inventory, development_environment={
        "HOMEFX_TRAKT_ENVIRONMENT": "Development", "TRAKT_CLIENT_ID": "fabricated-public-id",
        "TRAKT_REDIRECT_URI": "urn:homefx:fabricated"})
    verified = verify_repository.verify(site / "repository", channel="preview")
    _require(verified["packages"] == len(records) and verified["current"] == current)
    published = site / "repository/release-inventory.json"
    # The site places each ZIP under its add-on ID instead of the staged archives/ directory.
    _require(release_history._read(published) == {
        key: dict(item, path=item["id"] + "/" + Path(item["path"]).name)
        for key, item in records.items()})
    files, directories = verify_repository._snapshot(site)
    bundle = root / "site.tar"
    # Development checksum filenames can exceed the 100-byte USTAR name field.
    with tarfile.open(bundle, "w", format=tarfile.PAX_FORMAT) as stream:
        stream.add(site, arcname=".")
    usage = release_capacity._usage
    counts = {
        "packages": usage(verified["packages"], repository.MAX_RETAINED),
        "archive_bytes": usage(sum(path.stat().st_size for _, path in repository._inventory(published)),
                               repository.MAX_RETAINED_BYTES),
        "inventory_bytes": usage(published.stat().st_size, repository.MAX_INVENTORY),
        "site_files": usage(len(files), verify_repository.MAX_FILES),
        "site_bytes": usage(sum(map(len, files.values())), verify_repository.MAX_TOTAL),
        "artifact_bytes": usage(bundle.stat().st_size, unpack_site.MAX_BYTES),
    }
    with tarfile.open(bundle, "r|") as stream:
        counts["artifact_members"] = usage(sum(1 for _ in stream), unpack_site.MAX_MEMBERS)
    # The production unpacker also enforces the complete local Pages contract.
    unpacked = unpack_site.unpack(bundle, root / "unpacked")
    _require(verify_repository._snapshot(unpacked) == (files, directories))
    return counts


def _inventory_bytes(path):
    repository._no_symlinks(path)
    return repository._safe_file(path.parent, path.name, repository.MAX_INVENTORY)


def _proposal(root, inventory, proposal):
    original = _inventory_bytes(inventory)
    staged = _inventory_bytes(proposal)
    previous = release_history._records(original)
    records = release_history._records(staged)
    _require(all(records.get(key) == item for key, item in previous.items()))
    history = release_history.verify_history(proposal, previous_inventory_path=inventory)
    _require(history["packages"] == len(records) and history["previous"] == len(previous))
    counts = _measure(root, proposal, history["current"], records)
    # A staged ZIP can change independently of its inventory during the tar round trip.
    total = 0
    for item in records.values():
        path = proposal.parent / item["path"]
        repository._no_symlinks(path)
        data = repository._safe_file(path.parent, path.name, repository.MAX_PACKAGE)
        total += len(data)
        _require(total <= repository.MAX_RETAINED_BYTES)
        _require(hashlib.sha256(data).hexdigest() == item["sha256"])
    _require(_inventory_bytes(inventory) == original and _inventory_bytes(proposal) == staged)
    return {"synthetic": False, "original_packages": history["previous"],
            "added_packages": len(records) - history["previous"], "usage": counts}


def rehearse(proposal=None):
    try:
        _require(not Path(tempfile.gettempdir()).resolve().is_relative_to(package.ROOT.resolve()))
        inventory = release_capacity.INVENTORY
        with tempfile.TemporaryDirectory(prefix="homefx-rehearsal-") as temp:
            root = Path(temp)
            if proposal is not None:
                with warnings.catch_warnings():
                    # Archive parser warnings can include source lines.
                    warnings.simplefilter("ignore", SyntaxWarning)
                    warnings.simplefilter("ignore", DeprecationWarning)
                    return _proposal(root, inventory, Path(proposal).absolute())
            records = release_history._read(inventory)
            # The builder verifies pinned hashes, contracts and current ZIP bytes.
            candidate = repository.build(root / "candidate", retain_manifest=inventory)
            copied = release_history._read(candidate / "release-inventory.json")
            _require({key: item["sha256"] for key, item in copied.items()} ==
                     {key: item["sha256"] for key, item in records.items()})
            current = {VIDEO: package.validate(), "repository.homefx":
                       repository._repository_manifest(repository.REPOSITORY)[1]}
            full, filled_records = _fill(root, records, current[VIDEO])
            counts = _measure(root, full, current, filled_records)
            _require(release_history._read(inventory) == records)
            return {"synthetic": True, "original_packages": len(records),
                    "added_video_packages": repository.MAX_RETAINED - len(records),
                    "overflow_rejected": True, "usage": counts}
    except Exception:
        if proposal is not None:
            raise RehearsalError("Proposal retention rehearsal failed.") from None
        raise RehearsalError("Synthetic retention rehearsal failed.") from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid rehearsal arguments. Use --help for usage.\n")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--proposal", type=Path, help="Rehearse a complete staged inventory.json without fillers")
    parser.add_argument("--json", action="store_true", help="Print machine-readable counts")
    args = parser.parse_args(argv)
    try:
        result = rehearse(args.proposal)
    except RehearsalError as error:
        parser.exit(1, str(error) + "\n")
    if args.json:
        print(json.dumps(result, sort_keys=True))
        return
    if result["synthetic"]:
        print("Synthetic rehearsal with {original_packages} original and {added_video_packages} added video "
              "package records. One extra package rejected.".format(**result))
    else:
        print("Staged proposal with {original_packages} original and {added_packages} added "
              "package records. Development settings are fabricated.".format(**result))
    for key, metric in result["usage"].items():
        print(key.replace("_", " ").capitalize(), "{used:,} / {limit:,} ({remaining:,} remaining)".format(**metric))
    print("Nothing published. Future releases may have different sizes.")


if __name__ == "__main__":
    main()
