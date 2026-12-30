"""Reserve one offline recorder across explicit, synthetic provider selections."""
from contextlib import contextmanager
from threading import Lock
import time
from weakref import ref

from tools.direct_playback import PlaybackResult, _AttemptClock, _playback_owner, play_selected_with_recovery
from tools.direct_readiness import check_account, recheck
from tools.direct_restart import DirectRestart
from tools.direct_selection import DirectSelection, selection_title
from tools.direct_tracks import EmbeddedTracks
from tools.native_capture import CapturedCallbacks
from tools.native_playback import _blocked_owner
from resources.lib.debrid_auth import AuthError
from resources.lib.debrid_session import Session
from resources.lib.playback_events import MAX_ID, EventError, PlaybackEvents


class DirectRecordingSession:
    """One memory-backed session and recorder. Retain the original event handle.

    Busy submissions never reach the selector or queue a retry. Only an explicit
    rejection before AV evidence or an observed terminal player event releases
    a dispatched recording. Losing observation alone cannot prove a stop.
    """

    def __init__(self, session, player, cancelled, *, clock=time.monotonic, track_player=None):
        self._session, self._player = session, player
        self._selection_owner = object()
        self._track_player = track_player
        self._cancelled, self._clock = cancelled, clock
        self._lock = Lock()
        self._busy = False
        self._last_id = 0
        self._observer = self._callbacks = self._tracks = None

    def __reduce__(self):
        # A shallow copy shares the approval owner but loses subsequent busy
        # and callback updates, allowing another dispatch before a tagged stop.
        raise TypeError('noncopyable_recording_session')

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
            if current is None or not current._track_active(attempt, generation):
                return False
            # An ownership probe may have released the last external handle.
            # Our temporary reference must not authorize a stale control.
            del current
            return session() is not None

        return EmbeddedTracks(self._track_player, active)

    def _blocked_control(self, owner, generation):
        blocked = _blocked_owner(self._cancelled, owner, generation)
        if blocked is not None:
            return blocked
        # A final shutdown poll can disconnect this grant. Check the local
        # store without another callback before issuing a recorder control.
        session = self._session
        if isinstance(session, DirectRestart):
            session = session._session
        if isinstance(session, Session):
            try:
                session._ready_generation(generation)
            except AuthError as error:
                if error.args == ('session_changed',):
                    return PlaybackResult.SESSION_CHANGED
                raise
        return None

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
        if self._blocked_control(self._session.current_generation, generation) is not None:
            return False
        # A callback may be invalidating playback during the final ownership
        # check. Never act on its previous state or wait for delivery.
        with self._lock:
            if self._busy or self._observer is not observer or not observer._lock.acquire(blocking=False):
                return False
            try:
                return not self._callbacks.terminal_captured and observer._state in ('playing', 'paused')
            finally:
                observer._lock.release()

    def snapshot(self):
        with self._lock:
            observer = self._observer
        try:
            result = observer.snapshot() if observer is not None else None
        except EventError:
            return None
        # A terminal recording can be retired during the observation probes,
        # even when the next explicit selection belongs to the same account.
        with self._lock:
            return result if self._observer is observer else None

    @contextmanager
    def _reserve(self):
        """Exclude overlapping checks and dispatch without locking across callbacks."""
        with self._lock:
            acquired = not self._busy and (self._tracks is None or not self._tracks.busy)
            if acquired:
                self._busy = True
        if not acquired:
            yield PlaybackResult.ALREADY_ATTEMPTED
            return
        try:
            # A later account change can erase the old observation. Preserve
            # only proof of an accepted terminal event across that change.
            if self._callbacks is not None and not self._callbacks.terminal_accepted:
                self.snapshot()  # Still apply cancellation, generation and timeout guards.
                yield PlaybackResult.ALREADY_ATTEMPTED
                return
            if self._last_id >= MAX_ID or not callable(self._player):
                yield PlaybackResult.STATE_UNAVAILABLE
                return
            # Retire a proven terminal attempt before an account read can
            # refresh the grant and invalidate the previous generation.
            with self._lock:
                self._observer = self._callbacks = self._tracks = None
            yield None
        finally:
            with self._lock:
                self._busy = False

    def prepare(self, identity, link, confirm):
        """Read the synthetic account, then confirm a selection without resolving it."""
        title = selection_title(identity, link)
        if title is None or not callable(confirm):
            return 'invalid', None, None
        with self._reserve() as blocked:
            if blocked is not None:
                return ('busy' if blocked == PlaybackResult.ALREADY_ATTEMPTED else 'unavailable'), None, None
            status, generation = check_account(self._session, self._cancelled)
            if status != 'ready':
                return status, None, None
            selection = DirectSelection(title, link, generation, _owner=self._selection_owner)
            try:
                answer = confirm(dict(title))
            except Exception:  # noqa: BLE001 - a private dialog failure cannot approve a source
                return 'unavailable', None, None
            if type(answer) is not dict:
                return 'declined', None, None
            answer = answer.copy()
            if (any(type(key) is not str for key in answer)
                    or set(answer) != {'title_matches', 'authorized', 'host_supported'}
                    or selection.confirm(**answer) is None):
                return 'declined', None, None
            status = recheck(self._session, self._cancelled, generation)
            if status != 'ready':
                return status, None, None
            return 'ready', selection, generation

    def play(self, selection, identity, generation):
        result, _ = self.play_with_recovery(selection, identity, generation)
        return result

    def play_with_recovery(self, selection, identity, generation):
        """Return the playback result and a private-data-free reason only for resolution failures."""
        with self._reserve() as blocked:
            if blocked is not None:
                return blocked, None
            return self._submit(selection, identity, generation)

    def _submit(self, selection, identity, generation):
        # Include observer setup in the attempt's existing 60-second budget.
        # Retained callbacks need the clock, not the recording session.
        # Capturing self here would keep abandoned subtitle controls alive.
        tick = _AttemptClock(self._clock, maximum=10 ** 12)
        blocked = None

        def dispatch(url, title, resume):
            nonlocal blocked
            self._last_id += 1
            try:
                owner = _playback_owner(self._session)
                observer = PlaybackEvents(self._last_id, generation, self._cancelled, owner, tick)
                handle = CapturedCallbacks.for_dispatch(observer, self._last_id, generation)
                tracks = self._bind_tracks(self._last_id, generation)
                # Setup and ownership checks can consume either the observer's
                # startup window or the remaining resolution budget.
                state = observer.snapshot().state
                if state == 'unavailable':
                    blocked = PlaybackResult.STATE_UNAVAILABLE
                elif state != 'waiting':
                    blocked = PlaybackResult(state)
                elif tick.expired():
                    blocked = PlaybackResult.EXPIRED
                else:
                    blocked = self._blocked_control(owner, generation)
            except Exception:  # noqa: BLE001 - no private dependency errors
                blocked = PlaybackResult.STATE_UNAVAILABLE
            if blocked is not None:
                return False
            with self._lock:
                self._observer, self._callbacks, self._tracks = observer, handle, tracks
            return self._player(url, title, resume)

        result, reason = play_selected_with_recovery(
            selection, identity, generation, self._session, dispatch, self._cancelled,
            clock=tick, _owner=self._selection_owner)
        if blocked is not None:
            return blocked, None
        if result == PlaybackResult.ACCEPTED:
            # PlaybackAttempt sampled the shared clock after dispatch. A slow
            # final owner check or recorder can exhaust the shorter AV window.
            # Keep the reservation, but respect an already observed start.
            observer = self._observer
            if not observer._lock.acquire(blocking=False):
                return PlaybackResult.START_UNCERTAIN, None
            try:
                # A synchronous callback may have lost observation even if
                # the account, shutdown or clock probe works again now.
                if observer._state in ('session_changed', 'cancelled', 'unavailable', 'expired'):
                    return PlaybackResult.START_UNCERTAIN, None
                if (observer._state == 'waiting'
                        and tick._last - observer._created >= observer._timeout):
                    return PlaybackResult.START_UNCERTAIN, None
            finally:
                observer._lock.release()
        if result == PlaybackResult.START_REJECTED:
            # Capture may precede delivery. Seal the handle before releasing an
            # explicit rejection, so even a racing start cannot be orphaned.
            if not self.callbacks.close_if_unused():
                return PlaybackResult.START_UNCERTAIN, None
            with self._lock:
                self._observer = self._callbacks = self._tracks = None
        return result, reason
