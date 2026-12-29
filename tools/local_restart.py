"""Private single-stop rehearsal for synthetic local Video recordings only."""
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
from resources.lib.playback_events import _integer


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
    return _digest([owner, title, fixture, edition, episode_id])


def _stamp(owner, row):
    # Detect accidental corruption in the private profile. This checksum
    # does not authenticate a file supplied by an untrusted party.
    if (type(row) is not list or len(row) != 8 or row[0] != 'v1'
            or not _integer(row[2], 1) or tuple(row[1:3]) != owner
            or type(row[3]) is not str or len(row[3]) != 64 or type(row[4]) is not str
            or not _partial_sample(row[5], row[6]) or _digest(row[:-1]) != row[-1]):
        raise ValueError
    at = datetime.fromisoformat(row[4])
    if not _utc(at) or at.isoformat() != row[4]:
        raise ValueError
    return at


class LocalRestart(PrivateCheckpoint):
    """Keep one measured stop. Bind a pure current-account probe at construction.

    Call save before returning focus. The supplied UTC instant and edition
    are fixture attestations. A checkpoint never issues a seek or a report.
    """

    def __init__(self, profile, current):
        super().__init__(profile, 'simulated-local-stop.json', current)
        self._owner = self._identity()
        self._lock = Lock()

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
            binding = source._return
            if (binding is None or binding[0] is not callbacks or callbacks is not source.local_callbacks
                    or not callbacks.terminal_accepted or type(binding[1]) not in (ListOrigin, EpisodeOrigin)
                    or not self._owns(source._account, source._generation)):
                return False
            origin = binding[1]
            selection = source._menu._local.current
            bookmark = selection.stopped_bookmark()
            if (bookmark is None or bookmark['identity'] != origin.identity
                    or bookmark['generation'] != source._generation):
                return False
            episode_id = origin._item[-1] if type(origin) is EpisodeOrigin else None
            target = _target(self._owner, origin.identity, bookmark['fixture'], edition, episode_id)
            row = ['v1', *self._owner, target, at.isoformat(), bookmark['position'], bookmark['duration']]
            row.append(_digest(row))

            def commit(owner, old):
                if owner != self._owner:
                    return False
                if old != ['v1']:
                    previous = _stamp(owner, old)
                    if at < previous or at == previous and old != row:
                        return False
                # Revalidate after waiting for the checkpoint lock. A view
                # probe may pump an account or file switch or queue an event.
                if (not origin.valid() or selection.stopped_bookmark() != bookmark
                        or not self._owns(source._account, source._generation) or not source._owned()
                        or source._return is not binding or selection is not source._menu._local.current
                        or callbacks is not source.local_callbacks or not callbacks.terminal_accepted
                        or FixtureRecorder.getPlayingFile(source._local) != bookmark['fixture']
                        or callbacks.sequence != selection._selected._events._sequence):
                    return False
                if old != row:
                    self._save(row)
                return True

            return self._transaction(commit) is True
        except Exception:
            return False
        finally:
            source._lock.release()

    def read(self, account, generation, identity, fixture, edition, *, episode_id=None):
        """Rebuild only the exact local observation, without guessing a different cut."""
        if not self._owns(account, generation):
            return None

        def inspect(owner, row):
            at = _stamp(owner, row)
            if (owner == self._owner and self._owns(account, generation)
                    and row[3] == _target(owner, identity, fixture, edition, episode_id)):
                return Activity(account, generation, identity, edition, row[6], at, row[5], True)
            return None

        result = self._transaction(inspect)
        return result if type(result) is Activity else None
