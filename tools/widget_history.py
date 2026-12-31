"""Rehearse viewing corrections and explicit readback in synthetic Video."""
from tools.history_restart import HistoryRestart
from tools.selection_history import _SelectionHistory
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget
from resources.lib.trakt_preferences import account_uuid


class WidgetHistory(_SelectionHistory):
    """Bind one guarded movie or episode. Never use a show ID for a viewing."""

    _target_type = WidgetTarget
    _error = ValueError


def check_pending_history(profile, source, *, session, sole_reporter, read):
    """Check a lost reply after the original movie or episode leaves the view.

    Only the private journal selects the title. As in WidgetHistory, a trusted
    fixture supplies a complete HistoryView for (account, generation, kind, ID).
    No picker, retry or recording sink is available on this path.
    The sole_reporter probe must be a pure synchronous flag read.
    """
    if type(source) is not WidgetSource or not callable(sole_reporter) or not callable(read):
        return 'invalid'
    if not source._lock.acquire(blocking=False):
        return 'busy'
    try:
        account, generation = source._account, source._generation
        revision = session.data_revision

        def current():
            session.assert_current(generation)
            if (source._owned() and (source._account, source._generation) == (account, generation)
                    and session.data_revision == revision):
                return account, generation
            return None

        def verified_read(version, kind, title):
            # HistoryRestart checks the journal and reporter before this read.
            # The settings lookup itself can withdraw ownership or change users.
            settings = session.read_for_view(version, revision, 'settings')
            if (account_uuid(settings) != account or sole_reporter() is not True
                    or current() is None or sole_reporter() is not True):
                return None
            return read(account, version, kind, title)

        return HistoryRestart(profile, current, sole_reporter, verified_read, None).check()
    finally:
        source._lock.release()
