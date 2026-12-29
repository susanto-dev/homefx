"""Bind a synthetic account action to one live Home selection, never a label."""
from tools.skin_details import CardDetails
from tools.skin_episodes import EpisodeChoice
from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, _identifier


class CardTarget:
    """An ephemeral identity check, not authorization to record an action.

    The account probe and episode reader belong to the offline fixture.
    Reopen details after access loss, even if a matching item reappears.
    """

    __slots__ = ('_rows', '_details', '_episode', '_scope', '_checking', '_lost', '_id')

    def __init__(self, rows, details, episode=None):
        if (type(rows) is not HomeRows or type(details) is not CardDetails
                or episode is not None and type(episode) is not EpisodeChoice):
            raise PlaylistError('invalid_target')
        self._rows, self._details, self._episode = rows, details, episode
        self._checking = self._lost = False
        self._scope = rows._snapshot()._scope
        self._id = details._title_id if episode is None else episode._episode[2]
        if not _identifier(self._id) or self.current() is None:
            raise PlaylistError('stale')

    @property
    def dialog_lock(self):
        return self._rows._dialog_lock

    def __reduce__(self):
        raise TypeError('noncopyable_target')

    @property
    def kind(self):
        return self._details._kind if self._episode is None else 'episode'

    @property
    def trakt_id(self):
        return self._id

    @property
    def generation(self):
        return self._scope[1]

    def current(self):
        if self._lost or self._checking:
            return None
        self._checking = True
        try:
            if self._episode is not None:
                if (self._episode.identity(self._rows, self._details) is None
                        or self._episode._episode[2] != self._id):
                    raise PlaylistError('stale')
            else:
                self._details.card(self._rows)
            if self._rows._snapshot()._scope != self._scope:
                raise PlaylistError('stale')
            return self._scope
        except Exception:
            self._lost = True
            return None
        finally:
            self._checking = False

    def guard(self, callback):
        """Discard stale answers even when access changes inside a fixture dialog."""
        def guarded(*args, **kwargs):
            if self.current() is None:
                raise PlaylistError('stale')
            try:
                result = callback(*args, **kwargs)
            except Exception:
                # A failed interaction can still have lost access. Retire the
                # selection before the original account can reappear.
                self.current()
                raise PlaylistError('unavailable') from None
            if self.current() is None:
                raise PlaylistError('stale')
            return result
        return guarded
