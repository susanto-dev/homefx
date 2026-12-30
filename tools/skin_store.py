"""Private pin preferences for one synthetic Home profile. No titles or raw IDs."""
from hashlib import sha256
import json
import re

from tools.private_checkpoint import PrivateCheckpoint
from tools.skin_layout import _parse
from tools.skin_playlists import PlaylistError, _scope
from resources.lib.state import _check_existing_target


_LIMIT = 16 * 1024
_MAX_REVISION = 2 ** 63 - 1
_DIGEST = re.compile('[0-9a-f]{64}')


def _revision(value):
    return type(value) is int and 0 <= value <= _MAX_REVISION


def _pins(data):
    """Copy before probing the profile. Never serialize a caller's mutable list."""
    try:
        return [[key, visible] for key, visible in _parse(data).items()]
    except PlaylistError:
        raise PlaylistError('unavailable') from None


class SkinStore(PrivateCheckpoint):
    """Use one trusted temporary directory per account generation.

    Digests provide a namespace, not anonymity or tamper resistance. A failed
    save may have replaced the file. Always load again before a new edit.
    """

    def __init__(self, profile, current):
        def probe():
            scope = current()
            if type(scope) is not tuple or len(scope) != 2 or not _scope(*scope):
                raise ValueError()
            return scope

        try:
            super().__init__(profile, 'simulated-skin-pins.json', probe)
        except (OSError, TypeError, ValueError):
            raise PlaylistError('unavailable') from None
        self._owner = self._identity()
        if self._owner is not None:
            key, generation = self._owner
            self._namespace = sha256(f'skin-v1:{key}:{generation}'.encode('ascii')).hexdigest()

    def _save(self, row):
        # Bind even the initial empty row. The generic initialization marker
        # must never be accepted as a reset of a previously saved revision.
        if row == ['v1']:
            row = ['skin-v1', self._namespace, 0, []]
        super()._save(row)

    def _read_row(self):
        if not _check_existing_target(self._path) or self._path.stat().st_mode & 0o077:
            raise ValueError()
        with self._path.open('rb') as stream:
            raw = stream.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError()
        row = json.loads(raw.decode('ascii'))
        if (type(row) is not list or len(row) != 4 or row[0] != 'skin-v1'
                or type(row[1]) is not str or not _DIGEST.fullmatch(row[1])
                or not _revision(row[2]) or (row[2] == 0 and row[3] != [])):
            raise ValueError()
        return row[1], row[2], _pins(row[3])

    def _access(self, update=None):
        if self._owner is None or self._identity() != self._owner:
            raise PlaylistError('stale')

        def apply(owner, snapshot):
            namespace, revision, _ = snapshot
            if owner != self._owner or namespace != self._namespace or self._identity() != owner:
                return 'stale'
            if update is None:
                return snapshot
            expected, data, still_current = update
            if revision != expected or (still_current is not None and still_current() is not True):
                return 'stale'
            if revision == _MAX_REVISION:
                return 'unavailable'
            self._save(['skin-v1', namespace, revision + 1, data])
            return revision + 1

        result = self._transaction(apply)
        if type(result) is str:
            raise PlaylistError(result)
        if self._identity() != self._owner:
            raise PlaylistError('stale')
        return result

    def load(self):
        """Return (opaque namespace, revision, ordered [digest, visible] pairs)."""
        return self._access()

    def save(self, namespace, revision, data, still_current=None):
        """Compare and replace under the profile lock, with an optional local pin veto."""
        if (self._owner is None or type(namespace) is not str or namespace != self._namespace
                or not _revision(revision)):
            raise PlaylistError('stale')
        if still_current is not None and not callable(still_current):
            raise PlaylistError('stale')
        return self._access((revision, _pins(data), still_current))
