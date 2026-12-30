"""Atomic private checkpoints for offline action and playback rehearsals."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
from threading import local

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.state import _check_existing_target, _check_parent_chain, _locked, _lock_path, _save
from resources.lib.trakt_preferences import _account_key, PreferencesError


_transactions = local()


class PrivateCheckpoint:
    """Serialize read, reconciliation and replacement within a profile lock.

    Use a fixed journal filename under a trusted private fixture directory.
    The lock file marks prior initialization. A missing checkpoint after that
    point cannot establish that the previous change was acknowledged.
    """

    def __init__(self, profile, filename, current):
        self._path = Path(profile).absolute() / filename
        self._current = current

    def _identity(self):
        try:
            account, generation = self._current()
            return self._checkpoint_identity(account, generation)
        except Exception:
            return None

    def _checkpoint_identity(self, account, generation):
        try:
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

    _byte_limit = 512

    def _read_row(self):
        if not _check_existing_target(self._path) or self._path.stat().st_mode & 0o077:
            raise ValueError
        with self._path.open('rb') as stream:
            raw = stream.read(self._byte_limit + 1)
        if len(raw) > self._byte_limit:
            raise ValueError
        return json.loads(raw.decode('ascii'))

    def _transaction(self, action):
        # Dialogs can pump another recorder on the same thread. It cannot
        # acquire this journal until its own caller returns. Keep SQLite
        # arbitration for other threads, processes and distinct journals.
        active = getattr(_transactions, 'active', ())
        if self._path in active:
            return 'unavailable'
        try:
            _transactions.active = (*active, self._path)
            return self._locked_transaction(action)
        finally:
            _transactions.active = active

    def _locked_transaction(self, action):
        try:
            if os.name != 'posix' or _check_parent_chain(self._path):
                return 'unavailable'
            info = self._path.parent.stat()
            if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
                return 'unavailable'
            first = not _check_existing_target(_lock_path(self._path))
            with _locked(self._path):
                if first and not _check_existing_target(self._path):
                    # Other first openers may also have observed no lock.
                    # Claim initialization once under SQLite ownership. Keep
                    # the empty marker even if saving fails or the row is lost.
                    marker = self._path.with_name(self._path.name + '.initialized')
                    os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                    self._save(['v1'])
                identity = self._identity()
                if identity is None:
                    return 'stale'
                return action(identity, self._read_row())
        except PreferencesError:
            return 'stale'
        except (OSError, ValueError, RecursionError, sqlite3.Error):
            return 'unavailable'
