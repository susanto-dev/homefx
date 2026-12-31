"""Manual list changes from synthetic saved Video widgets or directories."""
from hmac import compare_digest

from tools.list_recovery import ListRef, Membership
from tools.list_restart import RestartRecovery
from tools.native_origin import _reference
from tools.selection_lists import _SelectionLists
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget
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
    """Explicit readback from the destination folder even if the tile has gone.

    The fixture supplies a synthetic Video session and its preferences. Bind
    the recorder to that session's generation. Use uncached, pinned reads so
    a stale directory or a single browse page cannot establish absence.
    Watchlist and unselected destinations still require title-based recovery.
    """
    if type(source) is not WidgetSource or not _reference(ref):
        return 'invalid'
    if not source._lock.acquire(blocking=False):
        return 'busy'
    try:
        account, generation = source._account, source._generation
        revision = session.data_revision
        selection = None

        def current():
            if selection is not None and preferences.widget_snapshot(account) != selection:
                return None
            session.assert_current(generation)
            if (source._owned() and source._generation == generation
                    and session.data_revision == revision):
                return account, generation
            return None

        def read(operation, *args):
            if current() is None:
                raise ValueError('stale')
            return session.read_for_view(generation, revision, operation, *args)

        def membership(change):
            nonlocal selection
            if type(change.destination) is not ListRef:
                return None
            selection = preferences.widget_snapshot(account)
            _, keys, refs = selection
            key = change.destination.key
            if key not in keys or not compare_digest(refs[keys.index(key)], ref):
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
