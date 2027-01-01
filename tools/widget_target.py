"""Bind one synthetic Video selection to private list and history rehearsals."""
from threading import Lock

from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin, ShowOrigin
from tools.widget_source import WidgetSource
from resources.lib.trakt_preferences import PreferencesError, _account_key


def _readback_scope(source, session, account, generation, revision):
    """Poll the widget before verifying the original session for a journal read."""
    if not source._owned():
        return None
    # Polling can process a profile switch even when the widget still
    # reports its old generation. Finish on the independent session.
    session.assert_current(generation)
    if (source._same_account() and (source._account, source._generation) == (account, generation)
            and session.data_revision == revision):
        return account, generation
    return None


class WidgetTarget:
    """The fixture pairs the saved view with its original account and generation.

    Share the recorder reservation across dialogs. The view guard verifies
    local access only. Membership and history require fresh independent reads.
    """

    def __init__(self, source, origin):
        if (type(source) is not WidgetSource or type(source._account) is not str
                or type(origin) not in (ListOrigin, ShowOrigin, EpisodeOrigin)):
            raise ValueError('invalid_target')
        try:
            _account_key(source._account)
        except PreferencesError:
            raise ValueError('invalid_target') from None
        self._source, self._origin = source, origin
        self._menu, self._cancelled = source._menu, source._cancelled
        self._scope = source._account, source._generation
        self._item = origin._item
        self._checking = Lock()
        self._lost = False
        if self.current() is None:
            raise ValueError('stale')

    def __reduce__(self):
        raise TypeError('noncopyable_target')

    @property
    def dialog_lock(self):
        return self._source._lock

    @property
    def kind(self):
        return self._item[0]

    @property
    def trakt_id(self):
        return self._item[-1] if self.kind == 'episode' else self._item[1]

    @property
    def generation(self):
        return self._scope[1]

    def current(self):
        if not self._checking.acquire(blocking=False):
            return None
        try:
            source = self._source
            # An owner probe can withdraw the saved row. The final view check
            # can in turn switch profiles or cancel. Finish with the original
            # menu and pure flags before sharing history or recording a change.
            if (not self._lost and source._owned() and self._origin.valid() and source._owned()
                    and source._view_current(self._origin, self._menu)
                    and self._cancelled() is False and source._same_account()
                    and self._origin._item is self._item and type(source._account) is str
                    and (source._account, source._generation) == self._scope):
                return self._scope
            self._lost = True
            return None
        except Exception:
            self._lost = True
            return None
        finally:
            self._checking.release()

    def guard(self, callback):
        def guarded(*args, **kwargs):
            if self.current() is None:
                raise ValueError('stale')
            try:
                answer = callback(*args, **kwargs)
            except Exception:
                # A failed interaction can still have lost access. Retire the
                # selection before the original account can reappear.
                self.current()
                raise ValueError('unavailable') from None
            if self.current() is None:
                raise ValueError('stale')
            return answer
        return guarded
