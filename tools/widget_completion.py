"""Guard a synthetic completion review and optional Next dialog for Video."""
from tools.completion_next import review_and_offer
from tools.completion_review import CompletionReview
from tools.reporting_restart import ReportingRestart
from tools.widget_next import WidgetNext
from tools.widget_source import WidgetSource
from resources.lib.trakt_preferences import _account_key, PreferencesError


class WidgetCompletion:
    """One review per recorder. Call after delivery, before consuming return focus.

    The fixture binds a verified account, supplies independent played-time
    evidence and simulates the stop response. Exclusive and correction checks
    must be pure flag reads. No history write or successor dispatch occurs.
    """

    def __init__(self, source, *, exclusive, played_through, unmodified, outcome, restart=None):
        if (type(source) is not WidgetSource or type(source._account) is not str
                or not all(map(callable, (exclusive, played_through, unmodified, outcome)))
                or restart is not None and (type(restart) is not ReportingRestart
                    or restart.matches(source._account, source._generation) is not True)):
            raise ValueError('invalid_widget_review')
        try:
            _account_key(source._account)
        except PreferencesError:
            raise ValueError('invalid_widget_review') from None
        self._source = source
        self._account = source._account
        self._restart = restart
        self._exclusive = exclusive
        self._binding = None
        self._session = source._menu._local

        def submit(title, generation, attempt, sample):
            if self._current() and unmodified(title.copy(), generation, attempt, sample) is True:
                return outcome(title, generation, attempt, sample)
            return None

        self._review = CompletionReview(self._session, exclusive=self._current, played_through=played_through,
                                        unmodified=unmodified, outcome=submit, restart=restart)

    def __reduce__(self):
        raise TypeError('noncopyable_widget_review')

    def _current(self):
        source = self._source
        binding = self._binding
        if binding is None or source._return is not binding:
            return False
        callbacks, origin = binding
        # Check the pure owner flags after the local view guard, which can
        # process a profile switch or accept a delayed event.
        return (origin.valid() and source._owned() and source._return is binding
                and callbacks is source.local_callbacks
                and (not callbacks.terminal_captured or callbacks.terminal_accepted)
                and type(source._account) is str and source._account == self._account
                and self._exclusive() is True and (self._restart is None
                    or self._restart.matches(self._account, source._generation) is True))

    def report(self, callbacks, *, following=None, prompt=None):
        """Return (fixture status, approved). Approval never authorizes playback."""
        source = self._source
        if not source._lock.acquire(blocking=False):
            return 'busy', False
        try:
            binding = source._return
            if (callbacks is None or binding is None or binding[0] is not callbacks
                    or callbacks is not source.local_callbacks):
                return 'stale', False
            self._binding = binding
            selection = self._session.current
            if (type(following) is not WidgetNext or following.origin is not binding[1]
                    or following.generation != source._generation or not callable(prompt)):
                return self._review.report(selection), False

            def confirm(identity):
                # A view guard can replace series facts after the detached
                # projection. Check those facts without another callback.
                return following.retained() and prompt(identity) is True and following.retained()

            try:
                status, approved = review_and_offer(self._review, selection, following.successor,
                                                    following._after_policy, confirm)
                return status, approved and following.retained()
            finally:
                # review_and_offer normally leaves an approval for choose_next.
                # This adapter only rehearses the prompt. Discard its capability
                # before releasing the widget reservation or restoring focus.
                with self._session._lock:
                    self._session._pending = None
        finally:
            self._binding = None
            source._lock.release()
