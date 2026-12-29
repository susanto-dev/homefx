"""Offline restart rehearsal for one pending list change in a private fixture.

Callbacks are trusted synthetic code. The fixture directory and its ancestors
must stay under the harness's control. This records no names or credentials.
A lost or damaged journal requires investigation, never automatic redelivery.
"""
from tools.list_recovery import ListChange, ListRecovery, ListRef, WATCHLIST
from tools.private_checkpoint import PrivateCheckpoint
from resources.lib.trakt_preferences import PreferencesError


class RestartRecovery(PrivateCheckpoint):
    """Use an existing private POSIX directory and a verified (UUID, generation) probe."""

    def __init__(self, profile, current, record, read_membership):
        super().__init__(profile, 'simulated-list-change.json', current)
        self._record = record
        self._read = read_membership

    @staticmethod
    def _load(identity, row):
        if row == ['v1']:
            return None
        if type(row) is not list or len(row) != 6 or row[0] != 'v1':
            raise ValueError
        _, key, generation, destination, movie, operation = row
        if (key, generation) != identity:
            raise PreferencesError('stale')
        if destination != WATCHLIST:
            # Only the stable ID is saved. A retry needs a fresh owned name.
            destination = ListRef(destination, 'me', 'Pending list', True)
        change = ListChange(generation, destination, movie, operation)
        if not change.valid():
            raise ValueError
        return change

    def choose(self, change, confirm):
        return self._run(lambda session: session.choose(change, confirm))

    def check(self):
        return self._run(lambda session: session.check())

    def request_retry(self, confirm):
        return self._run(lambda session: session.request_retry(confirm))

    def _run(self, command):
        def execute(identity, row):
            pending = self._load(identity, row)
            saved = pending is not None
            save_failed = False

            def generation():
                return identity[1] if self._identity() == identity else None

            def record(change):
                nonlocal saved, save_failed
                if not saved:
                    destination = change.destination
                    if type(destination) is ListRef:
                        destination = destination.trakt_id
                    try:
                        self._save(['v1', *identity, destination, change.movie_id, change.operation])
                    except OSError:
                        save_failed = True
                        return None
                    saved = True
                if generation() != change.generation:
                    return None
                return self._record(change)

            session = ListRecovery(generation, record, self._read)
            session._pending = pending
            result = command(session)
            if saved and session._pending is None:
                self._save(['v1'])
            return 'unavailable' if save_failed else result

        return self._transaction(execute)
