"""Coordinate explicit local attempts for one offline recording player."""
import time
from threading import Lock

from tools.native_capture import CapturedCallbacks
from tools.native_controls import PlaybackControls
from tools.native_followup import NextOffer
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
        self._offered = False
        self._pending = None
        self._current = self._callbacks = self._controls = None

    @property
    def current(self):
        with self._lock:
            return self._current

    @property
    def callbacks(self):
        with self._lock:
            return self._callbacks

    @property
    def controls(self):
        with self._lock:
            return self._controls

    def _available(self):
        # A terminal notification can arrive while a subtitle or resume
        # dialog still owns the recorder. Wait for that interaction to end.
        return not self._choosing and (self._current is None or
                                       self._current._finished and not self._current._offer_lock.locked())

    def offer_next(self, previous, candidate, prompt, recheck):
        """Bind one approval to the session's exact completed selection."""
        with self._lock:
            if (previous is None or previous is not self._current or not self._available()
                    or self._offered or self._last_id >= MAX_ID):
                return False
            self._choosing = self._offered = True
        try:
            if not callable(recheck):
                return False
            identity = previous.offer_next(candidate, prompt, recheck=recheck)
            if identity is None:
                return False
            with self._lock:
                self._pending = NextOffer(previous, identity, recheck)
            return True
        finally:
            with self._lock:
                self._choosing = False

    def choose_next(self, previous, candidates, picker):
        """Use an approved successor once, through the same recorder as a normal choice."""
        if previous is None:
            return PlaybackResult.INVALID_INPUT
        return self._choose(None, candidates, picker, previous)

    def choose(self, confirmed, candidates, picker):
        return self._choose(confirmed, candidates, picker, None)

    def _choose(self, confirmed, candidates, picker, previous):
        with self._lock:
            # Only an accepted terminal player event sets _finished. Expiry,
            # cancellation or a changed account cannot release an issued play.
            if not self._available():
                return PlaybackResult.ALREADY_ATTEMPTED
            if self._last_id >= MAX_ID:
                return PlaybackResult.STATE_UNAVAILABLE
            offer = None
            if previous is not None:
                offer = self._pending
                if offer is None or previous is not self._current or previous is not offer.previous:
                    return PlaybackResult.ALREADY_ATTEMPTED
                confirmed = offer.identity
            # Even a cancelled intervening choice supersedes the prior offer.
            self._pending = None
            self._offered = False
            self._choosing = True
            self._last_id += 1
            self._current = self._callbacks = self._controls = None

        try:
            try:
                selection = LocalSelection(self._player, self._last_id, self._generation,
                                           self._cancelled, self._owner, confirmed=confirmed,
                                           candidates=candidates, clock=self._clock)
            except ValueError:
                return PlaybackResult.INVALID_INPUT

            if offer is not None and previous._selected._fixture in selection._files:
                return PlaybackResult.INVALID_INPUT

            def pick(labels):
                choice = picker(labels) if offer is None else offer.pick(picker, labels)
                if type(choice) is int and 0 <= choice < len(labels):
                    # Publish only after the one-use picker has been entered,
                    # before a synchronous AV start can arrive inside play().
                    callbacks = CapturedCallbacks(selection)
                    controls = PlaybackControls(selection)
                    with self._lock:
                        self._current, self._callbacks, self._controls = selection, callbacks, controls
                return choice

            result = selection.choose(pick)
            if result not in (PlaybackResult.ACCEPTED, PlaybackResult.START_UNCERTAIN):
                with self._lock:
                    self._current = self._callbacks = self._controls = None
            return result
        finally:
            with self._lock:
                self._choosing = False
