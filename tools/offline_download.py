"""In-memory, synthetic offline copies. No paths are opened or media transferred."""
from dataclasses import dataclass
from hashlib import sha256
import re
from secrets import token_hex
from threading import Lock

from tools.direct_selection import _title
from resources.lib.playback_events import _integer
from resources.lib.trakt_preferences import _account_key


MAX_QUOTA = 16 * 1024 * 1024
MAX_CHUNK = 64 * 1024
MAX_CHUNKS = 1024
MAX_TITLES = 64


@dataclass(frozen=True, slots=True, repr=False)
class _Copy:
    rights_key: object
    version: str
    size: int
    digest: str
    data: bytes


class PrivateStorage:
    """One injected, bounded memory capability shared across simulated reopens."""

    def __init__(self, quota):
        if type(quota) is not int or not 1 <= quota <= MAX_QUOTA:
            raise ValueError('invalid_download_quota')
        self._quota = quota
        self._scope = None
        self._copies = {}
        self._lock = Lock()

    def __reduce__(self):
        raise TypeError('private_download_storage')


def _key(identity, episode_id):
    title = _title(identity)
    if title is None:
        return None
    if title['kind'] == 'episode':
        if not _integer(episode_id, 1):
            return None
    elif episode_id is not None:
        return None
    return tuple(sorted(title.items())), episode_id


class DownloadStore:
    """Each opener binds the same profile epoch, account and generation.

    Owner and grant probes are trusted, pure local observations. Rights keys
    identify individual offline grants and must never be recycled. A stream
    authorization alone cannot issue a key. Chunks are invented bytes only.
    """

    def __init__(self, storage, owner, current_owner):
        if type(storage) is not PrivateStorage or type(owner) is not object or not callable(current_owner):
            raise ValueError('invalid_download_store')
        self._storage, self._owner, self._current = storage, owner, current_owner
        self._scope = None

    def bind(self, account, generation):
        storage = self._storage
        if not storage._lock.acquire(blocking=False):
            return False
        try:
            if type(account) is not str or not _integer(generation, 1) or self._current() is not self._owner:
                return False
            scope = self._owner, _account_key(account), generation
            if storage._scope is None:
                storage._scope = scope
            if storage._scope != scope:
                return False
            self._scope = scope
            return True
        except Exception:
            return False
        finally:
            storage._lock.release()

    def _active(self):
        return (self._scope is not None and self._scope == self._storage._scope
                and self._current() is self._owner)

    def save(self, identity, *, episode_id=None, rights_key, size, digest, chunks, offline_grant, cancelled):
        """Stage one bounded stream privately. Publish only a complete verified copy."""
        storage = self._storage
        if not storage._lock.acquire(blocking=False):
            return 'busy'
        try:
            key = _key(identity, episode_id)
            if (not self._active() or key is None or type(rights_key) is not object
                    or not _integer(size, 1) or type(digest) is not str or not re.fullmatch('[a-f0-9]{64}', digest)):
                return 'unavailable'

            def blocked():
                stopped = cancelled()
                if stopped is True:
                    return 'cancelled'
                if (stopped is not False or not self._active() or _key(identity, episode_id) != key
                        or offline_grant() is not True or cancelled() is not False
                        or not self._active() or _key(identity, episode_id) != key):
                    return 'unavailable'
                return None

            reason = blocked()
            if reason:
                return reason
            # Do not make two indistinguishable browser rows for a replaced
            # episode ID, or reuse one episode ID under new coordinates.
            if any(title == key[0] or episode_id is not None and episode_id == prior
                   for title, prior in storage._copies):
                return 'exists'
            if (len(storage._copies) >= MAX_TITLES
                    or size > storage._quota - sum(item.size for item in storage._copies.values())):
                return 'quota'

            data = bytearray()
            stream = iter(chunks)
            for index in range(MAX_CHUNKS + 1):
                reason = blocked()
                if reason:
                    return reason
                try:
                    chunk = next(stream)
                except StopIteration:
                    break
                if (index == MAX_CHUNKS or type(chunk) is not bytes or not 1 <= len(chunk) <= MAX_CHUNK
                        or len(data) + len(chunk) > size):
                    return 'unavailable'
                data.extend(chunk)
            if len(data) != size or sha256(data).hexdigest() != digest:
                return 'unavailable'
            version = '/homefx-rehearsal/offline_' + token_hex(16) + '.mkv'
            entry = _Copy(rights_key, version, size, digest, bytes(data))
            reason = blocked()
            if reason:
                return reason
            storage._copies[key] = entry
            return 'saved'
        except Exception:
            return 'unavailable'
        finally:
            storage._lock.release()

    def titles(self, *, offline_grant):
        """Filter detached titles by a local (identity, episode_id, rights_key) probe."""
        storage = self._storage
        if not storage._lock.acquire(blocking=False):
            return None
        try:
            result = []
            if not self._active() or not callable(offline_grant):
                return None
            for (title, episode_id), entry in storage._copies.items():
                granted = offline_grant(dict(title), episode_id, entry.rights_key)
                if type(granted) is not bool or not self._active():
                    return None
                if granted:
                    result.append(dict(title))
            return tuple(result)
        except Exception:
            return None
        finally:
            storage._lock.release()

    def _entry(self, identity, episode_id, rights_key):
        if self._active():
            entry = self._storage._copies.get(_key(identity, episode_id))
            if entry is not None and entry.rights_key is rights_key:
                return entry
        return None

    def version(self, identity, *, episode_id=None, rights_key):
        """Metadata for explicit deletion even after grant withdrawal. No media access."""
        return self._lookup(identity, episode_id, rights_key, None)

    def fixture(self, identity, *, episode_id=None, rights_key, offline_grant):
        """Verify the stored bytes and current offline rights before local use."""
        if not callable(offline_grant):
            return None
        return self._lookup(identity, episode_id, rights_key, offline_grant)

    def _lookup(self, identity, episode_id, rights_key, grant):
        storage = self._storage
        if not storage._lock.acquire(blocking=False):
            return None
        try:
            entry = self._entry(identity, episode_id, rights_key)
            if entry is None:
                return None
            if grant is not None:
                if (grant() is not True or self._entry(identity, episode_id, rights_key) is not entry
                        or len(entry.data) != entry.size or sha256(entry.data).hexdigest() != entry.digest
                        or grant() is not True or self._entry(identity, episode_id, rights_key) is not entry):
                    return None
            return entry.version
        except Exception:
            return None
        finally:
            storage._lock.release()

    def remove(self, identity, *, episode_id=None, rights_key, expected_fixture, requested):
        if requested is not True:
            return 'ignored'
        storage = self._storage
        if not storage._lock.acquire(blocking=False):
            return 'busy'
        try:
            entry = self._entry(identity, episode_id, rights_key)
            if entry is None or type(expected_fixture) is not str or expected_fixture != entry.version:
                return 'unavailable'
            del storage._copies[_key(identity, episode_id)]
            return 'removed'
        except Exception:
            return 'unavailable'
        finally:
            storage._lock.release()
