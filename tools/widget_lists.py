"""Manual list changes from synthetic saved Video widgets or directories."""
from hmac import compare_digest

from tools.list_recovery import ListRef, Membership, WATCHLIST
from tools.list_restart import RestartRecovery
from tools.native_origin import _reference
from tools.selection_lists import _SelectionLists
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget, _readback_scope
from resources.lib.trakt_actions import _ident
from resources.lib.trakt_preferences import account_uuid
from resources.lib.trakt_views import list_members


class WidgetLists(_SelectionLists):
    """Use independent owned-list reads and a recording sink for a movie or whole show.

    An episode never substitutes for its whole show. The saved list supplies
    the selection only and cannot grant edit access to any destination.
    """

    _target_type = WidgetTarget
    _kinds = ('movie', 'show')


def check_saved_list(profile, source, ref, *, session, preferences):
    """Read back from a saved folder while its widget reference remains selected."""
    if not _reference(ref):
        return 'invalid'
    return _check_list(profile, source, session, ref=ref, preferences=preferences)


def check_owned_list(profile, source, list_id, *, session):
    """Check a destination chosen independently of saved widgets or title tiles.

    Pass the ID from the chosen list. It must match the pending destination.
    Recheck ownership without pinning the list.
    """
    if not _ident(list_id):
        return 'invalid'
    return _check_list(profile, source, session, list_id=list_id)


def check_watchlist(profile, source, *, session, read_membership):
    """Explicitly check Watchlist after the original selection disappears.

    The fixture client has no Watchlist operation. As in WidgetLists, a trusted
    synthetic reader takes (account, change) and supplies fresh Membership.
    Only the journal identifies the pending movie or whole show.
    """
    if not callable(read_membership):
        return 'invalid'
    return _check_list(profile, source, session, watchlist_reader=read_membership)


def _check_list(profile, source, session, *, list_id=None, ref=None, preferences=None,
                watchlist_reader=None):
    """Explicit readback from the destination folder even if the tile has gone.

    Bind the recorder to the synthetic Video session's generation. Use
    uncached reads at one revision so a stale directory or a single browse
    page cannot establish absence.
    """
    if type(source) is not WidgetSource:
        return 'invalid'
    if not source._lock.acquire(blocking=False):
        return 'busy'
    try:
        account, generation = source._account, source._generation
        revision = session.data_revision
        selection = None

        def selected():
            return selection is None or preferences.widget_snapshot(account) == selection

        def current():
            # Polling can unpin the folder or restore an already withdrawn
            # selection. Check both sides, including after the last page.
            if not selected():
                return None
            scope = _readback_scope(source, session, account, generation, revision)
            return scope if scope is not None and selected() else None

        def read(operation, *args):
            if current() is None:
                raise ValueError('stale')
            return session.read_for_view(generation, revision, operation, *args)

        def membership(change):
            nonlocal selection
            if watchlist_reader is not None:
                if change.destination != WATCHLIST:
                    return None
                if account_uuid(read('settings')) != account or current() is None:
                    return None
                return watchlist_reader(account, change)
            if type(change.destination) is not ListRef:
                return None
            key = change.destination.key
            if list_id is None:
                selection = preferences.widget_snapshot(account)
                _, keys, refs = selection
                if key not in keys or not compare_digest(refs[keys.index(key)], ref):
                    return None
            elif change.destination.trakt_id != list_id:
                return None
            if account_uuid(read('settings')) != account:
                return None
            owned = next((entry for entry in read('lists') if entry.key == key), None)
            if owned is None or owned.owner != 'me' or owned.writable is not True:
                return None
            # Exhaust and validate every page, including entries after a match.
            entries = list_members(read('list_items', owned.owner, owned.trakt_id))
            kind = change.kind
            present = any(row['type'] == kind and row[kind]['ids']['trakt'] == change.trakt_id
                          for row in entries)
            return Membership(generation, owned, change.trakt_id, present, True, kind)

        return RestartRecovery(profile, current, None, membership).check()
    finally:
        source._lock.release()
