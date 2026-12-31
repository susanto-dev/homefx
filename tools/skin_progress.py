"""Project one synthetic progress snapshot for display. No seek, offer or playback."""
from dataclasses import dataclass
from datetime import datetime

from tools.direct_selection import _title
from tools.native_series import reconcile_snapshot
from tools.resume_choice import Activity, recommend
from tools.skin_episodes import _EpisodeRevision, _valid_airing
from tools.skin_playlists import PlaylistCatalogue, Title


@dataclass(frozen=True, slots=True, repr=False)
class ProgressSnapshot:
    """One account's fixture data, held stable for this presentation.

    For a show the caller identifies the episode. Neither a show card nor a
    timestamp alone establishes the successor. Supply the known pair and the
    complete synthetic series view together to display Next.
    """
    account: str
    generation: int
    identity: dict
    edition: str
    duration: float
    as_of: datetime
    local: Activity | None = None
    trakt: Activity | None = None
    successor: dict | None = None
    series: list | _EpisodeRevision | None = None
    trakt_completion: Activity | None = None  # Separate evidence for saved Video display.


@dataclass(frozen=True, slots=True, repr=False)
class ProgressView:
    state: str
    label: str = ''


_UNAVAILABLE = ProgressView('unavailable')


def _episode(identity):
    return f"S{identity['season']}E{identity['episode']}"


def _project(title, snapshot):
    identity = _title(snapshot.identity)
    if identity is None or type(identity['kind']) is not str:
        return _UNAVAILABLE
    prefix = ''
    if title.kind == 'movie':
        if identity != dict(kind='movie', trakt_id=title.id):
            return _UNAVAILABLE
    else:
        if identity['kind'] != 'episode' or identity['show_trakt_id'] != title.id:
            return _UNAVAILABLE
        prefix = _episode(identity) + ' · '

    choice = recommend(identity, snapshot.account, snapshot.generation, snapshot.edition,
                       snapshot.duration, as_of=snapshot.as_of, local=snapshot.local, trakt=snapshot.trakt,
                       trakt_completion=snapshot.trakt_completion)
    if choice.state == 'empty':
        return ProgressView('empty')
    if choice.state == 'ask':
        return ProgressView('conflict', prefix + 'Choose a resume position')
    if choice.state == 'review_media':
        return ProgressView('review_media', prefix + 'Check edition and duration')
    if choice.state == 'suggest':
        (origin, position), = choice.options
        source = {'local': 'Local', 'trakt': 'Trakt', 'both': 'Local and Trakt'}[origin]
        minutes, seconds = divmod(int(position), 60)
        return ProgressView('resume', f'{prefix}Resume at {minutes}:{seconds:02} · {source}')
    if choice.state != 'completed':
        return _UNAVAILABLE
    if title.kind == 'show' and snapshot.successor is not None:
        if type(snapshot.series) is _EpisodeRevision:
            if snapshot.series.next_pair(snapshot) is None:
                return _UNAVAILABLE
            return ProgressView('next', 'Next · ' + _episode(snapshot.successor))
        result = reconcile_snapshot(identity, snapshot.successor, snapshot.generation, snapshot.series)
        if result is None or not all(_valid_airing(row, snapshot.as_of) for row in snapshot.series):
            return _UNAVAILABLE
        return ProgressView('next', 'Next · ' + _episode(result[0]['next']))
    return ProgressView('completed', prefix + 'Completed')


def _request(snapshot):
    """Detach the requested pair before a card or account check can change it."""
    if type(snapshot) is not ProgressSnapshot:
        return None
    return _title(snapshot.identity), _title(snapshot.successor)


def progress_for(catalogue, title, snapshot):
    """Call on an accessible card. The row owner rechecks access before display."""
    if type(catalogue) is not PlaylistCatalogue or type(title) is not Title:
        return _UNAVAILABLE
    if snapshot is None:
        return ProgressView('empty') if catalogue.current() else _UNAVAILABLE
    try:
        request = _request(snapshot)
        # Use the latest series facts after both profile checks. A change
        # to the requested title or successor needs a new presentation.
        if (request is None or not catalogue.belongs_to(snapshot.account, snapshot.generation)
                or _request(snapshot) != request or not catalogue.current() or _request(snapshot) != request):
            return _UNAVAILABLE
        return _project(title, snapshot)
    except (KeyError, ValueError, TypeError, OverflowError, AttributeError):
        return _UNAVAILABLE
