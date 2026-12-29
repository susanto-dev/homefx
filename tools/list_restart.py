"""Offline restart rehearsal for one pending list change in a private fixture.

Callbacks are trusted synthetic code. The fixture directory and its ancestors
must stay under the harness's control. This records no names or credentials.
A lost or damaged journal requires investigation, never automatic redelivery.
"""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat

from tools.list_recovery import ListChange, ListRecovery, ListRef, WATCHLIST
from resources.lib.state import _check_existing_target, _check_parent_chain, _locked, _lock_path, _save
from resources.lib.trakt_preferences import _account_key, PreferencesError


class RestartRecovery:
    """Use an existing private POSIX directory and a verified (UUID, generation) probe."""

    def __init__(self, profile, current, record, read_membership):
        self._path = Path(profile).absolute() / 'simulated-list-change.json'
        self._current = current
        self._record = record
        self._read = read_membership

    def _identity(self):
        try:
            account, generation = self._current()
            if type(account) is str and type(generation) is int and 0 <= generation < 2 ** 63:
                key = _account_key(account)
                # Namespace only. The directory is private, not tamper-proof.
                return hashlib.sha256(os.fsencode(self._path) + key.encode('ascii')).hexdigest(), generation
        except Exception:
            return None
        return None

    def _save(self, row):
        _save(self._path, row)
        directory = os.open(self._path.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def _load(self, identity):
        if not _check_existing_target(self._path) or self._path.stat().st_mode & 0o077:
            raise ValueError
        with self._path.open('rb') as stream:
            raw = stream.read(513)
        if len(raw) > 512:
            raise ValueError
        row = json.loads(raw.decode('ascii'))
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
        try:
            if os.name != 'posix' or _check_parent_chain(self._path):
                return 'unavailable'
            info = self._path.parent.stat()
            if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
                return 'unavailable'
            first = not _check_existing_target(_lock_path(self._path))
            with _locked(self._path):
                if first and not _check_existing_target(self._path):
                    self._save(['v1'])
                identity = self._identity()
                if identity is None:
                    return 'stale'
                pending = self._load(identity)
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
        except PreferencesError:
            return 'stale'
        except (OSError, ValueError, RecursionError, sqlite3.Error):
            return 'unavailable'
