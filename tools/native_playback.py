"""Offline rehearsal of one local Kodi dispatch. Never packaged with either add-on.

The harness supplies a recording player and a previously confirmed identity/file
pair. Fixture names are synthetic, never opened or resolved. A real adapter would
need both an authorized media picker and a way to correlate Kodi callbacks.
"""
from pathlib import Path
import re
import sys
from threading import Lock
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx'))
from resources.lib.playback import PlaybackResult, _metadata
from resources.lib.playback_events import EventResult, PlaybackEvents


class NativePlayback:
    """A single confirmed selection and its explicitly tagged player events.

    The injected guards must be bounded and read-only. The one-use lock covers
    this attempt only. A concurrent account change cannot undo an issued play.
    """

    def __init__(self, player, attempt_id, generation, cancelled, current_generation,
                 *, confirmed, fixture, clock=time.monotonic):
        if (type(fixture) is not str or
                not re.fullmatch(r'/homefx-rehearsal/[A-Za-z0-9_-]{1,64}\.(mkv|mp4)', fixture)):
            raise ValueError('invalid_local_fixture')
        self._identity = _metadata(confirmed)
        self._fixture = fixture
        self._play = player.play
        self._events = PlaybackEvents(attempt_id, generation, cancelled, current_generation, clock)
        self._cancelled = cancelled
        self._current, self._generation = current_generation, generation
        self._lock = Lock()
        self._used = self._issued = False

    def _blocked(self):
        try:
            state = self.snapshot().state
            if state in {'cancelled', 'expired', 'session_changed'}:
                return PlaybackResult(state)
            if state == 'unavailable':
                return PlaybackResult.STATE_UNAVAILABLE
            # The observer's last clock call may pump a cancellation or account
            # change. Read ownership last on both sides of the player call.
            cancelled = self._cancelled()
            if type(cancelled) is not bool:
                return PlaybackResult.STATE_UNAVAILABLE
            if cancelled:
                return PlaybackResult.CANCELLED
            current = self._current()
            if type(current) is not int or current != self._generation:
                return PlaybackResult.SESSION_CHANGED
        except Exception:
            return PlaybackResult.STATE_UNAVAILABLE
        return None

    def dispatch(self, metadata):
        """Consume this attempt, even on mismatch, cancellation or lost acknowledgement."""
        with self._lock:
            if self._used:
                return PlaybackResult.ALREADY_ATTEMPTED
            self._used = True
        try:
            if _metadata(metadata) != self._identity:
                return PlaybackResult.INVALID_INPUT
        except ValueError:
            return PlaybackResult.INVALID_INPUT

        blocked = self._blocked()
        if blocked is not None:
            return blocked

        # A correlated start can arrive inside play(), even if the call raises.
        self._issued = True
        try:
            result = self._play(item=self._fixture)
        except Exception:
            return PlaybackResult.START_UNCERTAIN
        if result is not None or self._blocked() is not None:
            return PlaybackResult.START_UNCERTAIN
        # Kodi's void return says nothing about AV start or eventual completion.
        return PlaybackResult.ACCEPTED

    def observe(self, attempt_id, generation, sequence, event, position=None, duration=None):
        """Only forward events tagged by the harness, never infer tags from the latest selection."""
        if not self._issued:
            return EventResult.STALE
        return self._events.observe(attempt_id, generation, sequence, event, position, duration)

    def snapshot(self):
        return self._events.snapshot()
