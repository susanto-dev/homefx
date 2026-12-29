"""Offline details panel. Build a new one on each focus or progress change."""
from dataclasses import dataclass

from tools.skin_details import CardDetails
from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, Title
from tools.skin_progress import progress_for


@dataclass(frozen=True, slots=True, repr=False)
class DetailsPanel:
    state: str
    title: str = ''
    progress: str = ''


def details_panel(rows, selection, snapshot=None):
    """Discard both fields if access is lost during progress projection."""
    if type(rows) is not HomeRows or type(selection) is not CardDetails:
        return DetailsPanel('unavailable')
    try:
        card = selection.card(rows)
        title = Title(*card)
        view = rows._read(lambda catalogue: progress_for(catalogue, title, snapshot))
        if view.state == 'unavailable' or selection.card(rows) != card:
            return DetailsPanel('unavailable')
        return DetailsPanel(view.state, title.title, view.label)
    except PlaylistError:
        return DetailsPanel('unavailable')
