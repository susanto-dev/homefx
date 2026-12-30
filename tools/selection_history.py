"""Shared history rehearsal for an explicit, guarded title selection."""
from tools.history_restart import HistoryRestart, HistoryView


class _SelectionHistory:
    """One selected movie or episode. Never infer an episode from its show.

    read(account, generation, kind, trakt_id) supplies a complete HistoryView.
    record(account, intent) is an offline recorder. The private checkpoint is
    shared with other history and reporting rehearsals in the same profile.
    sole_reporter must be a pure, synchronous flag read. No callbacks or I/O.
    """

    def __init__(self, profile, target, *, sole_reporter, read, record):
        if (type(target) is not self._target_type or target.kind not in ('movie', 'episode')
                or not all(map(callable, (sole_reporter, read, record)))):
            raise self._error('invalid_history_target')
        scope = target.current()
        if scope is None:
            raise self._error('stale_history_target')
        account, generation = scope
        self._key = generation, target.kind, target.trakt_id

        def current():
            # Profile and series reads can withdraw reporter ownership.
            # Sample the flag last, including when accepting a receipt.
            identity = target.current()
            return identity if identity == scope and sole_reporter() is True else None

        self._sole = lambda: current() is not None
        self._lock = target.dialog_lock

        def guarded(callback):
            # A view check may itself revoke exclusivity. Check it after
            # the target probe, just before disclosing history or recording.
            def owned(*args, **kwargs):
                if sole_reporter() is not True:
                    raise ValueError('reporter_changed')
                answer = callback(*args, **kwargs)
                # The next profile probe may restore ownership. Reject a
                # decision or receipt made under a competing reporter first.
                if sole_reporter() is not True:
                    raise ValueError('reporter_changed')
                return answer
            return target.guard(owned)

        def scoped_read(version, kind, title):
            # A pending checkpoint may belong to a different title. Never
            # read that history or expose its result from this selection.
            if (version, kind, title) != self._key:
                return None
            return read(account, version, kind, title)

        self._guard = guarded
        self._read = guarded(scoped_read)
        self._history = HistoryRestart(profile, current, sole_reporter, self._read,
                                       guarded(lambda intent: record(account, intent)))

    def prompt(self, pick, confirm, *, watched_at):
        """Take an account-bound baseline. The checkpoint rechecks it before each prompt."""
        if not callable(pick) or not callable(confirm):
            return 'invalid'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if self._sole() is not True:
                return 'blocked'
            return self._history.prompt_from_reader(
                self._baseline, self._guard(pick), self._guard(confirm), watched_at=watched_at)
        except Exception:
            return 'unavailable'
        finally:
            self._lock.release()

    def _baseline(self):
        view = self._read(*self._key)
        if (type(view) is not HistoryView or view.index() is None
                or (view.generation, view.kind, view.trakt_id) != self._key):
            raise ValueError('invalid_history_view')
        return view

    def check(self):
        """Check an uncertain outcome for this title only. Never request a retry."""
        return self._recover(None)

    def retry(self, confirm):
        """Seek new consent only for an unchanged, uncertain removal of this title."""
        if not callable(confirm):
            return 'invalid'
        return self._recover(self._guard(confirm))

    def _recover(self, confirm):
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if confirm is None:
                return self._history.check()
            return self._history.prompt_retry(confirm)
        finally:
            self._lock.release()
