"""Rehearse one explicit movie change at a time with synthetic list fixtures.

One session owns the pending outcome for one profile generation. The recorder
receives an intent, never a URL, token or HTTP request. Watchlist and removal
have no corresponding live transport here.
"""
from dataclasses import dataclass, replace
from pathlib import Path
import sys
from threading import Lock

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.trakt_actions import ActionResult, prepare
from resources.lib.trakt_client import ApiError, ListRef, _metadata_text


WATCHLIST = 'watchlist'


@dataclass(frozen=True, slots=True, repr=False)
class ListChange:
    generation: int
    destination: ListRef | str
    movie_id: int
    operation: str

    def valid(self):
        if (type(self.generation) is not int or self.generation < 0
                or type(self.operation) is not str or self.operation not in ('add', 'remove')):
            return False
        if type(self.destination) is str:
            return (self.destination == WATCHLIST and type(self.movie_id) is int
                    and 0 < self.movie_id < 10 ** 20)
        if (type(self.destination) is not ListRef or type(self.destination.owner) is not str
                or type(self.destination.name) is not str or len(self.destination.name) > 1000):
            return False
        # Both directions require the same owned-list and title checks.
        try:
            _metadata_text(self.destination.name)
            prepare('add_movie_to_list', self.destination, self.movie_id)
        except ApiError:
            return False
        return True


@dataclass(frozen=True, slots=True, repr=False)
class Membership:
    """An uncached, independently identified read of the selected movie."""
    generation: int
    destination: ListRef | str
    movie_id: int
    present: bool
    complete: bool

    def matches(self, change):
        target = ListChange(self.generation, self.destination, self.movie_id, change.operation)
        if (self.complete is not True or type(self.present) is not bool or not target.valid()
                or self.generation != change.generation or self.movie_id != change.movie_id):
            return False
        if type(self.destination) is str:
            return change.destination == WATCHLIST
        # Both references must be writable and owned. A rename keeps the list ID.
        return (type(change.destination) is ListRef
                and self.destination.trakt_id == change.destination.trakt_id)


class ListRecovery:
    def __init__(self, current_generation, record, read_membership):
        self._current = current_generation
        self._record = record
        self._read = read_membership
        self._pending = None
        self._busy = Lock()

    def __reduce__(self):
        raise TypeError('noncopyable_list_recovery')

    def _same_account(self, change):
        try:
            generation = self._current()
            return type(generation) is int and generation == change.generation
        except Exception:
            return False

    def choose(self, change, confirm):
        """The prompt identifies the exact action, movie, account and list."""
        if not self._busy.acquire(blocking=False):
            return 'busy'
        try:
            if self._pending is not None:
                return 'pending'
            if type(change) is not ListChange or not change.valid():
                return 'invalid'
            return self._attempt(change, confirm)
        finally:
            self._busy.release()

    def _attempt(self, change, confirm):
        if not self._same_account(change):
            return 'stale'
        try:
            if confirm(change) is not True:
                return 'cancelled'
        except Exception:
            return 'cancelled'
        if not self._same_account(change):
            return 'stale'
        previous = self._pending
        self._pending = change
        try:
            result = self._record(change)
        except Exception:
            return 'pending'
        if not self._same_account(change) or type(result) is not ActionResult:
            return 'pending'
        expected = 'added' if change.operation == 'add' else 'removed'
        if result == ActionResult('confirmed', expected) or (
                change.operation == 'add' and result == ActionResult('already_present', 'already_in_list')):
            self._pending = None
            return result.outcome
        if result.outcome in ('failed', 'not_found'):
            # A rejected retry says nothing about the first missing reply.
            self._pending = previous
            return 'pending' if previous else result.outcome
        return 'pending'

    def check(self):
        """Read only. An unchanged view can still reflect delayed processing."""
        return self._recover(None)

    def request_retry(self, confirm):
        """An explicit retry always needs another fresh read and new consent."""
        return self._recover(confirm)

    def _recover(self, confirm):
        if not self._busy.acquire(blocking=False):
            return 'busy'
        try:
            change = self._pending
            if change is None:
                return 'idle'
            if not self._same_account(change):
                return 'stale'
            try:
                view = self._read(change)
            except Exception:
                return 'pending'
            if not self._same_account(change):
                return 'stale'
            if type(view) is not Membership or not view.matches(change):
                return 'pending'
            if view.present == (change.operation == 'add'):
                self._pending = None
                return 'observed'
            change = replace(change, destination=view.destination)
            self._pending = change
            if confirm is None:
                return 'unchanged'
            return self._attempt(change, confirm)
        finally:
            self._busy.release()
