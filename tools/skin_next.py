"""Confirm the current synthetic Home or Search Next panel before choosing any source."""
from tools.skin_details import CardDetails
from tools.skin_episodes import _bind_episode, _option
from tools.skin_home import HomeRows
from tools.skin_panel import details_panel
from tools.skin_playlists import Title
from tools.skin_progress import _project
from tools.skin_search_details import search_panel
from tools.skin_unified_search import SearchDetails


def _pair(snapshot):
    """Detach both rows after Next reconciliation has established uniqueness."""
    def option(identity):
        return next(_option(row) for row in snapshot.series
                    if row['season'] == identity['season'] and row['episode'] == identity['episode'])

    return option(snapshot.identity), option(snapshot.successor)


def _offer(rows, details, read):
    # Check access before reading private progress and again inside the panel.
    title = Title(*details.card(rows))
    if title.kind != 'show':
        return None
    snapshot = read()
    render = search_panel if type(details) is SearchDetails else details_panel
    panel = render(rows, details, snapshot)
    if panel.state == 'next':
        return title, snapshot, panel
    return None


def choose_next(rows, details, read, confirm):
    """Offer only a verified successor. True selects the episode, never a source.

    Read a complete ProgressSnapshot on each check. Replacing either episode
    under the same displayed number requires a new confirmation.
    """
    if (type(rows) is not HomeRows or type(details) not in (CardDetails, SearchDetails)
            or not callable(read) or not callable(confirm) or not rows._dialog_lock.acquire(blocking=False)):
        return None
    try:
        offer = _offer(rows, details, read)
        if offer is None:
            return None
        _, snapshot, panel = offer
        completed, successor = _pair(snapshot)
        as_of = snapshot.as_of
        if confirm(panel) is not True:
            return None

        def still_next(rows, details, read, episode, final_check):
            nonlocal as_of
            fresh = _offer(rows, details, read)
            if fresh is None:
                return False
            title, view, _ = fresh
            if view.as_of < as_of or _pair(view) != (completed, episode):
                return False
            as_of = view.as_of
            # The last shutdown or card probe may correct the retained series.
            # Reconcile locally, with no reader or account callback after it.
            return (final_check is None or final_check() is True
                    and _project(title, view).state == 'next' and _pair(view) == (completed, episode))

        return _bind_episode(rows, details, read, successor, still_next)
    except Exception:
        return None
    finally:
        rows._dialog_lock.release()
