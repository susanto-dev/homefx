"""Offline Search details and explicit entry to Video's personal source picker."""
from dataclasses import dataclass

from tools.skin_episodes import EpisodeChoice
from tools.skin_home import HomeRows
from tools.skin_playlists import ListingInfo, PlaylistError, Title
from tools.skin_progress import _request, progress_for
from tools.skin_source import SkinSource
from tools.skin_unified_search import SearchDetails
from tools.skin_view import _plain
from resources.lib.trakt_widget_ui import _description


@dataclass(frozen=True, slots=True, repr=False)
class SearchPanel:
    """Display only. Refresh on every focus, episode or progress change."""
    state: str
    kind: str = ''
    title_id: int | None = None
    title: str = ''
    episode: str = ''
    progress: str = ''
    actions: tuple = ()
    description: str = ''
    episode_title: str = ''


_UNAVAILABLE = SearchPanel('unavailable')


def _listing_description(info):
    """Format one guarded Home or Search selection for plain display."""
    if type(info) is not ListingInfo:
        return ''
    overview = info.overview
    row = dict(trakt_rating=info.rating, trakt_votes=info.votes)
    if type(overview) is str and len(overview) <= 4096 and overview.strip():
        row['overview'] = overview
    return _plain(_description(row))


def search_panel(rows, selection, snapshot=None, *, episode=None):
    """A series can show progress without granting a source action for that episode."""
    if (type(rows) is not HomeRows or type(selection) is not SearchDetails
            or episode is not None and type(episode) is not EpisodeChoice):
        return _UNAVAILABLE
    try:
        request = _request(snapshot)
        result, index = selection.return_focus(rows)
        title = Title(*result.cards[index])
        description = _listing_description(result._items[index].info)
        view = None

        def project():
            nonlocal view
            if _request(snapshot) != request:
                return False
            view = rows._read(lambda source: progress_for(source, title, snapshot))
            return view.state != 'unavailable' and selection._retained(rows)

        label = ''
        actions = ('Choose episode',) if title.kind == 'show' else ()
        if episode is not None:
            # Recheck the retained series after the progress and profile probes.
            identity = episode.identity(rows, selection, final_check=project)
            if identity is None or request is not None and identity != request[0]:
                return _UNAVAILABLE
            label = f"S{identity['season']}E{identity['episode']}"
        elif not project():
            return _UNAVAILABLE
        if title.kind == 'movie' or episode is not None:
            actions += ('Choose personal source',)
        return SearchPanel(view.state, title.kind, title.id, title.title, label, view.label, actions, description,
                           episode._title_label() if episode is not None else '')
    except PlaylistError:
        return _UNAVAILABLE


def request_sources(source, selection, *, requested, local, supplied, cloud, picker, episode=None, scope=None):
    """A new request always rechecks the search result, episode and source grants."""
    if requested is not True:
        return 'ignored'
    if (type(source) is not SkinSource or type(selection) is not SearchDetails
            or episode is not None and type(episode) is not EpisodeChoice
            or selection._kind != ('movie' if episode is None else 'show')):
        return 'invalid'
    identity = episode if episode is not None else dict(kind='movie', trakt_id=selection._title_id)
    return source.discover(selection, identity, requested=requested, local=local, supplied=supplied,
                           cloud=cloud, picker=picker, scope=scope)
