"""Offline personal discovery from a selected Video widget or directory."""
from threading import Lock
from time import monotonic_ns

from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_playback import _blocked_owner
from tools.source_discovery import SourceDiscovery
from tools.source_grants import FixtureRecorder, SourceGrants
from resources.lib.playback_events import _integer


class WidgetSource:
    """One recorder per synthetic profile. Owner and cancellation are pure flag reads.

    The caller supplies trusted guarded library results and fabricated source
    readers. No Kodi calls, external search, provider resolution or real URLs.
    """

    def __init__(self, generation, cancelled, current_generation, *, clock=monotonic_ns, account=None, tracks=None):
        if not _integer(generation, 1) or not all(map(callable, (cancelled, current_generation, clock))):
            raise ValueError('invalid_widget_session')
        self._generation, self._cancelled, self._current = generation, cancelled, current_generation
        self._account = account
        self._lock = Lock()
        self._return = self._grants = None
        self._lost = False
        if tracks is None:
            self._local = FixtureRecorder()
        else:
            from tools.widget_subtitles import TrackRecorder
            self._local = TrackRecorder(tracks)
        self._media = FixtureRecorder()
        self._menu = SourceDiscovery(generation, self._stopped, current_generation, clock=clock,
                                     local_player=self._local, media_player=self._media,
                                     resume_account=account)

    def __reduce__(self):
        raise TypeError('noncopyable_widget_source')

    @property
    def recorded(self):
        return tuple(self._local.items)

    @property
    def media_recorded(self):
        return tuple(self._media.items)

    @property
    def timing(self):
        return self._menu.timing

    @property
    def local_callbacks(self):
        return self._menu.local_callbacks

    @property
    def media_callbacks(self):
        return self._menu.media_callbacks

    def _stopped(self):
        return (self._lost or self._cancelled() is not False
                or self._grants is not None and not self._grants.current())

    def _owned(self):
        return _blocked_owner(self._stopped, self._current, self._generation) is None

    def active(self, callbacks):
        """Check one local attempt under the caller's dialog reservation.

        Local controls verify the actual recorded file separately. A captured
        stop vetoes an interaction even before its delivery releases focus.
        """
        binding = self._return
        if (callbacks is None or binding is None or callbacks is not binding[0]
                or callbacks is not self.local_callbacks or callbacks.terminal_captured):
            return False
        try:
            current = self._menu._local.current
            return (current.snapshot().state in ('playing', 'paused')
                    and binding[1].valid() and self._owned()
                    and FixtureRecorder.getPlayingFile(self._local) == current._selected._fixture
                    and binding is self._return and callbacks is self.local_callbacks
                    and not callbacks.terminal_captured)
        except Exception:
            return False

    def discover(self, origin, *, requested, local, supplied, cloud, picker, scope=None):
        if requested is not True:
            return 'ignored'
        if type(origin) not in (ListOrigin, EpisodeOrigin) or not callable(picker):
            return 'invalid'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if any(h is not None and not h.terminal_accepted
                   for h in (self.local_callbacks, self.media_callbacks)):
                return 'busy'
            # Even Back on a newer choice supersedes a prior return target.
            self._return = None
            title = origin.identity
            self._grants = SourceGrants(title, self._generation)

            def confirmed():
                # Keep profile access at the interaction boundaries, outside
                # the high-frequency native player and callback polls.
                if not self._owned() or not origin.valid() or not self._owned():
                    self._lost = True
                    return False
                return True

            def reader(group, callback):
                read = self._grants.wrap(group, callback)

                def guarded(identity):
                    if not confirmed():
                        raise ValueError('stale')
                    return read(identity)
                return guarded

            def pick(*args):
                if not confirmed():
                    return -1
                answer = picker(*args)
                return answer if confirmed() else -1

            self._local.confirm = self._media.confirm = confirmed
            previous = self.media_callbacks
            status, _ = self._menu.choose(title, local=reader('local', local),
                                          supplied=reader('supplied', supplied),
                                          cloud=reader('cloud', cloud), picker=pick, scope=scope)
            if status == 'accepted':
                handle = self.media_callbacks if self.media_callbacks is not previous else self.local_callbacks
                self._return = handle, origin
            return status
        except Exception:
            return 'unavailable'
        finally:
            self._local.confirm = self._media.confirm = self._grants = None
            self._lost = False
            self._lock.release()

    def take_focus(self, callbacks, source_ref, result):
        """Consume one matching stop and locate the same title in fresh rows."""
        if callbacks is None or not self._lock.acquire(blocking=False):
            return None
        try:
            if (self._return is None or callbacks is not self._return[0]
                    or not callbacks.terminal_accepted):
                return None
            _, origin = self._return
            self._return = None
            if self._owned():
                return origin.locate(source_ref, result, final_check=self._owned)
        finally:
            self._lock.release()
        return None
