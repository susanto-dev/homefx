"""Reserve one offline recorder across explicit, synthetic provider selections."""
from threading import Lock
import time
from weakref import ref

from tools.direct_playback import PlaybackResult, play_selected
from tools.direct_tracks import EmbeddedTracks
from tools.native_capture import CapturedCallbacks
from tools.native_playback import _blocked_owner
from resources.lib.playback_events import MAX_ID, EventError, PlaybackEvents, _seconds


class DirectRecordingSession:
    """One memory-backed session and recorder. Retain the original event handle.

    Busy submissions never reach the selector or queue a retry. Only an explicit
    rejection before AV evidence or an observed terminal player event releases
    a dispatched recording. Losing observation alone cannot prove a stop.
    """

    def __init__(self, session, player, cancelled, *, clock=time.monotonic, track_player=None):
        self._session, self._player = session, player
        self._track_player = track_player
        self._cancelled, self._clock = cancelled, clock
        self._lock = Lock()
        self._busy = False
        self._last_id = 0
        self._observer = self._callbacks = self._tracks = None

    @property
    def callbacks(self):
        with self._lock:
            return self._callbacks

    @property
    def tracks(self):
        """Keep this handle with the originating UI, even when the same link is replayed."""
        with self._lock:
            return self._tracks

    def _bind_tracks(self, attempt, generation):
        if self._track_player is None:
            return None
        session = ref(self)

        def active():
            current = session()
            return current is not None and current._track_active(attempt, generation)

        return EmbeddedTracks(self._track_player, active)

    def _track_active(self, attempt, generation):
        with self._lock:
            if self._busy or attempt != self._last_id or self._observer is None:
                return False
            observer = self._observer
        try:
            if observer.snapshot().state not in ('playing', 'paused'):
                return False
        except EventError:
            return False
        if _blocked_owner(self._cancelled, self._session.current_generation, generation) is not None:
            return False
        # The final ownership check can itself pump a stop notification.
        with self._lock:
            return (not self._busy and self._observer is observer
                    and observer._state in ('playing', 'paused'))

    def snapshot(self):
        with self._lock:
            observer = self._observer
        try:
            return observer.snapshot() if observer is not None else None
        except EventError:
            return None

    def play(self, selection, identity, generation):
        with self._lock:
            if self._busy or (self._tracks is not None and self._tracks.busy):
                return PlaybackResult.ALREADY_ATTEMPTED
            self._busy = True
        try:
            if self._observer is not None:
                current = self.snapshot()
                if current is None or current.state not in ('ended', 'stopped', 'error'):
                    return PlaybackResult.ALREADY_ATTEMPTED
            if self._last_id >= MAX_ID or not callable(self._player):
                return PlaybackResult.STATE_UNAVAILABLE
            with self._lock:
                self._observer = self._callbacks = self._tracks = None
            return self._submit(selection, identity, generation)
        finally:
            with self._lock:
                self._busy = False

    def _submit(self, selection, identity, generation):
        # Include observer setup in the attempt's existing 60-second budget.
        started = last = None
        blocked = None

        def tick():
            nonlocal started, last
            now = self._clock()
            if not _seconds(now, 10 ** 12) or (last is not None and now < last):
                raise ValueError('invalid_clock')
            if started is None:
                started = now
            last = now
            return now

        def dispatch(url, title, resume):
            nonlocal blocked
            self._last_id += 1
            try:
                owner = self._session.current_generation
                observer = PlaybackEvents(self._last_id, generation, self._cancelled, owner, tick)
                handle = CapturedCallbacks.for_dispatch(observer, self._last_id, generation)
                tracks = self._bind_tracks(self._last_id, generation)
                blocked = (PlaybackResult.EXPIRED if last - started >= 60
                           else _blocked_owner(self._cancelled, owner, generation))
            except Exception:  # noqa: BLE001 - no private dependency errors
                blocked = PlaybackResult.STATE_UNAVAILABLE
            if blocked is not None:
                return False
            with self._lock:
                self._observer, self._callbacks, self._tracks = observer, handle, tracks
            return self._player(url, title, resume)

        result = play_selected(selection, identity, generation, self._session, dispatch,
                               self._cancelled, clock=tick)
        if blocked is not None:
            return blocked
        if result == PlaybackResult.START_REJECTED:
            # Capture may precede delivery. Seal the handle before releasing an
            # explicit rejection, so even a racing start cannot be orphaned.
            current = self.snapshot()
            if current is None or current.state != 'waiting' or not self.callbacks.close_if_unused():
                return PlaybackResult.START_UNCERTAIN
            with self._lock:
                self._observer = self._callbacks = self._tracks = None
        return result
