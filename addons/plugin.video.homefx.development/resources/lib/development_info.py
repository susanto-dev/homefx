"""Bounded local build identification; no account, profile or provider inspection."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

UNAVAILABLE = 'unavailable'
EXPECTED_SKIN = 'skin.arctic.zephyr.mod'
MAX_FILE = 1024
MAX_RUNTIME_FILE = 1024 * 1024
MAX_TOTAL = 32 * MAX_RUNTIME_FILE
# Mirror the video builder's fingerprint inputs. Never walk the installation
# or take paths from its metadata. An archive test checks this list for drift.
RUNTIME_FILES = (
    'LICENSE',
    'addon.xml',
    'default.py',
    'resources/__init__.py',
    'resources/art/fanart.png',
    'resources/art/icon.png',
    'resources/art/poster.png',
    'resources/lib/__init__.py',
    'resources/lib/account_flow.py',
    'resources/lib/account_ui.py',
    'resources/lib/debrid_auth.py',
    'resources/lib/debrid_client.py',
    'resources/lib/debrid_session.py',
    'resources/lib/debrid_store.py',
    'resources/lib/debrid_transport.py',
    'resources/lib/development_config.py',
    'resources/lib/development_info.py',
    'resources/lib/development_video.py',
    'resources/lib/playback.py',
    'resources/lib/playback_events.py',
    'resources/lib/readiness.py',
    'resources/lib/request_limits.py',
    'resources/lib/service_runtime.py',
    'resources/lib/storage_probe.py',
    'resources/lib/tmdb_artwork.py',
    'resources/lib/tmdb_cache.py',
    'resources/lib/trakt_actions.py',
    'resources/lib/trakt_auth.py',
    'resources/lib/trakt_calendar.py',
    'resources/lib/trakt_client.py',
    'resources/lib/trakt_library.py',
    'resources/lib/trakt_list_ui.py',
    'resources/lib/trakt_preferences.py',
    'resources/lib/trakt_search_ui.py',
    'resources/lib/trakt_session.py',
    'resources/lib/trakt_tokens.py',
    'resources/lib/trakt_transport.py',
    'resources/lib/trakt_video.py',
    'resources/lib/trakt_views.py',
    'resources/lib/trakt_widget_routes.py',
    'resources/lib/trakt_widget_ui.py',
)
_BUILD_PATH = ('plugin.video.homefx.development', 'resources', 'build.json')


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _read(path, limit, snapshots, *, runtime=False):
    if '..' in path.parts or any(p.is_symlink() for p in path.parents):
        raise ValueError('invalid_build_file')
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or not 0 <= before.st_size <= limit):
        raise ValueError('invalid_build_file')
    with ExitStack() as stack:
        flags = os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0)
        if runtime:
            # Open each parent relative to the previous directory so replacing
            # a parent with a symlink cannot redirect the read. Android may
            # allow traversal but deny listing ancestors of the add-on.
            directory = getattr(os, 'O_PATH', os.O_RDONLY) | os.O_DIRECTORY | os.O_NOFOLLOW
            parent = None
            for part in path.parts[:-1]:
                parent = os.open(part, directory, dir_fd=parent)
                stack.callback(os.close, parent)
            fd = os.open(path.name, flags | os.O_NOFOLLOW, dir_fd=parent)
        else:
            # Keep the record readable even without directory descriptor
            # support or permission to open an ancestor for listing.
            fd = os.open(path, flags | getattr(os, 'O_NOFOLLOW', 0))
        stack.callback(os.close, fd)
        if _stamp(os.fstat(fd)) != _stamp(before):
            raise ValueError('invalid_build_file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(before.st_size + 1)
        if len(data) != before.st_size or _stamp(os.fstat(fd)) != _stamp(before):
            raise ValueError('invalid_build_file')
    snapshots[path] = _stamp(before)
    return data


def _installed(path, fingerprint, snapshots):
    if path.parts[-3:] != _BUILD_PATH:
        return UNAVAILABLE
    digest = hashlib.sha256()
    remaining = MAX_TOTAL
    for name in RUNTIME_FILES:
        data = _read(path.parent.parent / name, min(MAX_RUNTIME_FILE, remaining), snapshots, runtime=True)
        remaining -= len(data)
        encoded = name.encode('utf-8')
        for value in (encoded, data):
            digest.update(len(value).to_bytes(8, 'big'))
            digest.update(value)
    # Detect changes to earlier files or the record during this check.
    parents = {parent for file in snapshots for parent in file.parents}
    if (any(parent.is_symlink() for parent in parents)
            or any(_stamp(file.lstat()) != stamp for file, stamp in snapshots.items())):
        return UNAVAILABLE
    return 'match' if digest.hexdigest() == fingerprint else 'differ'


def _build(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('invalid_build_record')
            result[key] = value
        return result

    value = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
    if (type(value) is not dict or set(value) != {'schema', 'source_version', 'runtime_sha256'}
            or type(value['schema']) is not int or value['schema'] != 1
            or type(value['source_version']) is not str
            or re.fullmatch(r'[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}', value['source_version']) is None
            or type(value['runtime_sha256']) is not str
            or re.fullmatch(r'[0-9a-f]{64}', value['runtime_sha256']) is None):
        raise ValueError('invalid_build_record')
    return value['source_version'], value['runtime_sha256']


def _version(callback):
    try:
        value = callback()
        if type(value) is not str or len(value) > 256:
            return UNAVAILABLE
        match = re.match(r'^(\d{1,5}\.\d{1,5}(?:\.\d{1,5})?)(?=$|[ (+-])', value, re.ASCII)
        return match.group(1) if match else UNAVAILABLE
    except Exception:
        return UNAVAILABLE


def report(build_path, kodi_version, skin_id, skin_version, *, python_version=sys.version_info):
    """Callbacks provide local runtime labels only. Never return their raw text."""
    source = fingerprint = UNAVAILABLE
    try:
        path = Path(build_path).absolute()
        if path.name != 'build.json':
            raise ValueError('invalid_build_record')
        snapshots = {}
        source, fingerprint = _build(_read(path, MAX_FILE, snapshots))
        installed = _installed(path, fingerprint, snapshots)
    except Exception:
        # Keep valid record fields even if the separate file check fails.
        installed = UNAVAILABLE
    try:
        identity = skin_id()
        skin = ('Arctic Zephyr Reloaded' if identity == EXPECTED_SKIN else
                'other skin' if type(identity) is str and identity else UNAVAILABLE)
    except Exception:
        skin = UNAVAILABLE
    skin_release = _version(skin_version) if skin == 'Arctic Zephyr Reloaded' else UNAVAILABLE
    parts = python_version[:3] if isinstance(python_version, (tuple, list)) else ()
    python = ('.'.join(str(v) for v in parts) if len(parts) == 3
              and all(type(v) is int and 0 <= v <= 99999 for v in parts) else UNAVAILABLE)
    return '\n'.join([
        'HomeFX Development Video — local build information',
        'Source version: ' + source,
        'Runtime fingerprint: ' + fingerprint,
        'The recorded fingerprint identifies bundled code and artwork. It is not the ZIP checksum or a signature.',
        'Installed runtime files: ' + installed,
        'Compares expected files on disk with the local build record. Extra files and app settings are excluded.',
        'A match cannot prove authenticity or identify code already loaded in memory.',
        'Kodi: ' + _version(kodi_version),
        'Python: ' + python,
        'Active skin: ' + skin,
        'Skin version: ' + skin_release,
        'No account files, settings, tokens or profile paths were read.',
        'No network, login, private storage, widget or playback test was run.',
        'Installed versions do not establish skin compatibility or TV acceptance.',
    ])
