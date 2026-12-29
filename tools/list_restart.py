"""Offline restart rehearsal for one pending list change in a private fixture.

Callbacks are trusted synthetic code. The fixture directory and its ancestors
must stay under the harness's control. This records no names or credentials.
A lost or damaged journal requires investigation, never automatic redelivery.
"""
from hashlib import sha256
import json

from tools.list_recovery import ListChange, ListRecovery, ListRef, WATCHLIST
from tools.list_prompt import choose_destination, describe
from tools.private_checkpoint import PrivateCheckpoint
from resources.lib.trakt_preferences import PreferencesError


def _digest(fields):
    # Detect accidental changes in new pending rows, not malicious replacement.
    return sha256(json.dumps(fields, sort_keys=True, allow_nan=False).encode('ascii')).hexdigest()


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
        if type(row) is not list:
            raise ValueError
        if len(row) == 6 and row[0] == 'v1':
            # Older rehearsals only supported movies. Never infer a show.
            _, key, generation, destination, trakt_id, operation = row
            kind = 'movie'
        elif len(row) == 7 and row[0] == 'v2':
            _, key, generation, destination, kind, trakt_id, operation = row
        elif len(row) == 8 and row[0] == 'v3' and _digest(row[:-1]) == row[-1]:
            _, key, generation, destination, kind, trakt_id, operation, _ = row
        else:
            raise ValueError
        if (key, generation) != identity:
            raise PreferencesError('stale')
        if destination != WATCHLIST:
            # Only the stable ID is saved. A retry needs a fresh owned name.
            destination = ListRef(destination, 'me', 'Pending list', True)
        change = ListChange(generation, destination, trakt_id, operation, kind)
        if not change.valid():
            raise ValueError
        return change

    def choose(self, change, confirm):
        return self._run(lambda session: session.choose(change, confirm))

    def check(self):
        return self._run(lambda session: session.check())

    def request_retry(self, confirm):
        return self._run(lambda session: session.request_retry(confirm))

    def prompt(self, generation, kind, trakt_id, operation, *, read_lists, pick, confirm):
        """Choose a destination for an explicit Add or Remove in the synthetic profile."""
        def start(session):
            return choose_destination(session, generation, kind, trakt_id, operation, read_lists, pick, confirm)
        return self._run(start, verify_dialog=True)

    def prompt_retry(self, confirm):
        """Only a complete, unchanged membership can reach another prompt."""
        def retry(session):
            return session.request_retry(lambda change: confirm(describe(change, retry=True)))
        return self._run(retry, verify_dialog=True)

    def _run(self, command, *, verify_dialog=False):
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
                        row = ['v3', *identity, destination, change.kind, change.trakt_id, change.operation]
                        self._save([*row, _digest(row)])
                    except OSError:
                        save_failed = True
                        return None
                    saved = True
                if generation() != change.generation:
                    return None
                return self._record(change)

            session = ListRecovery(generation, record, self._read, verify_dialog=verify_dialog)
            session._pending = pending
            result = command(session)
            if saved and session._pending is None:
                self._save(['v1'])
            return 'unavailable' if save_failed else result

        return self._transaction(execute)
