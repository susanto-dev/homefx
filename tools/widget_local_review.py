"""Review a tagged Video completion, retire a pause and offer a verified successor."""
from weakref import WeakKeyDictionary, ref

from tools.completion_next import _review_and_offer
from tools.reporting_restart import ReportingRestart
from tools.source_handoff import _observe_grants
from tools.widget_next import WidgetNext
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
        self._binding = self._choosing = None
        # The native session alone owns the pending offer. Back or a new
        # discovery drops its associated proposal without retaining a reader.
        self._approved = WeakKeyDictionary()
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
        session = adapter.session
        if (self._widget._menu is not self._menu or self._widget._restart is not self._local
                or selection._identity != origin.identity or not adapter._same_profile(dispatch)
                or not self._journal.matches(dispatch.resume_account, selection._generation)
                or self._exclusive() is not True):
            return False
        if session._choosing:
            # During approval the recorder is reserved. During successor
            # setup it has already moved its callback slot to the new play.
            # Never test the predecessor as though it owned that new slot.
            expected = origin if self._choosing is None else None
            return (adapter._terminal is dispatch and session._origin is expected
                    and session._retained(selection))
        return (session._origin is origin and adapter._attached(dispatch)
                and selection._check_recording())

    def _granted(self):
        grants = self._menu._dispatch_guard.local_grants
        return grants is None or grants.current()

    def _current(self):
        if self._binding is None or not self._granted() or not self._retained():
            return False
        origin = self._binding[1]
        if self._choosing is None:
            return _current(origin, self._widget._owned) and self._retained()

        # A later view callback could restore a grant revoked by the
        # previous one. Latch the observation between every pair of probes.
        def owned():
            return self._granted() and self._widget._owned() and self._granted()

        def original():
            return self._granted() and _current(origin, owned) and self._granted()

        following, target = self._choosing
        return (target.valid(final_check=original) and self._granted()
                and self._retained() and following.retained())

    def report(self, *, origins=(), edition=None, at=None):
        """Return (review status, local retirement). Call after AV start and termination.

        Supply the verified edition and UTC activity time at termination.
        None means no retirement was attempted. False means it was unconfirmed.
        Neither permits another submission of this stop.
        """
        status, retired, _ = self.review_and_offer(None, None, origins=origins, edition=edition, at=at)
        return status, retired

    def review_and_offer(self, following, prompt, *, origins=(), edition=None, at=None):
        """Use instead of the terminal report to return (status, retired, approved).

        The proposal must belong to this exact saved episode. Approval alone
        never opens a source reader or submits another recording.
        """
        tagged = self._menu.local_adapter
        return tagged._run(('busy', None, False), ('stale', None, False), self._report,
                           origins, edition, at, following, prompt)

    def _report(self, origins, edition, at, following, prompt):
        dispatch = self._adapter._resolve(origins)
        session = self._adapter.session
        origin = session._origin
        if (dispatch is None or origin is None or not self._adapter._attached(dispatch)
                or dispatch.callbacks.terminal_captured and not dispatch.callbacks.terminal_accepted):
            return 'stale', None, False
        self._binding = dispatch, origin
        retired = None
        selection = dispatch.selection

        def retire():
            nonlocal retired
            self._widget._watched = ref(dispatch.callbacks)

            def confirmed(sample):
                # Called under the checkpoint lock. Only local, pure probes
                # follow the final saved-view check.
                return (self._retained() and self._review._unmodified(
                    dict(selection._identity), selection._generation, selection._attempt_id, sample) is True)

            retired = self._widget._save(self._adapter, edition, at, origins, watched_current=confirmed)

        def series(show):
            # The final read runs with the successor's grants live.
            grants = self._menu._dispatch_guard.local_grants

            def after_read():
                # WidgetNext checks this immediately after the reader,
                # before its own saved-view validation can restore a grant.
                return self._granted() and self._exclusive() is True

            return _observe_grants(grants, following._after_policy, show, after_read)

        def dispatch_exclusive():
            return (self._granted() and self._widget._owned() and self._retained()
                    and following.retained())

        def confirm(identity):
            return (following.retained() and prompt(identity) is True and self._exclusive() is True
                    and identity == following.successor and following.retained())

        try:
            valid = (type(following) is WidgetNext and following.origin is origin
                     and following.generation == selection._generation and callable(prompt))
            successor = following.successor if valid else None
            status, approved = _review_and_offer(self._review, selection, successor, series, confirm,
                                                 on_watched=retire, dispatch_exclusive=dispatch_exclusive)
            if approved:
                if following.retained() and self._adapter._attached(dispatch):
                    self._approved[session._pending] = following
                else:
                    with session._lock:
                        session._pending = None
                    approved = False
            return status, retired, approved
        finally:
            self._binding = None

    def choose_next(self, origin, *, requested, local, picker, origins=(), before_group=None, compact=False):
        """Spend a matching approval on one fresh local reader and picker(labels).

        Optional before_group('local') must return True to share the title.
        With compact=True, choose a range before picking from more than
        ten local files. Recheck the series before showing the file menu.
        """
        if requested is not True:
            return 'ignored'
        tagged = self._menu.local_adapter
        return tagged._run('busy', 'stale', self._choose_next, tagged, origins, origin, local, picker,
                           before_group, compact)

    def _choose_next(self, tagged, origins, origin, local, picker, before_group, compact):
        session = self._adapter.session
        offer = session._pending
        dispatch = self._adapter._resolve(origins)
        if (dispatch is None or not self._adapter._attached(dispatch) or offer is None
                or offer.previous is not dispatch.selection):
            return 'stale'
        following = self._approved.pop(offer, None)
        if following is None:
            return 'stale'
        self._binding = dispatch, following.origin
        try:
            if (not callable(local) or not callable(picker) or type(compact) is not bool
                    or before_group is not None and not callable(before_group) or not offer.permitted()
                    or not following.candidate(origin)):
                return 'stale'
            self._choosing = following, origin
            if not offer.permitted():
                return 'stale'
            if before_group is not None:
                if before_group('local') is not True:
                    return 'cancelled'
                if not offer.permitted():
                    return 'stale'
            rows = local(following.successor)
            if self._exclusive() is not True:
                return 'stale'

            def pick(labels):
                choice = picker(labels)
                return choice if self._granted() and self._exclusive() is True else -1

            return tagged._choose_next(dispatch.selection, following.successor, rows, pick,
                                       self._widget._owned, origin=origin, compact=compact)
        except Exception:
            return 'unavailable'
        finally:
            # Invalid views and reader failures must also spend the approval.
            with session._lock:
                if session._pending is offer:
                    session._pending = None
            self._binding = self._choosing = None
