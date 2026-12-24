"""Compare two isolated local builds without publishing or contacting services."""
import argparse
import os
from pathlib import Path
import tempfile

import build_site
import check_published
import development_download
import package
import repository
import verify_repository


class ReproducibilityError(ValueError):
    """Fixed categories only; build paths and source contents are never reported."""


def _snapshot(root):
    """Apply the same per-file, topology and total size limits to both builds."""
    return verify_repository._snapshot(root)


def _repository_payload(files, channel):
    # Each channel's distinct notice has already been verified. All other
    # bytes must agree, including historical archives, sidecars and assets.
    notice, _ = repository.channel_notice(channel)
    return {name: data for name, data in files.items() if name != notice}


def _build(root, development_environment=None):
    site = root / "site"
    candidate = root / "repository"
    inventory = package.ROOT / "releases/inventory.json"
    retained = inventory if inventory.exists() or inventory.is_symlink() else None
    options = {"package_output": root / "package", "retain_manifest": retained}
    if development_environment is not None:
        options["development_environment"] = development_environment
    build_site.build_site(site, **options)
    repository.build(candidate, retain_manifest=retained)
    repository_files, repository_dirs = _snapshot(candidate)
    verified = verify_repository._verify_snapshot(repository_files, repository_dirs, "candidate")
    try:
        site_files, site_dirs, public_verified = check_published._verified_site(site)
    except check_published.PublishedCheckError as error:
        if str(error) == "local download mismatch":
            raise ReproducibilityError("inconsistent preview output") from None
        raise ReproducibilityError("invalid preview output") from None

    public_files = {name.removeprefix("repository/"): data for name, data in site_files.items()
                    if name.startswith("repository/")}
    if (verified != public_verified
            or _repository_payload(repository_files, "candidate") != _repository_payload(public_files, "preview")):
        raise ReproducibilityError("inconsistent repository output")

    # Site verification already checked each optional archive and its pair.
    # Repeatability additionally requires the requested download mode.
    for prefix in (development_download.PREFIX, development_download.builder.VIDEO_ID + "-"):
        present = any(name.startswith(prefix) and name.endswith(".zip") for name in site_files)
        if present != (development_environment is not None):
            raise ReproducibilityError("invalid Development output")
    return {"site": (site_files, site_dirs),
            "repository": (repository_files, repository_dirs)}, verified


def check(development_environment=None):
    """Compare exact output bytes twice for the current source and local toolchain.

    This is repeatability within one environment, not cross-platform reproducibility,
    source authenticity, device acceptance, or permission to publish an update channel.
    Source files must remain unchanged while checking. Temporary builds are removed.
    """
    try:
        with tempfile.TemporaryDirectory(prefix="homefx-repeatability-") as temporary:
            root = Path(temporary)
            if development_environment is None:
                first, first_verified = _build(root / "first")
                second, second_verified = _build(root / "second")
            else:
                first, first_verified = _build(root / "first", development_environment)
                second, second_verified = _build(root / "second", development_environment)
            if first != second or first_verified != second_verified:
                raise ReproducibilityError("build outputs differ")
            return {"site_files": len(first["site"][0]),
                    "repository_files": len(first["repository"][0]),
                    "packages": first_verified["packages"]}
    except ReproducibilityError:
        raise
    except Exception:
        raise ReproducibilityError("build or verification failed") from None


def main(argv=None, environment=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true",
                        help="Check the explicitly configured Development download too")
    args = parser.parse_args(argv)
    configured = (os.environ if environment is None else environment) if args.development else None
    try:
        result = check(development_environment=configured)
    except ReproducibilityError as error:
        parser.exit(1, "Reproducibility check failed: " + str(error) + "\n")
    print("Two isolated builds match: {site_files} site files, "
          "{repository_files} repository files, {packages} packages.".format(**result))
    print("Local repeatability only; publication and device acceptance remain separate.")


if __name__ == "__main__":
    main()
