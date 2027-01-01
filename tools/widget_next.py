"""Check a known successor of one saved Video episode. No media or dispatch."""
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock
from typing import Callable

from tools.episode_origin import EpisodeOrigin
from tools.native_next import next_identity
from tools.native_series import reconcile_snapshot
from resources.lib.playback_events import _integer


@dataclass(frozen=True, slots=True, repr=False)
class WidgetSeries:
    """Trusted complete, unfiltered synthetic series for the originating profile.

    guard() must be a pure local profile and revision flag check. Return
    None on success with no I/O or event processing. No filtered widget
    page can establish complete series membership.
    """
    generation: int
    as_of: datetime
    rows: list
    guard: Callable


def _series_rows(snapshot, show_id, *, detach, evidence):
    """Validate every row. Only outgoing evidence needs a detached projection."""
    if (type(snapshot.as_of) is not datetime or snapshot.as_of.tzinfo is not timezone.utc
            or type(snapshot.rows) is not list or len(snapshot.rows) > 5000):
        return None
    result = [] if detach else snapshot.rows
    for row in snapshot.rows:
        if type(row) is not dict or row.get('playable', False) is not False:
            return None
        release = row.get('release_at')
        parent = row.get('show_trakt_id', show_id)
        pause = row.get('last_played')
        if (not _integer(parent, 1) or parent != show_id or row.get('show_id') != show_id
                or type(release) is not datetime or release.tzinfo is not timezone.utc
                or row.get('release_status') != ('aired' if release <= snapshot.as_of else 'upcoming')
                or pause is not None and (type(pause) is not datetime or pause.tzinfo is not timezone.utc
                                           or pause > snapshot.as_of)):
            return None
        if detach:
            # Project required fields once. Never copy display metadata or
            # introduce absent optional fields in the detached evidence.
            item = {'kind': row['kind'], 'show_id': row['show_id'], 'season': row['season'],
                    'episode': row['episode'], 'trakt_id': row['trakt_id'], 'release_at': release,
                    'release_status': row['release_status'], 'watched': row['watched'],
                    'aired_unwatched': row['aired_unwatched'], 'progress': row['progress']}
            if 'last_played' in row:
                item['last_played'] = pause
            if 'id' in row:
                item['id'] = row['id']
            result.append(item)
        else:
            item = row
        if evidence is not None:
            # Keep the exact scalars sent to reconciliation. The optional
            # parent is validated here but omitted from the native view.
            evidence.append((item['kind'], item['show_id'], item['season'], item['episode'], item['trakt_id'],
                             item['release_at'], item['release_status'], item['watched'], item['aired_unwatched'],
                             item['progress'], item.get('last_played'), 'id' in item, item.get('id'),
                             parent if 'show_trakt_id' in row else None))
    return result


def _unchanged(rows, saved):
    if type(rows) is not list or len(rows) != len(saved):
        return False
    for row, old in zip(rows, saved):
        # Equality alone could confuse flags with integers or accept
        # different time zones. A replacement needs full validation.
        if (type(row) is not dict or row['kind'] is not old[0] or row['show_id'] is not old[1]
                or row['season'] is not old[2] or row['episode'] is not old[3]
                or row['trakt_id'] is not old[4] or row['release_at'] is not old[5]
                or row['release_status'] is not old[6] or row['watched'] is not old[7]
                or row['aired_unwatched'] is not old[8] or row['progress'] is not old[9]
                or row.get('last_played') is not old[10] or ('id' in row) != old[11]
                or row.get('id') is not old[12] or ('show_trakt_id' in row) != (old[13] is not None)
                or row.get('show_trakt_id') is not old[13] or row.get('playable', False) is not False):
            return False
    return True


