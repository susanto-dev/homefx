"""Private offline checkpoint for one synthetic viewing correction.

The trusted harness owns the profile and callbacks. Persist a fingerprint of
the starting plays instead of a history dump. Only explicit check() reads
back an uncertain result. No transport, unattended dispatch or user data.
"""
from dataclasses import replace
from datetime import datetime
import hashlib
import json
from tools.history_correction import HistoryCorrection, HistoryView, _id, _plan, _utc
from tools.history_prompt import choose_correction, describe
from tools.private_checkpoint import PrivateCheckpoint
from tools.reporting_restart import HISTORY_FILE, ReportingRestart


def _checksum(data):
    return hashlib.sha256(json.dumps(data, allow_nan=False).encode('ascii')).hexdigest()


def _fingerprint(fields, plays):
    rows = [(key, value.isoformat()) for key, value in sorted(plays.items())]
    return _checksum([fields, rows])


class HistoryRestart(PrivateCheckpoint):
    """One private POSIX profile. A verified account probe returns (UUID, generation)."""

    def __init__(self, profile, current, sole_reporter, read, record):
        super().__init__(profile, HISTORY_FILE, current)
        self._sole = sole_reporter
        self._read, self._record = read, record

    def choose(self, view, operation, confirm, *, viewing_id=None, watched_at=None):
        def start(session):
            return session.choose(operation, confirm, viewing_id=viewing_id, watched_at=watched_at)
        return self._run(lambda: view, start)

    def prompt(self, view, pick, confirm, *, watched_at):
        """Keep both synthetic pickers and confirmation inside the profile reservation."""
        return self.prompt_from_reader(lambda: view, pick, confirm, watched_at=watched_at)

    def prompt_from_reader(self, load_view, pick, confirm, *, watched_at):
        """Read the selected baseline only after reserving an idle profile."""
        return self._run(load_view, lambda session: choose_correction(session, pick, confirm, watched_at))

    def prompt_retry(self, confirm):
        """Only an unchanged removal can reach the new confirmation dialog."""
        return self.check(retry_removal=lambda intent: confirm(describe(intent, retry=True)))

    def check(self, *, retry_removal=None):
        return self._run(None, None, retry_removal)

    def _run(self, load_view, start, retry=None):
        return self._transaction(lambda identity, row: self._resume(identity, row, load_view, start, retry))

    def _resume(self, identity, row, load_view, start, retry):
        def generation():
            return identity[1] if self._identity() == identity else None

        # This transaction already holds the history lock. A reporter
        # cannot reserve until we finish. Never attribute another pending
        # sink's observation to this correction, even on readback.
        if generation() is None:
            return 'stale'
        reporting = ReportingRestart(self._path.parent, self._current)
        status = reporting._transaction(reporting._state)  # We already hold the history lock.
        if generation() is None:
            return 'stale'
        if status != 'idle':
            return 'blocked' if status == 'pending' else status

        failed = unsent = False

        def record(intent):
            nonlocal failed, unsent
            if start:
                fields = ['v2', *identity, intent.kind, intent.trakt_id, intent.operation,
                          intent.viewing_id, intent.watched_at.isoformat()]
                try:
                    pending = [*fields, _fingerprint(fields, session._plays)]
                    self._save([*pending, _checksum(pending)])
                except OSError:
                    failed = True
                    return None
            # Only this first reservation can be known to be unsent.
            # A removal retry still has an earlier, uncertain delivery.
            try:
                exclusive = self._sole() is True
                if exclusive:
                    if generation() != intent.generation:
                        return None
                    exclusive = self._sole() is True
            except Exception:
                exclusive = False
            if not exclusive:
                unsent = start is not None
                return None
            return self._record(intent)

        if row == ['v1']:
            if not start:
                return 'idle'
            # Only an idle profile needs a baseline. A failed or reentrant
            # reader must not mask a pending correction or reporting conflict.
            session = HistoryCorrection(load_view(), generation, self._sole, self._read, record)
            result = start(session)
        else:
            if type(row) is not list:
                return 'unavailable'
            # The legacy fingerprint needs a fresh history read to verify.
            # Detect accidental damage to new records before using the title.
            if len(row) == 10 and row[0] == 'v2' and _checksum(row[:-1]) == row[-1]:
                row = row[:-1]
            elif len(row) != 9 or row[0] != 'v1':
                return 'unavailable'
            _, account, version, kind, title, operation, target, stamp, digest = row
            if type(version) is not int or (account, version) != identity:
                return 'stale'
            if (kind not in ('movie', 'episode') or not _id(title) or type(stamp) is not str
                    or operation not in ('undo_latest', 'remove_selected', 'mark_watched')
                    or (target is not None if operation == 'mark_watched' else not _id(target))):
                return 'unavailable'
            when = datetime.fromisoformat(stamp)
            if not _utc(when):
                return 'unavailable'
            if start:
                return 'pending'
            # The first read reconstructs the baseline before the
            # in-memory correction session exists. Guard it here too.
            try:
                if self._sole() is not True:
                    return 'blocked'
                if generation() != version:
                    return 'stale'
                if self._sole() is not True:
                    return 'blocked'
                fresh = self._read(version, kind, title)
                if self._sole() is not True:
                    return 'blocked'
            except Exception:
                return 'pending'
            if (generation() != version or type(fresh) is not HistoryView
                    or (fresh.generation, fresh.kind, fresh.trakt_id) != (version, kind, title)):
                return 'pending'
            plays = fresh.index()
            if plays is None:
                return 'pending'
            # Undo only the expected delta in memory to reconstruct the baseline.
            if target is not None:
                plays.setdefault(target, when)
            else:
                matching = [key for key, value in plays.items() if value == when]
                if len(matching) == 1:
                    del plays[matching[0]]
            if _fingerprint(row[:-1], plays) != digest:
                return 'pending'
            baseline = replace(fresh, plays=tuple(plays.items()))
            intent = _plan(baseline, plays, operation, target if operation == 'remove_selected' else None,
                           when if target is None else None)
            if intent is None or (intent.viewing_id, intent.watched_at) != (target, when):
                return 'unavailable'

            # Reconcile against the exact observation used to rebuild the
            # baseline. A retry after confirmation still needs a new read.
            first_read = True

            def read_history(*args):
                nonlocal first_read
                if first_read:
                    first_read = False
                    return fresh
                return self._read(*args)

            session = HistoryCorrection(baseline, generation, self._sole, read_history, record)
            session._pending = intent
            result = session.check(retry_removal=retry)
        if unsent and generation() == identity[1]:
            self._save(['v1'])
            return 'blocked'
        if session._closed:
            self._save(['v1'])
        return 'unavailable' if failed else result
