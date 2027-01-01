"""Offline details panel. Build a new one on each focus or progress change."""
from dataclasses import dataclass

from tools.skin_details import CardDetails
from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, Title
from tools.skin_progress import _request, progress_for
from tools.skin_search_details import _listing_description


@dataclass(frozen=True, slots=True, repr=False)
class DetailsPanel:
    state: str
    title: str = ''
    progress: str = ''
    description: str = ''
    episode_title: str = ''


def details_panel(rows, selection, snapshot=None):
    """Discard all fields if access is lost during progress projection."""
    if type(rows) is not HomeRows or type(selection) is not CardDetails:
        return DetailsPanel('unavailable')
    try:
        request = _request(snapshot)
        (window, row, index), info = selection._resolve(rows, include_info=True, focused=True)
        if _request(snapshot) != request:
            return DetailsPanel('unavailable')
        title = Title(*window.rows[row].cards[index])
        description = _listing_description(info)
        catalogue = rows._snapshot()
        count = catalogue._remaining()
        view = rows._read(lambda current: progress_for(current, title, snapshot))
        # A second window render would pump more profile callbacks after
        # computing the label. Catalogue rows can only disappear. A layout
        # change or refresh also changes the selection revision.
        if (view.state == 'unavailable' or rows.revision is not selection._revision
                or not catalogue._retains(selection._row_id)
                or catalogue._remaining() != count and not all(catalogue._retains(key) for key in rows._pins)):
            return DetailsPanel('unavailable')
        return DetailsPanel(view.state, title.title, view.label, description)
    except PlaylistError:
        return DetailsPanel('unavailable')
