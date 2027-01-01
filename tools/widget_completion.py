"""Guard a synthetic completion review and optional Next dialog for Video."""
from tools.completion_next import _review_and_offer
from tools.completion_review import CompletionReview
from tools.personal_sources import _group
from tools.reporting_restart import ReportingRestart
from tools.widget_next import WidgetNext
from tools.widget_source import WidgetSource
from resources.lib.trakt_preferences import _account_key, PreferencesError


class WidgetCompletion:
    """One review per recorder. Call after delivery, before consuming return focus.

    The fixture binds a verified account, supplies independent played-time
    evidence and simulates the stop response. Exclusive and correction checks
    must be pure flag reads. Reporting never starts another recording.
    Only choose_next can spend approval on a new explicit local picker.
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
        self.local_retired = None
        self._binding = self._attached = None
        self._approved = None
        self._menu = source._menu
        self._session = self._menu._local

        def before_submit(title, generation, attempt, sample):
            return self._current() and unmodified(title, generation, attempt, sample) is True and self._attached()

        self._review = CompletionReview(self._session, exclusive=self._current, played_through=played_through,
                                        unmodified=unmodified, outcome=outcome, restart=restart,
                                        before_submit=before_submit)

    def __reduce__(self):
        raise TypeError('noncopyable_widget_review')

    def _current(self):
        source = self._source
        binding = self._binding
        # Check the local flag before a saved-view poll can restore it and
        # conceal a competing reporter during the stop response.
        if binding is None or source._return is not binding or self._exclusive() is not True:
            return False
        callbacks, origin = binding
        # The view guard can switch profiles and the generation probe can
        # withdraw the saved row. Recheck the row before the pure flags.
        return (origin.valid() and source._owned()
                and source._view_current(origin, self._menu)
                and not source._stopped()
                and source._same_account()
                and source._return is binding and callbacks is source.local_callbacks
                and (not callbacks.terminal_captured or callbacks.terminal_accepted)
                and type(source._account) is str and source._account == self._account
                and self._exclusive() is True and (self._restart is None
                    or self._restart.matches(self._account, source._generation) is True)
                and self._attached())

    def report(self, callbacks, *, following=None, prompt=None, local_stop=None, edition=None, at=None):
        """Return (fixture status, approved). Approval never authorizes playback.

        Supply the private checkpoint and trusted edition and UTC observation
        time on the terminal report only. local_retired is separate evidence.
        A failed local write must never replay a confirmed service outcome.
        """
        source = self._source
        if not source._lock.acquire(blocking=False):
            return 'busy', False
        try:
            self._approved = None
            self.local_retired = None
            binding = source._return
            if (callbacks is None or binding is None or binding[0] is not callbacks
                    or callbacks is not source.local_callbacks):
                return 'stale', False
            self._binding = binding
            selection = self._session.current
            self._attached = source._recording_guard(source._menu, callbacks, selection, source._local)
            if not self._attached():
                return 'stale', False

            def retire():
                if local_stop is None:
                    return
                from tools.local_restart import LocalRestart
                self.local_retired = False
                if type(local_stop) is not LocalRestart:
                    return
                try:
                    sample = selection.snapshot()

                    def current():
                        return (self._session.current is selection and self._exclusive() is True
                                and type(source._account) is str and self._account == source._account
                                and self._binding is source._return
                                and (self._restart is None or self._restart.owns(selection._generation))
                                and self._review._unmodified(dict(selection._identity), selection._generation,
                                                            selection._attempt_id, sample) is True)

                    self.local_retired = local_stop._retire(source, callbacks, edition=edition, at=at,
                                                            current=current)
                except Exception:
                    self.local_retired = False

            if (type(following) is not WidgetNext or following.origin is not binding[1]
                    or following.generation != source._generation or not callable(prompt)):
                return _review_and_offer(self._review, selection, None, None, None, on_watched=retire)

            def series(show):
                return following._after_policy(show, self._exclusive)

            def confirm(identity):
                # A view guard can replace series facts after the detached
                # projection. Check those facts without another callback.
                return (following.retained() and prompt(identity) is True
                        and self._exclusive() is True and identity == following.successor and following.retained())

            try:
                status, approved = _review_and_offer(self._review, selection, following.successor,
                                                    series, confirm, on_watched=retire)
                if approved and following.retained() and self._attached():
                    self._approved = binding, selection, following
                    return status, True
                return status, False
            finally:
                # Only the widget may consume this decision. Do not leave a
                # second capability on the underlying recording session.
                with self._session._lock:
                    self._session._pending = None
        finally:
            self._binding = self._attached = None
            source._lock.release()

    def choose_next(self, callbacks, origin, *, requested, local, picker, compact=False, before_group=None):
        """Spend one approval on the exact successor, even on Back or an error.

        With compact=True use the same numbered local menus as discover.
        Changing range stays within this approval and never opens discovery again.
        Optional before_group('local') must return True to share the title.
        """
        if requested is not True:
            return 'ignored'
        source = self._source
        if not source._lock.acquire(blocking=False):
            return 'busy'
        try:
            approved, self._approved = self._approved, None
            if approved is None:
                return 'unavailable'
            binding, previous, following = approved
            if (source._return is not binding or callbacks is not binding[0]
                    or callbacks is not source.local_callbacks or previous is not self._session.current
                    or not callable(local) or not callable(picker) or type(compact) is not bool
                    or before_group is not None and not callable(before_group)):
                return 'stale'
            if not source._recording_guard(source._menu, callbacks, previous, source._local)():
                return 'stale'
            _, recorder, reader, owner = callbacks._timer_binding
            sample = previous.snapshot()
            generation = previous._generation

            def policy():
                # Discovery retires the old focus and publishes new callbacks
                # before the recorder runs. Check the original ended attempt.
                return (source._menu._local is self._session and source._generation == generation
                        and previous._eligible('ended') and type(source._account) is str
                        and source._account == self._account and self._exclusive() is True
                        and self._review._unmodified(dict(previous._identity), generation,
                                                     previous._attempt_id, sample) is True
                        and (self._restart is None or self._restart.matches(self._account, generation)
                             and self._restart.recovery() == 'idle')
                        and previous._session is owner and owner() is self._session
                        and source._local is recorder is previous._player is self._session._player
                        and previous._playing_file is reader is self._session._playing_file
                        and self._session._retained(previous))

            if not policy() or not following.candidate(origin) or not policy():
                return 'stale'

            def current():
                return binding[1].valid() and policy() and following.retained()

            def progress(group):
                # Check before an interactive saved-view probe can restore
                # an ownership flag lost in the progress dialog.
                return before_group(group) is True and self._exclusive() is True

            def read(title):
                # As in RecordingSession.choose_next, reject the entire batch
                # if any candidate could replay the completed episode.
                if self._exclusive() is not True:
                    return None
                rows = local(title)
                if self._exclusive() is not True:
                    return None
                choices = _group('local', rows, following.successor, generation)
                if not set(previous._files).isdisjoint(path for _, _, path in choices):
                    return None
                return rows

            def pick(labels, unknown, can_search):
                if not labels or unknown or can_search or self._exclusive() is not True:
                    return -1
                answer = picker(labels, unknown, can_search)
                return answer if self._exclusive() is True else -1

            def compact_pick(menu):
                grants = source._grants

                def permitted():
                    # Observe both before a saved-folder probe can restore
                    # lost ownership. The reporter may itself revoke a file.
                    return (source._grants is grants and grants.current() and self._exclusive() is True
                            and source._grants is grants and grants.current())

                if not menu.choices or menu.unknown or not permitted():
                    return -1
                answer = picker(menu)
                return answer if permitted() else -1

            def finish():
                return following.matches(origin, policy=policy, exclusive=self._exclusive)

            return source._discover(origin, requested=True, local=read, supplied=None, cloud=None,
                                    picker=compact_pick if compact else pick, scope='local',
                                    next_guard=current, next_finish=finish, compact=compact,
                                    before_group=progress if before_group is not None else None)
        except Exception:
            return 'unavailable'
        finally:
            source._lock.release()