class WidgetNext:
    """A proposal only. Re-read after the prompt, even for the same coordinates."""

    def __init__(self, origin, generation, successor, successor_id, read):
        if (type(origin) is not EpisodeOrigin or not _integer(generation, 1)
                or type(successor) is not dict or type(successor.get('kind')) is not str
                or not _integer(successor_id, 1) or successor_id == origin._item[-1] or not callable(read)):
            raise ValueError('invalid_successor')
        completed = origin.identity
        pair = dict(generation=generation, completed=completed, next=successor, aired=True, watched=False)
        following = next_identity(completed, pair, generation)
        if following is None:
            raise ValueError('invalid_successor')
        self._origin, self._generation = origin, generation
        self._ids = origin._item[-1], successor_id
        self._completed, self._successor = completed, following
        self._read, self._lock = read, Lock()
        self._latest = self._evidence = None

    def __reduce__(self):
        raise TypeError('noncopyable_next')

    @property
    def origin(self):
        return self._origin

    @property
    def generation(self):
        return self._generation

    @property
    def successor(self):
        return dict(self._successor)

    def _checked(self, snapshot, *, detach=False, remember=True):
        if snapshot.guard() is not None:
            raise ValueError
        if (snapshot is self._latest and self._evidence is not None
                and _unchanged(snapshot.rows, self._evidence)):
            if not detach:
                return None
            # An unchanged publication can reuse its relationship check.
            # Still project a fresh independent view for native validation.
            rows = _series_rows(snapshot, self._completed['show_trakt_id'], detach=True, evidence=None)
            if rows is None:
                raise ValueError
            return rows
        self._evidence = None
        evidence = [] if remember else None
        rows = _series_rows(snapshot, self._completed['show_trakt_id'], detach=detach, evidence=evidence)
        pair = reconcile_snapshot(self._completed, self._successor, self._generation, rows)
        if pair is None or pair[1] != self._ids:
            raise ValueError
        self._evidence = evidence
        return rows if detach else None

    def retained(self):
        """Veto a late revision or row change without another series or origin read.

        Call only after the surrounding adapter has checked ownership. This
        cannot replace a fresh series read after the viewer decides.
        """
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if self._latest is None:
                return False
            self._checked(self._latest)
            return True
        except Exception:
            self._read = self._latest = self._evidence = None
            return False
        finally:
            self._lock.release()

    def _candidate(self, origin, *, final=False):
        source, show, _, selection = self._origin._source
        route = source, show, self._successor['season'], selection
        if (self._read is None or self._latest is None or type(origin) is not EpisodeOrigin
                or origin is self._origin or origin._source != route
                or origin.identity != self._successor or origin._item[-1] != self._ids[1]
                or not self._origin.valid() or not origin.valid()):
            raise ValueError
        # The successor probe may have refreshed the original list. Finish
        # all view probes before checking the retained series revision.
        if final and not self._origin.valid():
            raise ValueError
        self._checked(self._latest)

    def candidate(self, origin):
        """Preflight the explicit selection without consuming it or reading series data."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            self._candidate(origin)
            return True
        except Exception:
            return False
        finally:
            self._lock.release()

    def matches(self, origin, *, policy=None, exclusive=None):
        """Check one explicit selection against the retained proposal and fresh facts.

        The caller must independently hold the approval for the original view.
        An optional policy checks ownership and corrections around view
        probes. The exclusive flag must be a pure local read.
        Matching never selects a source or authorizes playback.
        """
        if not self._lock.acquire(blocking=False):
            return False
        try:
            self._candidate(origin, final=True)
            if policy is not None and policy() is not True:
                raise ValueError
            snapshot = self._fresh(self._completed['show_trakt_id'], exclusive)
            if not origin.valid() or policy is not None and policy() is not True:
                raise ValueError
            # Both views can process a late revision. Only pure checks may
            # follow their final probes, including a check of the old offer.
            self._retain(snapshot)
            self._read = None
            return True
        except Exception:
            self._read = self._latest = self._evidence = None
            return False
        finally:
            self._lock.release()

    def _retain(self, snapshot, *, detach=False, remember=True):
        # A refresh or view probe can invalidate the evidence the viewer saw.
        # Check it before replacement, scanning a shared snapshot only once.
        if self._latest is not None and self._latest is not snapshot:
            self._checked(self._latest)
        rows = self._checked(snapshot, detach=detach, remember=remember)
        self._latest = snapshot
        return rows

    def _fresh(self, show_id, exclusive):
        snapshot = self._read(show_id)
        # A saved-view poll can restore ownership lost inside the series
        # reader. Check the response before invoking either view guard.
        if (exclusive is not None and exclusive() is not True
                or type(snapshot) is not WidgetSeries or not _integer(snapshot.generation, 1)
                or snapshot.generation != self._generation or not self._origin.valid()):
            raise ValueError
        return snapshot

    def rows(self, show_id):
        """Supply fresh evidence to the native offer. A failed read retires the proposal."""
        return self._read_rows(show_id, self._origin.valid)

    def _after_policy(self, show_id, exclusive):
        # review_and_offer just validated this exact origin, then checked
        # exclusive ownership and corrections. No intervening view poll.
        return self._read_rows(show_id, None, exclusive)

    def _read_rows(self, show_id, check_origin, exclusive=None):
        if not self._lock.acquire(blocking=False):
            return None
        try:
            if (self._read is None or not _integer(show_id, 1) or show_id != self._completed['show_trakt_id']
                    or check_origin is not None and not check_origin()):
                raise ValueError
            # Saved review rechecks the very first projection. Ordinary
            # row consumers need no second series-sized allocation.
            return self._retain(self._fresh(show_id, exclusive), detach=True, remember=exclusive is not None)
        except Exception:
            self._read = self._latest = self._evidence = None
            return None
        finally:
            self._lock.release()
