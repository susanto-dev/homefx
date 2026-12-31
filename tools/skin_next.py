"""Confirm the current synthetic Home or Search Next panel before choosing any source."""
from tools.skin_details import CardDetails
from tools.skin_episodes import _EpisodeRevision, _bind_episode, _option
from tools.skin_home import HomeRows
from tools.skin_panel import details_panel
from tools.skin_playlists import Title
from tools.skin_progress import _project, _request
from tools.skin_saved_next import _SavedNext
from tools.skin_search_details import search_panel
from tools.skin_source import _retained
from tools.skin_unified_search import SearchDetails


def _pair(snapshot):
    """Detach both rows. Only full Next reconciliation can establish uniqueness."""
    if type(snapshot.series) is _EpisodeRevision:
        return snapshot.series.next_pair(snapshot)

    def option(identity):
        return next(_option(row) for row in snapshot.series
                    if type(row) is dict and row['season'] == identity['season'] and row['episode'] == identity['episode'])

    return option(snapshot.identity), option(snapshot.successor)


def _offer(rows, details, read, *, confirmed=None):
    # Check access before reading private progress and again inside the panel.
    title = Title(*details.card(rows))
    if title.kind != 'show':
        return None
    snapshot = read()
    if confirmed is not None and type(read) is _SavedNext:
        # No panel is displayed during source and recorder checks. Recheck
        # the card and account around the private read, then reconcile the
        # complete series once, after the final interactive recorder probe.
        request = _request(snapshot)
        if request is None or Title(*details.card(rows)) != title or _request(snapshot) != request:
            return None

        def same_account(source):
            return (source.belongs_to(snapshot.account, snapshot.generation)
                    and _request(snapshot) == request and source.current())

        if not rows._read(same_account) or _request(snapshot) != request or not _retained(rows, details):
            return None
        # A replacement followed by a restoration during the shutdown
        # probe must not borrow the approval. This early pair can only veto.
        if type(snapshot.series) is not _EpisodeRevision and (type(snapshot.series) is not list
                                                               or len(snapshot.series) > 5000):
            return None
        if _pair(snapshot) != confirmed or not read.current(details, confirmed[0]):
            return None
        if (not _retained(rows, details) or _request(snapshot) != request
                or _project(title, snapshot).state != 'next'):
            return None
        return title, snapshot, None, _pair(snapshot)

    render = search_panel if type(details) is SearchDetails else details_panel
    panel = render(rows, details, snapshot)
    if panel.state != 'next':
        return None
    pair = _pair(snapshot)
    if pair is None:
        return None
    if type(read) is _SavedNext:
        if (not read.current(details, pair[0]) or _project(title, snapshot).state != 'next'
                or _pair(snapshot) != pair):
            return None
    return title, snapshot, panel, pair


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
        _, snapshot, panel, (completed, successor) = offer
        as_of = snapshot.as_of
        if confirm(panel) is not True:
            return None

        def still_next(rows, details, read, episode):
            nonlocal as_of
            fresh = _offer(rows, details, read, confirmed=(completed, episode))
            if fresh is None:
                return None
            title, view, _, pair = fresh
            if view.as_of < as_of or pair != (completed, episode):
                return None
            as_of = view.as_of

            def retained(revision=None):
                # The last shutdown or card probe may correct the retained series.
                # Finish with a local projection after any pure saved probes.
                return ((type(read) is not _SavedNext or read.retained(revision))
                        and _project(title, view).state == 'next' and _pair(view) == (completed, episode))

            return retained

        return _bind_episode(rows, details, read, successor, still_next)
    except Exception:
        return None
    finally:
        rows._dialog_lock.release()
