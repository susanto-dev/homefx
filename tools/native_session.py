"""Coordinate explicit local attempts for one offline recording player."""
import time
from threading import Lock

from tools.native_capture import CapturedCallbacks
from tools.native_playback import LocalSelection, PlaybackResult
from resources.lib.playback_events import MAX_ID


class RecordingSession:
    """Allocate attempt IDs within this session only. Never infer a player stop.

    One harness must own the recorder and route every choice through this
    session. Retain the callback source at dispatch for that attempt, never
    look it up again to deliver a delayed notification.
    """

    def __init__(self, player, generation, cancelled, current_generation, *, clock=time.monotonic):
        self._player, self._generation = player, generation
        self._cancelled, self._owner, self._clock = cancelled, current_generation, clock
        self._lock = Lock()
        self._choosing = False
        self._last_id = 0
        self._current = self._callbacks = None

    @property
    def current(self):
        with self._lock:
            return self._current

    @property
    def callbacks(self):
        with self._lock:
            return self._callbacks

    def choose(self, confirmed, candidates, picker):
        with self._lock:
            # Only an accepted terminal player event sets _finished. Expiry,
            # cancellation or a changed account cannot release an issued play.
            if self._choosing or (self._current is not None and not self._current._finished):
                return PlaybackResult.ALREADY_ATTEMPTED
            if self._last_id >= MAX_ID:
                return PlaybackResult.STATE_UNAVAILABLE
            self._choosing = True
            self._last_id += 1
            self._current = self._callbacks = None

        try:
            try:
                selection = LocalSelection(self._player, self._last_id, self._generation,
                                           self._cancelled, self._owner, confirmed=confirmed,
                                           candidates=candidates, clock=self._clock)
            except ValueError:
                return PlaybackResult.INVALID_INPUT

            def pick(labels):
                choice = picker(labels)
                if type(choice) is int and 0 <= choice < len(labels):
                    # Publish only after the one-use picker has been entered,
                    # before a synchronous AV start can arrive inside play().
                    callbacks = CapturedCallbacks(selection)
                    with self._lock:
                        self._current, self._callbacks = selection, callbacks
                return choice

            result = selection.choose(pick)
            if result not in (PlaybackResult.ACCEPTED, PlaybackResult.START_UNCERTAIN):
                with self._lock:
                    self._current = self._callbacks = None
            return result
        finally:
            with self._lock:
                self._choosing = False
