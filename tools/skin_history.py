"""Explicit Home history corrections against synthetic account fixtures only."""
from tools.history_restart import HistoryRestart, HistoryView
from tools.skin_actions import CardTarget
from tools.skin_playlists import PlaylistError


class SkinHistory:
    """One selected movie or episode. Never infer an episode from its show.

    read(account, generation, kind, trakt_id) supplies a complete HistoryView.
    record(account, intent) is an offline recorder. The private checkpoint is
    shared with other history and reporting rehearsals in the same profile.
    """

    def __init__(self, profile, target, *, sole_reporter, read, record):
        if (type(target) is not CardTarget or target.kind not in ('movie', 'episode')
                or not all(map(callable, (sole_reporter, read, record)))):
            raise PlaylistError('invalid_history_target')
        scope = target.current()
        if scope is None:
            raise PlaylistError('stale_history_target')
        account, generation = scope
        self._key = generation, target.kind, target.trakt_id
        self._target = target
        self._sole = target.guard(sole_reporter)
        self._lock = target.dialog_lock

        def scoped_read(version, kind, title):
            # A pending checkpoint may belong to a different card. Never
            # read that history or expose its result from this selection.
            if (version, kind, title) != self._key:
                return None
            return read(account, version, kind, title)

        self._read = target.guard(scoped_read)
        self._history = HistoryRestart(profile, target.current, self._sole, self._read,
                                       target.guard(lambda intent: record(account, intent)))

    def prompt(self, pick, confirm, *, watched_at):
        """Take an account-bound baseline. The checkpoint rechecks it before each prompt."""
        if not callable(pick) or not callable(confirm):
            return 'invalid'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if self._sole() is not True:
                return 'blocked'
            view = self._read(*self._key)
            if (type(view) is not HistoryView or view.index() is None
                    or (view.generation, view.kind, view.trakt_id) != self._key):
                return 'unavailable'
            return self._history.prompt(view, self._target.guard(pick), self._target.guard(confirm),
                                        watched_at=watched_at)
        except Exception:
            return 'unavailable'
        finally:
            self._lock.release()

    def check(self):
        """Check an uncertain outcome on this card only. Never request a retry."""
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            return self._history.check()
        finally:
            self._lock.release()
