"""Validate the optional, content-addressed Development ZIP in a Pages artifact."""
from contextlib import contextmanager
import hashlib
import io
import json
import re
import stat
from typing import NamedTuple
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import build_development_test as builder
import package

PREFIX = builder.ADDON_ID + "-"
CONFIG_PATH = builder.ADDON_ID + "/resources/development.json"
MAX_CONFIG_BYTES = 4096


class VideoDownload(NamedTuple):
    name: str
    source_version: str
    runtime_sha256: str


class VideoComparison(NamedTuple):
    """Verified candidate and optional comparisons without either app configuration."""
    download: VideoDownload
    zip_sha256: str
    same_zip: bool | None
    same_runtime: bool | None
    same_app: bool | None


class DownloadError(ValueError):
    """Fixed diagnostics; never include configuration or archive contents."""


def _require(condition):
    if not condition:
        raise DownloadError("invalid Development download")


def verify(files, *, video=False):
    """Return the optional ZIP name after checking its complete pair and contents."""
    name, _, _ = _verify_current(files, video)
    return name


def verify_video(files):
    """Return the optional verified Video download with the build fields shown on TV."""
    _, download, _ = _verify_current(files, True)
    return download


def _verify_current(files, video):
    """Return the checked name, optional Video details and verified member map.

    ZIP members are bounded and compared with the checked-out source at the
    publication revision, without executing archived code or rebuilding ZIP bytes.
    Public configuration is the sole variable input and must match the canonical
    Development schema. The caller separately rejects unrelated site files.
    """
    with _pair(files, video) as pair:
        if pair is None:
            return None, None, None
        name, archive, canonical = pair
        addon_id = builder.VIDEO_ID if video else builder.ADDON_ID
        expected = {addon_id + "/" + path: content for path, content in
                    builder._sources(builder.ROOT, canonical, video).items()}
        _require(set(archive.namelist()) == set(expected))
        for entry in archive.infolist():
            _require(entry.file_size == len(expected[entry.filename]))
            _require(archive.read(entry) == expected[entry.filename])
        if video:
            record = json.loads(expected[addon_id + "/resources/build.json"])
            download = VideoDownload(name, record["source_version"], record["runtime_sha256"])
            return name, download, expected
        return name, None, expected


def compare_video(files, previous=None):
    """Keep the original candidate and optional app-scope comparison API."""
    comparison = compare_video_details(files, previous)
    return comparison.download, comparison.same_app


def compare_video_details(files, previous=None):
    """Compare ZIP bytes, bundled runtime and app scope independently of prior build claims."""
    _, download, current = _verify_current(files, True)
    _require(download is not None)
    # _pair has already matched the entire ZIP to the digest in its filename.
    digest = download.name.removesuffix(".zip").rsplit("-", 1)[1]
    if previous is None:
        return VideoComparison(download, digest, None, None, None)
    with _pair(previous, True) as pair:
        _require(pair is not None)
        name, archive, prior = pair
        prefix = builder.VIDEO_ID + "/"
        # Early builds lacked build.json and included some Preview modules.
        required = {"default.py", "resources/lib/development_video.py", "resources/lib/development_config.py"}
        allowed = set(package.FILES) | required | {
            "resources/development.json", "resources/build.json", "resources/lib/development_info.py"}
        names = set(archive.namelist())
        _require({prefix + path for path in required} <= names <= {prefix + path for path in allowed})
        builder._manifest(archive.read(prefix + "addon.xml"), video=True)
        _require(archive.testzip() is None)
        # Mirror the builder's runtime inputs. The old record can be absent or stale.
        config = prefix + "resources/development.json"
        excluded = {config, prefix + "resources/build.json"}
        runtime = current.keys() - excluded
        same_runtime = names - excluded == runtime and all(
            archive.read(path) == current[path] for path in runtime)
        # Canonical schema and environment are fixed. Only client ID and redirect can vary.
        return VideoComparison(download, digest, files[download.name] == previous[name],
                               same_runtime, current[config] == prior)


@contextmanager
def _pair(files, video):
    """Check the digest pair, bounded ZIP envelope and canonical public configuration."""
    try:
        _require(type(video) is bool)
        addon_id = builder.VIDEO_ID if video else builder.ADDON_ID
        prefix = addon_id + "-"
        config_path = addon_id + "/resources/development.json"
        names = {name for name in files if name.startswith(prefix)}
        if not names:
            yield None
            return
        archives = [name for name in names if name.endswith(".zip")]
        _require(len(archives) == 1)
        name = archives[0]
        match = re.fullmatch(re.escape(prefix + builder.VERSION + "-") + r"([0-9a-f]{64})\.zip", name)
        _require(match is not None and names == {name, name + ".sha256"})
        data = files[name]
        _require(type(data) is bytes and 0 < len(data) <= builder.MAX_ZIP)
        digest = hashlib.sha256(data).hexdigest()
        _require(digest == match.group(1))
        _require(files[name + ".sha256"] == (digest + "  " + name + "\n").encode("ascii"))
        with ZipFile(io.BytesIO(data)) as archive:
            _require(not archive.comment and data[:4] == b"PK\x03\x04"
                     and data[-22:-18] == b"PK\x05\x06")
            entries = archive.infolist()
            _require(0 < len(entries) <= 128)
            _require(len({entry.filename for entry in entries}) == len(entries))
            _require(sum(entry.file_size for entry in entries) <= builder.MAX_TOTAL)
            for entry in entries:
                _require(0 <= entry.file_size <= builder.MAX_FILE
                         and entry.filename == entry.orig_filename
                         and entry.compress_type in (ZIP_DEFLATED, ZIP_STORED)
                         and not entry.is_dir() and not entry.flag_bits & 1
                         and stat.S_IFMT(entry.external_attr >> 16) == stat.S_IFREG
                         and entry.external_attr >> 16 == 0o100644
                         and not entry.extra and not entry.comment)
            config_entry = archive.getinfo(config_path)
            _require(config_entry.file_size <= MAX_CONFIG_BYTES)
            raw = archive.read(config_entry)
            config = json.loads(raw.decode("utf-8"))
            _require(type(config) is dict
                     and set(config) == {"schema", "environment", "client_id", "redirect_uri"}
                     and type(config["schema"]) is int and config["schema"] == 1)
            canonical = builder._configuration({
                "HOMEFX_TRAKT_ENVIRONMENT": config["environment"],
                "TRAKT_CLIENT_ID": config["client_id"],
                "TRAKT_REDIRECT_URI": config["redirect_uri"],
            })
            _require(raw == canonical)
            yield name, archive, canonical
    except Exception:
        raise DownloadError("invalid Development download") from None
