"""Private per-title rehearsal for synthetic local Video recordings only."""
from datetime import datetime
from hashlib import sha256
import json
from threading import Lock

from tools.direct_selection import _title
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_playback import _check_fixture, _partial_sample
from tools.private_checkpoint import PrivateCheckpoint
from tools.resume_choice import Activity, _edition, _utc
from tools.source_grants import FixtureRecorder
from tools.widget_source import WidgetSource
from resources.lib.playback_events import MAX_SECONDS, _integer, _seconds


def _digest(fields):
    return sha256(json.dumps(fields, sort_keys=True, allow_nan=False).encode('ascii')).hexdigest()


def _target(owner, identity, fixture, edition, episode_id):
    _check_fixture(fixture)
    title = _title(identity)
    if title is None or not _edition(edition):
        raise ValueError
    if title['kind'] == 'episode':
        if not _integer(episode_id, 1):
            raise ValueError
    elif episode_id is not None:
        raise ValueError
    return _digest([owner, title]), _digest([owner, title, fixture, edition, episode_id])


def _valid_digest(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _stamp(owner, row):
    # Detect accidental corruption in the private profile. This checksum
    # does not authenticate a file supplied by an untrusted party.
    if (type(row) is not list or len(row) != 8
            or not _integer(row[2], 1) or tuple(row[1:3]) != owner
            or not _valid_digest(row[3]) or type(row[4]) is not str
            or _digest(row[:-1]) != row[-1]):
        raise ValueError
    if row[0] == 'v1':
        if not _partial_sample(row[5], row[6]):
            raise ValueError
    elif (row[0] != 'v1-retired' or row[5] is not None
          or not _seconds(row[6], MAX_SECONDS) or not row[6]):
        raise ValueError
    return _time(row[4])


def _time(value):
    if type(value) is not str:
        raise ValueError
    at = datetime.fromisoformat(value)
    if not _utc(at) or at.isoformat() != value:
        raise ValueError
    return at


_MAX_TITLES = 32


def _entries(owner, data, key, validated=None):
    if data == ['v1']:
        return {}, None, None
    if type(data) is not list or not data:
        raise ValueError
    if data[0] != 'v2':
        # A legacy stop has no separate title key. Keep its original
        # single-slot replacement rules until the next successful write.
        # Preserve the last global clock even if a different movie
        # replaces this legacy row. A delayed stop must not revive it.
        stamp = _stamp(owner, data)
        return {key: data}, stamp, stamp
    if (len(data) != 4 or type(data[1]) is not list or not 1 <= len(data[1]) <= _MAX_TITLES
            or data[3] != _digest(data[:3])):
        raise ValueError
    floor = None if data[2] is None else _time(data[2])
    entries = {}
    selected = None
    for item in data[1]:
        if type(item) is not list or len(item) != 2:
            raise ValueError
        title, row = item
        if not _valid_digest(title) or title in entries:
            raise ValueError
        # The complete v2 payload checksum was recomputed above. For an
        # unchanged journal, only the selected row needs another stamp.
        if title == key or validated != data[3]:
            stamp = _stamp(owner, row)
            if floor is not None and stamp < floor:
                raise ValueError
            if title == key:
                selected = stamp
        entries[title] = row
    return entries, floor, selected


class LocalRestart(PrivateCheckpoint):
    """Keep one measured stop per title. Bind a pure current-account probe at construction.

    Call save before returning focus. The supplied UTC instant and edition
    are fixture attestations. A checkpoint never issues a seek or a report.
    """

    _byte_limit = 16384

    def __init__(self, profile, current):
        super().__init__(profile, 'simulated-local-stop.json', current)
        self._owner = self._identity()
        self._lock = Lock()
        self._validated_v2 = None

    def _transaction(self, action):
        # A view probe can reenter this object during the final save check.
        # Never wait on our own private checkpoint reservation.
        if not self._lock.acquire(blocking=False):
            return None
        try:
            return super()._transaction(action)
        finally:
            self._lock.release()

    def _owns(self, account, generation):
        return (_integer(generation, 1) and self._owner is not None
                and self._checkpoint_identity(account, generation) == self._owner == self._identity())

    def save(self, source, callbacks, *, edition, at):
        if (type(source) is not WidgetSource or callbacks is None or not _utc(at)
                or not source._lock.acquire(blocking=False)):
            return False
        try:
            return self._write(source, callbacks, edition, at, retire=False, current=None)
        finally:
            source._lock.release()

    def _retire(self, source, callbacks, *, edition, at, current):
        """Only WidgetCompletion may attest watched under the source reservation.

        Keep a timestamp barrier for this exact pause. A terminal event alone
        is never evidence of completion. The final policy probe must be pure.
        """
        if (type(source) is not WidgetSource or not source._lock.locked()
                or callbacks is None or not _utc(at) or not callable(current)):
            return False
        return self._write(source, callbacks, edition, at, retire=True, current=current)

    def _write(self, source, callbacks, edition, at, *, retire, current):
        try:
            binding = source._return
            if (binding is None or binding[0] is not callbacks or callbacks is not source.local_callbacks
                    or not callbacks.terminal_accepted or type(binding[1]) not in (ListOrigin, EpisodeOrigin)
                    or not self._owns(source._account, source._generation)):
                return False
            origin = binding[1]
            menu = source._menu
            selection = menu._local.current
            attached = source._recording_guard(menu, callbacks, selection, source._local)
            if (not attached() or selection._identity != origin.identity
                    or selection._generation != source._generation):
                return False
            fixture = selection._selected._fixture
            episode_id = origin._item[-1] if type(origin) is EpisodeOrigin else None
            target = _target(self._owner, origin.identity, fixture, edition, episode_id)
            if retire:
                sample = selection.snapshot()
                if (not selection._finished or sample.state not in ('ended', 'stopped')
                        or sample.progress is None or sample.progress <= 0):
                    return False
                position, duration = None, sample.duration
            else:
                bookmark = selection.stopped_bookmark()
                if bookmark is None:
                    return False
                position, duration = bookmark['position'], bookmark['duration']

            def verified():
                # Recheck the measured state after waiting for the lock.
                if not origin.valid():
                    return False
                if retire:
                    if selection.snapshot() != sample or not selection._verified_observation(sample.state):
                        return False
                elif selection.stopped_bookmark() != bookmark:
                    return False
                # Bookmark and generation probes can withdraw the saved row.
                # The last view check can itself pump a delayed event.
                if (not source._owned() or not source._view_current(origin, menu)
                        or source._stopped()
                        or not self._owns(source._account, source._generation) or not source._same_account()
                        or retire and current() is not True
                        or source._return is not binding or selection is not source._menu._local.current
                        or callbacks is not source.local_callbacks or not callbacks.terminal_accepted
                        or FixtureRecorder.getPlayingFile(source._local) != fixture
                        or callbacks.sequence != selection._selected._events._sequence
                        or not attached()):
                    return False
                return True

            return self._store(target, at, position, duration, verified, retire=retire)
        except Exception:
            return False

    def _store(self, target, at, position, duration, verified, *, retire=False, require_empty=False):
        """Commit either recorder's observation under the same monotonic stop policy."""
        key, exact = target
        row = ['v1-retired' if retire else 'v1', *self._owner, exact, at.isoformat(), position, duration]
        row.append(_digest(row))

        def commit(owner, data):
            # The first transaction creates an empty marker before commit.
            # Never treat another writer's first actual stop as that marker.
            if owner != self._owner or require_empty and data != ['v1']:
                return False
            entries, floor, previous = _entries(owner, data, key)
            old = entries.get(key)
            if old is None:
                if retire or len(entries) >= _MAX_TITLES or floor is not None and at <= floor:
                    return False
            else:
                if at < previous or at == previous and old != row:
                    return False
                if retire and (old[3] != exact or old[6] != duration):
                    return False
            if verified() is not True:
                return False
            if old != row or data[0] != 'v2':
                entries[key] = row
                rows = [[title, value] for title, value in entries.items()]
                updated = ['v2', rows, floor.isoformat() if floor is not None else None]
                self._save([*updated, _digest(updated)])
            return True

        return self._transaction(commit) is True

    def _revision(self):
        # Atomic saves replace the file. Detect a concurrent stop even
        # when a late view check runs after the last validated read.
        try:
            info = self._path.lstat()
            return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        except OSError:
            return None

    def read(self, account, generation, identity, fixture, edition, *, episode_id=None, include_completion=False):
        """Rebuild a pause for the exact recording.

        Restart comparisons can also request the verified completion that
        retired that pause. A completion has a time but never an offset.
        """
        if not self._owns(account, generation):
            return None

        def inspect(owner, data):
            key, target = _target(owner, identity, fixture, edition, episode_id)
            if owner != self._owner:
                return None
            entries, _, at = _entries(owner, data, key, self._validated_v2)
            # Keep only a checksum under the original owner and transaction
            # lock. Never retain positions or use a file timestamp as proof.
            self._validated_v2 = data[3] if data[0] == 'v2' else None
            row = entries.get(key)
            if row is None:
                return None
            completed = row[0] == 'v1-retired'
            if (row[3] != target or not self._owns(account, generation)
                    or completed and include_completion is not True):
                return None
            return Activity(account, generation, identity, edition, row[6], at, row[5], True, completed=completed)

        result = self._transaction(inspect)
        return result if type(result) is Activity else None
