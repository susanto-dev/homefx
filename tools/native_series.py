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


def _completed_id(rows, completed):
    """Veto missing or undone completion during the required metadata pass.

    A match is provisional until show_progress validates every coordinate,
    uniqueness and the shared show.
    """
    season, episode = completed['season'], completed['episode']
    completed_id = None
    for row in rows:
        if type(row) is not dict:
            return None
        watched, release = row['watched'], row['release_status']
        if (type(row['kind']) is not str or not _integer(row['trakt_id'], 1)
                or ('show_trakt_id' in row and (not _integer(row['show_trakt_id'], 1)
                                               or row['show_trakt_id'] != row['show_id']))
                or ('id' in row and (type(row['id']) is not str
                                     or row['id'] != f"trakt:episode:{row['trakt_id']}"))
                or type(watched) is not bool or type(release) is not str or release == 'unknown_date'
                or row['aired_unwatched'] is not (release == 'aired' and not watched)):
            return None
        if (completed_id is None and type(row['season']) is int and row['season'] == season
                and type(row['episode']) is int and row['episode'] == episode):
            if release != 'aired' or not watched:
                return None
            completed_id = row['trakt_id']
    return completed_id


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
    try:
        completed_id = _completed_id(rows, completed)
        if completed_id is None:
            return None
        following = trakt_views.show_progress(rows, 'next')
    except (ApiError, KeyError, OverflowError):
        return None
    if not following or _identity(following[0]) != successor:
        return None
    evidence = dict(pair, completed=dict(completed), next=dict(successor))
    return evidence, (completed_id, following[0]['trakt_id'])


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
