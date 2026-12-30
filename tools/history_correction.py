"""One explicit history correction against complete, synthetic viewing snapshots.

A recorder accepts a single intent, never a transport request. Keep the session
until the outcome is observed. No credentials, durable queue or automatic replay.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sys
from threading import Lock

from tools.action_reply import definitive_rejection

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.trakt_actions import ActionResult, prepare
from resources.lib.trakt_client import ApiError


def _id(value):
    return type(value) is int and 0 < value < 10 ** 20


def _utc(value):
    return type(value) is datetime and value.tzinfo is timezone.utc


@dataclass(frozen=True, slots=True, repr=False)
class HistoryView:
    generation: int
    kind: str
    trakt_id: int
    plays: tuple[tuple[int, datetime], ...]
    complete: bool

    def index(self):
        """Reject partial pages, duplicate viewing IDs and ambiguous times."""
        if (self.complete is not True or type(self.generation) is not int or self.generation < 0
                or type(self.kind) is not str or self.kind not in ('movie', 'episode')
                or not _id(self.trakt_id) or type(self.plays) is not tuple):
            return None
        result = {}
        for row in self.plays:
            if (type(row) is not tuple or len(row) != 2 or not _id(row[0])
                    or row[0] in result or not _utc(row[1])):
                return None
            result[row[0]] = row[1]
        return result


@dataclass(frozen=True, slots=True, repr=False)
class Correction:
    generation: int
    kind: str
    trakt_id: int
    operation: str
    viewing_id: int | None
    watched_at: datetime
    stays_watched: bool


def _plan(view, plays, operation, viewing_id, watched_at):
    if type(operation) is not str:
        return None
    if operation == 'mark_watched':
        if viewing_id is not None or not _utc(watched_at) or watched_at in plays.values():
            return None
        try:
            prepare('mark_watched', view.kind, view.trakt_id, watched_at)
        except ApiError:
            return None
    else:
        if watched_at is not None or not plays:
            return None
        if operation == 'undo_latest' and viewing_id is None:
            latest = max(plays.values())
            candidates = [key for key, stamp in plays.items() if stamp == latest]
            if len(candidates) != 1:
                return None
            viewing_id = candidates[0]
        elif operation != 'remove_selected' or not _id(viewing_id) or viewing_id not in plays:
            return None
        watched_at = plays[viewing_id]
    return Correction(view.generation, view.kind, view.trakt_id, operation, viewing_id,
                      watched_at, viewing_id is not None and len(plays) > 1)


class HistoryCorrection:
    """Bind one prompt to a single title, account and exact set of plays."""

    def __init__(self, view, current_generation, sole_reporter, read, record):
        self._view = view
        self._plays = view.index() if type(view) is HistoryView else None
        self._current, self._sole = current_generation, sole_reporter
        self._read, self._record = read, record
        self._lock = Lock()
        self._pending = None
        self._closed = False

    def __reduce__(self):
        raise TypeError('noncopyable_history_correction')

    def _account(self):
        generation = self._current()
        return type(generation) is int and generation == self._view.generation and self._sole() is True

    def _reload(self):
        ref = self._view
        # A subsequent account or history read could restore ownership
        # lost inside the confirmation. Stop before invoking either.
        if self._sole() is not True or not self._account():
            return None
        fresh = self._read(ref.generation, ref.kind, ref.trakt_id)
        if (type(fresh) is not HistoryView or self._sole() is not True or not self._account()
                or (fresh.generation, fresh.kind, fresh.trakt_id) != (ref.generation, ref.kind, ref.trakt_id)):
            return None
        return fresh.index()

    def choose(self, operation, confirm, *, viewing_id=None, watched_at=None):
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if self._closed:
                return 'closed'
            if self._pending:
                return 'pending'
            if self._plays is None:
                return 'invalid'
            intent = _plan(self._view, self._plays, operation, viewing_id, watched_at)
            return self._attempt(intent, confirm) if intent else 'invalid'
        finally:
            self._lock.release()

    def _attempt(self, intent, confirm):
        try:
            if self._sole() is not True or not self._account():
                return 'blocked'
            if confirm(intent) is not True:
                return 'cancelled'
            # The latest play may have changed while the dialog was open.
            if self._reload() != self._plays or self._sole() is not True or not self._account():
                return 'blocked'
        except Exception:
            return 'blocked'
        first = self._pending is None
        self._pending = intent
        try:
            result = self._record(intent)
            # A competing reporter can change the remaining history while
            # the recorder handles this intent. Keep the checkpoint until
            # an exclusive read confirms the exact delta.
            if (self._sole() is True and self._account() and type(result) is ActionResult
                    and type(result.outcome) is str and type(result.reason) is str):
                if first and definitive_rejection(result):
                    self._closed = True
                    return result.outcome
                reasons = ('removed',) if intent.viewing_id else ('added', 'updated')
                if result.outcome == 'confirmed' and result.reason in reasons and result.retry_after is None:
                    self._closed = True
                    return 'still_watched' if intent.stays_watched else 'confirmed'
        except Exception:
            # The recorder may have accepted the change before losing the reply.
            return 'pending'
        return 'pending'

    def check(self, *, retry_removal=None):
        """Never resend a lost mark. A second play could duplicate the first."""
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if self._closed or not self._pending:
                return 'closed' if self._closed else 'idle'
            try:
                if self._sole() is not True:
                    return 'blocked'
                current = self._reload()
                if self._sole() is not True:
                    return 'blocked'
                if not self._account():
                    return 'pending'
            except Exception:
                return 'pending'
            if current is None:
                return 'pending'
            intent = self._pending
            if current == self._plays:
                if intent.viewing_id and retry_removal is not None:
                    return self._attempt(intent, retry_removal)
                return 'unchanged'
            expected = self._plays.copy()
            if intent.viewing_id:
                del expected[intent.viewing_id]
            else:
                new_ids = current.keys() - expected.keys()
                if len(new_ids) != 1:
                    return 'pending'
                expected[new_ids.pop()] = intent.watched_at
            if current != expected:
                return 'pending'
            self._closed = True
            return 'still_watched' if intent.stays_watched else 'observed'
        finally:
            self._lock.release()
