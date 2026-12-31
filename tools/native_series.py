"""Reconcile an explicitly known episode pair against an offline series view."""
from dataclasses import dataclass
from weakref import ref

from tools.native_next import next_identity
from resources.lib import trakt_views
from resources.lib.playback_events import _integer
from resources.lib.trakt_client import ApiError


def _identity(row):
    return dict(kind='episode', show_trakt_id=row['show_id'],
                season=row['season'], episode=row['episode'])


def reconcile_snapshot(completed, successor, generation, rows):
    """Require a complete, unfiltered Library.series_view from the caller.

    Narrative order can veto a supplied relationship, never establish one.
    Return detached evidence and both episode IDs in narrative order.
    Unknown states could conceal an earlier unwatched episode.
    """
    if (type(rows) is not list or len(rows) > 5000
            or type(completed) is not dict or type(completed.get('kind')) is not str
            or type(successor) is not dict or type(successor.get('kind')) is not str):
        return None
    pair = dict(completed=completed, next=successor, generation=generation, aired=True, watched=False)
    if next_identity(completed, pair, generation) is None:
        return None
    for row in rows:
        if (type(row) is not dict or type(row.get('kind')) is not str
                or not _integer(row.get('trakt_id'), 1)
                or ('show_trakt_id' in row and (not _integer(row['show_trakt_id'], 1)
                                               or row['show_trakt_id'] != row.get('show_id')))
                or ('id' in row and (type(row['id']) is not str
                                     or row['id'] != f"trakt:episode:{row['trakt_id']}"))
                or type(row.get('watched')) is not bool
                or type(row.get('release_status')) is not str
                or row['release_status'] == 'unknown_date'
                or row.get('aired_unwatched') is not (row['release_status'] == 'aired' and not row['watched'])):
            return None
    try:
        following = trakt_views.show_progress(rows, 'next')
    except (ApiError, OverflowError):
        return None
    if not following or _identity(following[0]) != successor:
        return None
    # show_progress has validated every coordinate, including uniqueness
    # and the shared show. Avoid building an identity per watched episode.
    season, episode = completed['season'], completed['episode']
    for row in rows:
        if (row['season'] == season and row['episode'] == episode
                and row['release_status'] == 'aired' and row['watched']
                and _identity(row) == completed):
            evidence = dict(pair, completed=dict(completed), next=dict(successor))
            return evidence, (row['trakt_id'], following[0]['trakt_id'])
    return None


@dataclass(frozen=True, slots=True, repr=False)
class _NextRevision:
    owner: object
    episode_ids: tuple

    def __reduce__(self):
        raise TypeError('private_series')

    def current(self):
        index = self.owner() if type(self.owner) is ref else None
        return type(index) is NextSeries and index._revision is self

    def matches(self, previous, completed, following, generation):
        if not self.current():
            return False
        index = self.owner()
        return (index._previous() is previous and index._generation == generation
                and index._completed == completed and index._successor == following)


class NextSeries:
    """Replace-only offline reader for one ended selection and proposed successor.

    Publish the complete synthetic series after the tagged end. Republish on
    every correction or withdraw on loss. Never use for in-place changes.
    Only the two verified episode IDs survive a publication. Any refresh
    during approval or choice retires that offer, even for identical data.
    """

    def __init__(self, previous, successor):
        self._previous = ref(previous)
        self._completed = dict(previous._identity)
        self._successor = dict(successor) if type(successor) is dict else None
        self._generation = previous._generation
        self._revision = None

    def __reduce__(self):
        raise TypeError('private_series')

    def withdraw(self):
        self._revision = None

    def publish(self, rows):
        self.withdraw()
        previous = self._previous()
        try:
            if previous is None or not previous._finished or not previous._verified_observation('ended'):
                return False
            result = reconcile_snapshot(self._completed, self._successor, self._generation, rows)
        except Exception:
            return False
        if result is None:
            return False
        self._revision = _NextRevision(ref(self), result[1])
        return True

    def __call__(self, show):
        return self._revision if show == self._completed.get('show_trakt_id') else None
