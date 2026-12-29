"""One synthetic list-action journal per profile, independent of the UI."""
from tools.list_restart import RestartRecovery


def _plain(label):
    # The destination name may contain Kodi markup or an info-label expression.
    return label.translate(str.maketrans({'[': '(', ']': ')', '$': '＄'}))


class _SelectionLists:
    """Only the independent destination and membership readers authorize an edit."""

    _target_type = None
    _kinds = ()
    _error = ValueError

    def __init__(self, profile, target, *, read_lists, read_membership, record):
        if (type(target) is not self._target_type or target.kind not in self._kinds
                or not all(callable(fn) for fn in (read_lists, read_membership, record))):
            raise self._error('invalid_list_target')
        scope = target.current()
        if scope is None:
            raise self._error('stale')
        account, generation = scope
        self._target = target
        self._key = generation, target.kind, target.trakt_id
        self._busy = target.dialog_lock
        self._lists = target.guard(lambda version: read_lists(account, version))

        def bound(fn):
            def apply(change):
                # A journal may belong to another title on this same account.
                # Do not read, display or act on that title's pending change.
                if (change.generation, change.kind, change.trakt_id) != self._key:
                    raise self._error('different_title')
                return fn(account, change)

            return target.guard(apply)

        self._session = RestartRecovery(profile, target.current, bound(record), bound(read_membership))

    def _run(self, action, *args, **kwargs):
        if not self._busy.acquire(blocking=False):
            return 'busy'
        try:
            if self._target.current() is None:
                return 'stale'
            return action(*args, **kwargs)
        finally:
            self._busy.release()

    def _confirm(self, confirm):
        return self._target.guard(lambda question: confirm(_plain(question)))

    def prompt(self, operation, *, pick, confirm):
        """Choose Watchlist or an independently verified owned list, then confirm."""
        if not callable(pick) or not callable(confirm):
            return 'invalid'

        def choose(action, labels):
            return pick(action, tuple(_plain(label) for label in labels))

        return self._run(self._session.prompt, *self._key, operation, read_lists=self._lists,
                         pick=self._target.guard(choose), confirm=self._confirm(confirm))

    def check(self):
        """Reconcile only by readback. No retry or recorder call."""
        return self._run(self._session.check)

    def retry(self, confirm):
        """Require fresh membership and separate consent for an explicit retry."""
        if not callable(confirm):
            return 'invalid'
        return self._run(self._session.prompt_retry, self._confirm(confirm))
