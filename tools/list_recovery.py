"""Rehearse one explicit movie or show change at a time with synthetic list fixtures.

One session owns the pending outcome for one profile generation. The recorder
receives an intent, never a URL, token or HTTP request. Shows, Watchlist and removal
have no corresponding live transport here.
"""
from dataclasses import dataclass, replace
from pathlib import Path
import sys
from threading import Lock

from tools.action_reply import definitive_rejection

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.trakt_actions import ActionResult, _ident
from resources.lib.trakt_client import ApiError, ListRef, _metadata_text


WATCHLIST = 'watchlist'


@dataclass(frozen=True, slots=True, repr=False)
class ListChange:
    generation: int
    destination: ListRef | str
    trakt_id: int
    operation: str
    kind: str

    def valid_key(self):
        """Validate lookup coordinates only. Dispatch requires valid()."""
        if (type(self.generation) is not int or not 0 <= self.generation < 2 ** 63
                or type(self.kind) is not str or self.kind not in ('movie', 'show') or not _ident(self.trakt_id)
                or type(self.operation) is not str or self.operation not in ('add', 'remove')):
            return False
        if type(self.destination) is str:
            return self.destination == WATCHLIST
        return (type(self.destination) is ListRef and type(self.destination.owner) is str
                and self.destination.owner == 'me' and _ident(self.destination.trakt_id))

    def valid(self):
        if not self.valid_key():
            return False
        if type(self.destination) is str:
            return True
        if (self.destination.writable is not True or type(self.destination.name) is not str
                or len(self.destination.name) > 1000):
            return False
        # Both directions require the same owned-list and title checks.
        try:
            _metadata_text(self.destination.name)
        except ApiError:
            return False
        return True


@dataclass(frozen=True, slots=True, repr=False)
class Membership:
    """An uncached, independently identified read of the selected movie or show."""
    generation: int
    destination: ListRef | str
    trakt_id: int
    present: bool
    complete: bool
    kind: str

    def matches(self, change):
        target = ListChange(self.generation, self.destination, self.trakt_id, change.operation, self.kind)
        if (self.complete is not True or type(self.present) is not bool or not target.valid()
                or self.generation != change.generation or self.kind != change.kind
                or self.trakt_id != change.trakt_id):
            return False
        if type(self.destination) is str:
            return change.destination == WATCHLIST
        # A saved ID only locates the list. The independently read reference
        # above must establish ownership and writability even after a rename.
        return (type(change.destination) is ListRef
                and self.destination.trakt_id == change.destination.trakt_id)


class ListRecovery:
    def __init__(self, current_generation, record, read_membership, *, verify_dialog=False):
        self._verify_dialog = verify_dialog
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
        """The prompt identifies the exact action, title kind and ID, account and list."""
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

    def _read_pending(self, change):
        # Even the second read following consent must prove access itself.
        # Do not pass a writable reference that a reader could echo back.
        if type(change.destination) is ListRef and change.destination.writable is True:
            change = replace(change, destination=ListRef(change.destination.trakt_id, 'me', '', False))
        return self._read(change)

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
        if self._verify_dialog or self._pending is not None:
            # Even a direct retry can race the original submission during
            # consent. Keep its pending checkpoint until explicit readback.
            try:
                fresh = self._read_pending(change) if self._pending is not None else self._read(change)
            except Exception:
                return 'blocked'
            if not self._same_account(change):
                return 'stale'
            if (type(fresh) is not Membership or not fresh.matches(change)
                    or fresh.destination != change.destination or fresh.present == (change.operation == 'add')):
                return 'blocked'
        previous = self._pending
        self._pending = change
        try:
            result = self._record(change)
        except Exception:
            return 'pending'
        if (not self._same_account(change) or type(result) is not ActionResult
                or type(result.outcome) is not str or type(result.reason) is not str):
            return 'pending'
        expected = 'added' if change.operation == 'add' else 'removed'
        # A success cannot carry a retry delay. Comparing the entire
        # reply would let an unvalidated field decide whether to clear
        # the checkpoint, including on a retry of an uncertain action.
        confirmed = result.outcome == 'confirmed' and result.reason == expected
        existing = (change.operation == 'add' and result.outcome == 'already_present'
                    and result.reason == 'already_in_list')
        if result.retry_after is None and (confirmed or existing):
            self._pending = None
            return result.outcome
        if definitive_rejection(result):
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
                view = self._read_pending(change)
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
