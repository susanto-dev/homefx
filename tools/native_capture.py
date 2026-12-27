"""Bind simulated notifications to one recording attempt at capture time."""
from threading import Lock

from tools.native_callbacks import NativeCallbacks, _EVENTS
from tools.native_playback import EventResult, LocalSelection, PlaybackEvents
from resources.lib.playback_events import MAX_ID


class CapturedCallbacks:
    """One handle per selection, supplied to the recorder for that dispatch.

    The caller keeps any delayed deliveries. No queue or lookup of the latest
    selection is involved. Real untagged Kodi notifications cannot use this
    as proof of which dispatch produced them.
    """

    def __init__(self, selection):
        if type(selection) is not LocalSelection:
            raise ValueError('invalid_capture_target')
        self._selection = selection
        self._bridge = NativeCallbacks(selection)
        self._lock = Lock()
        self._sequence = 0

    def callback(self, name):
        if type(name) is not str or name not in _EVENTS:
            return lambda: EventResult.INVALID
        return self._capture(self._bridge.callback, name)

    def sample(self, position, duration=None):
        if not PlaybackEvents._sample(position, duration):
            return lambda: EventResult.INVALID
        return self._capture(self._bridge.sample, position, duration)

    def _capture(self, forward, *args):
        selection = self._selection
        with self._lock:
            if selection._selected is None or not selection._selected._issued:
                return lambda: EventResult.STALE
            if self._sequence >= MAX_ID:
                return lambda: EventResult.INVALID
            self._sequence += 1
            sequence = self._sequence
        attempt, generation = selection._attempt_id, selection._generation

        def deliver():
            nonlocal forward
            with self._lock:
                send, forward = forward, None
            if send is None:
                return EventResult.STALE
            # Consume before calling the observer, even when it reports BUSY.
            return send(*args, attempt_id=attempt, generation=generation, sequence=sequence)

        return deliver
