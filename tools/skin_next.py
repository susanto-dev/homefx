"""Confirm the current synthetic Home or Search Next panel before choosing any source."""
from dataclasses import replace

from tools.skin_details import CardDetails, _poll_card, _standalone_local
from tools.skin_episodes import _EpisodeRevision, _bind_episode, _option
from tools.skin_home import HomeRows
from tools.skin_panel import details_panel
from tools.skin_playlists import Title, _name
from tools.skin_progress import _project, _request
from tools.skin_saved_next import _SavedNext
from tools.skin_search_details import search_panel
from tools.skin_source import _retained
from tools.skin_unified_search import SearchDetails
from tools.skin_view import _plain


def _pair(snapshot, show_titles):
    """Detach the reconciled pair and, if shown, the exact raw successor name."""
    if type(snapshot.series) is _EpisodeRevision:
        pair = snapshot.series.next_pair(snapshot)
        if pair is None:
            return None
        name = snapshot.series.titles.get(pair[1][2]) if show_titles else None
        return pair[0], pair[1], name

    # Reconciliation already proved the pair watched and unwatched,
    # respectively. Locate both in one pass, in either publication order.
    season, number = snapshot.identity['season'], snapshot.identity['episode']
    next_season, next_number = snapshot.successor['season'], snapshot.successor['episode']
    completed = successor = None
    for row in snapshot.series:
        if row['watched']:
            if row['season'] != season or row['episode'] != number:
                continue
            completed = row
        else:
            if row['season'] != next_season or row['episode'] != next_number:
                continue
            successor = row
        if completed is not None and successor is not None:
            break
    else:
        return None
    name = None
    if show_titles and successor.get('title_unknown', False) is False and _name(successor.get('title')):
        name = successor['title']
    return _option(completed), _option(successor), name


def _offer(rows, details, read, *, show_titles, confirmed=None):
    # Check access before reading private progress and again inside the panel.
    if confirmed is None:
        card = details.card(rows)
        if (_standalone_local(details)
                and (type(details._remaining) is not int or not details._retained(rows))):
            return None
    else:
        # The offer already resolved this exact card. Poll access on both
        # sides of each private read without rebuilding a hidden local page.
        card = _poll_card(rows, details)
    title = Title(*card)
    if title.kind != 'show':
        return None
    snapshot = read()
    if confirmed is not None:
        # No panel is displayed during source and recorder checks. Recheck
        # the card and account around the private read, then reconcile the
        # series. Saved Next also needs a second check after its recorder probe.
        request = _request(snapshot)
        if request is None or Title(*_poll_card(rows, details)) != title or _request(snapshot) != request:
            return None

        def same_account(source):
            return (source.belongs_to(snapshot.account, snapshot.generation)
                    and _request(snapshot) == request and source.current())

        if not rows._read(same_account) or _request(snapshot) != request or not _retained(rows, details):
            return None
        # A late callback could restore a previously invalid series.
        # Validate all rows before it can run, including earlier gaps.
        if _project(title, snapshot).state != 'next' or not _retained(rows, details):
            return None
        # Keep the Home panel's full-layout veto when a profile check
        # withdraws a different pin after resolving the focused card.
        if type(details) is CardDetails and not rows._snapshot()._retains_all(rows._pins):
            return None
        pair = _pair(snapshot, show_titles)
        if type(read) is _SavedNext:
            if pair != confirmed or not read.current(details, confirmed[0]):
                return None
            if (not _retained(rows, details) or _request(snapshot) != request
                    or _project(title, snapshot).state != 'next'):
                return None
            pair = _pair(snapshot, show_titles)
        return title, snapshot, None, pair

    render = search_panel if type(details) is SearchDetails else details_panel
    panel = render(rows, details, snapshot)
    if panel.state != 'next':
        return None
    pair = _pair(snapshot, show_titles)
    if pair is None:
        return None
    if type(read) is _SavedNext:
        if (not read.current(details, pair[0]) or _project(title, snapshot).state != 'next'
                or _pair(snapshot, show_titles) != pair):
            return None
    return title, snapshot, panel, pair


def choose_next(rows, details, read, confirm, *, show_titles=False):
    """Offer only a verified successor. True selects the episode, never a source.

    Read a complete ProgressSnapshot on each check. Replacing either episode
    under the same displayed number requires a new confirmation. With
    show_titles, bind the displayed name as well, never a substitute.
    """
    if (type(show_titles) is not bool or type(rows) is not HomeRows or type(details) not in (CardDetails, SearchDetails)
            or not callable(read) or not callable(confirm) or not rows._dialog_lock.acquire(blocking=False)):
        return None
    try:
        offer = _offer(rows, details, read, show_titles=show_titles)
        if offer is None:
            return None
        _, snapshot, panel, (completed, successor, name) = offer
        if name is not None:
            panel = replace(panel, episode_title=_plain(name))
        as_of = snapshot.as_of
        if confirm(panel) is not True:
            return None

        def still_next(rows, details, read, episode):
            nonlocal as_of
            confirmed = completed, episode, name
            fresh = _offer(rows, details, read, show_titles=name is not None, confirmed=confirmed)
            if fresh is None:
                return None
            title, view, _, pair = fresh
            if view.as_of < as_of or pair != confirmed:
                return None
            as_of = view.as_of

            def retained(revision=None):
                # The last shutdown or card probe may correct the retained series.
                # Finish with a local projection after any pure saved probes.
                return ((type(read) is not _SavedNext or read.retained(revision))
                        and _project(title, view).state == 'next'
                        and _pair(view, name is not None) == confirmed)

            return retained

        return _bind_episode(rows, details, read, successor, still_next, menu_title=name)
    except Exception:
        return None
    finally:
        rows._dialog_lock.release()
