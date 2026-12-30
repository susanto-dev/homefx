"""Retire a saved local pause only after this tagged Video recorder verifies completion."""
from weakref import ref

from tools.reporting_restart import ReportingRestart
from tools.widget_local import WidgetLocal, _current


class WidgetLocalReview:
    """Bind before discovery. No live writes, history changes or inferred cutoffs.

    The fixture supplies pure exclusivity and correction flags plus a synthetic
    stop response. Only the adapter's own timer evidence can attest coverage.
    Share the local pause's profile for recovery, including after a restart.
    """

    def __init__(self, widget, *, exclusive, unmodified, outcome):
        if (type(widget) is not WidgetLocal or widget._restart is None
                or not all(map(callable, (exclusive, unmodified, outcome)))):
            raise ValueError('invalid_widget_review')
        self._widget = widget
        self._menu = widget._menu
        self._local = widget._restart
        self._journal = ReportingRestart(self._local._path.parent, self._local._current)
        self._exclusive = exclusive
        self._binding = None
        tagged = self._menu.local_adapter
        self._adapter = tagged._adapter
        if not tagged._reservation.acquire(blocking=False):
            raise ValueError('busy')
        try:
            if (self._adapter.session._last_id or not widget._owned()
                    or not self._journal.matches(self._menu._resume_account, self._menu._generation)):
                raise ValueError('invalid_widget_review')
            tagged.bind_review(exclusive=self._current, unmodified=unmodified,
                               outcome=outcome, restart=self._journal)
            self._review = tagged._review
        finally:
            tagged._reservation.release()

    def __reduce__(self):
        raise TypeError('noncopyable_widget_review')

    def _retained(self):
        dispatch, origin = self._binding
        adapter = self._adapter
        selection = dispatch.selection
        return (self._widget._menu is self._menu and self._widget._restart is self._local
                and adapter.session._origin is origin and selection._identity == origin.identity
                and self._journal.matches(dispatch.resume_account, selection._generation)
                and adapter._same_profile(dispatch) and adapter._attached(dispatch)
                and selection._check_recording() and self._exclusive() is True)

    def _current(self):
        # A saved view can change accounts or activate another reporter.
        return (self._binding is not None and self._retained()
                and _current(self._binding[1], self._widget._owned) and self._retained())

    def report(self, *, origins=(), edition=None, at=None):
        """Return (review status, local retirement). Call after AV start and termination.

        Supply the verified edition and UTC activity time at termination.
        None means no retirement was attempted. False means it was unconfirmed.
        Neither permits another submission of this stop.
        """
        tagged = self._menu.local_adapter
        return tagged._run(('busy', None), ('stale', None), self._report, origins, edition, at)

    def _report(self, origins, edition, at):
        dispatch = self._adapter._resolve(origins)
        origin = self._adapter.session._origin
        if (dispatch is None or origin is None or not self._adapter._attached(dispatch)
                or dispatch.callbacks.terminal_captured and not dispatch.callbacks.terminal_accepted):
            return 'stale', None
        self._binding = dispatch, origin
        try:
            # Hold the menu reservation from review through local commit.
            # A lost acknowledgement keeps the reporting journal pending.
            selection = dispatch.selection
            status = self._review.report(selection)
            if status != 'watched':
                return status, None
            self._widget._watched = ref(dispatch.callbacks)

            def confirmed(sample):
                # Called under the checkpoint lock. Only local, pure probes
                # follow the final saved-view check.
                return (self._retained() and self._review._unmodified(
                    dict(selection._identity), selection._generation, selection._attempt_id, sample) is True)

            return status, self._widget._save(self._adapter, edition, at, origins, watched_current=confirmed)
        finally:
            self._binding = None
