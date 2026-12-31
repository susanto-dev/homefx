"""Offline Home pin layout codec. No files, title cache or account access.

The caller supplies a stable namespace scoped to the profile and account.
Digests are opaque matching keys, not encryption or proof of access.
"""
from hashlib import sha256
import json
import re

from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError


_FRAME = json.JSONEncoder(ensure_ascii=False, separators=(',', ':'))


def _validate_namespace(namespace):
    if type(namespace) is not str or not namespace or re.search(r'[\ud800-\udfff]', namespace):
        raise PlaylistError('invalid_layout')


def _digest(namespace, row):
    # Typed JSON fields keep creator names and decimal IDs unambiguous.
    frame = _FRAME.encode([namespace, row.creator, row.id, row.private])
    return sha256(frame.encode('utf-8')).hexdigest()


def encode_layout(rows, namespace):
    """Return detached pairs in Settings order, including hidden pins."""
    _validate_namespace(namespace)
    if type(rows) is not HomeRows:
        raise PlaylistError('invalid_layout')
    return [[_digest(namespace, row), visible] for row, visible in rows.settings()]


def _parse(data):
    if type(data) is not list or len(data) > 100:
        raise PlaylistError('invalid_layout')
    pins = {}
    for pair in data:
        if (type(pair) is not list or len(pair) != 2 or type(pair[0]) is not str
                or not re.fullmatch('[0-9a-f]{64}', pair[0]) or type(pair[1]) is not bool
                or pair[0] in pins):
            raise PlaylistError('invalid_layout')
        pins[pair[0]] = pair[1]
    return pins


def restore_layout(catalogue, namespace, data):
    """Reconcile a complete validated layout against one fresh guarded snapshot."""
    _validate_namespace(namespace)
    pins = _parse(data)
    rows = HomeRows(catalogue)
    if not pins:
        # Keep both access checks even when there are no headers to match.
        catalogue._checked_remaining()
        return rows

    # Keep only saved keys in Settings order. A validated snapshot has
    # unique playlist IDs, so each match settles one pin, hidden or visible.
    matches = dict.fromkeys(pins)
    missing = len(pins)
    for row in catalogue.find():
        key = _digest(namespace, row)
        if key in matches:
            matches[key] = row.id
            missing -= 1
            if not missing:
                break
    rows._pins = {list_id: pins[key] for key, list_id in matches.items() if list_id is not None}
    return rows
