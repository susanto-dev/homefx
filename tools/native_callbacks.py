"""Translate simulated Kodi player notifications into offline observations."""
from tools.native_playback import EventResult, PlaybackEvents


# onPlayBackStarted alone cannot establish that audio or video has started.
_EVENTS = {
    'onAVStarted': 'av_started',
    'onPlayBackPaused': 'paused',
    'onPlayBackResumed': 'resumed',
    'onPlayBackEnded': 'ended',
    'onPlayBackStopped': 'stopped',
    'onPlayBackError': 'error',
}


class NativeCallbacks:
    """Accept only events explicitly correlated by the recording harness.

    Kodi callback names carry no identity. The harness supplies the attempt,
    account generation and original sequence at capture time. Never infer them
    from the latest selection or renumber events when delivery is delayed.
    """

    def __init__(self, playback):
        self._observe = playback.observe

    def callback(self, name, *, attempt_id=None, generation=None, sequence=None):
        event = _EVENTS.get(name) if type(name) is str else None
        if event is None:
            return EventResult.INVALID
        return self._forward(attempt_id, generation, sequence, event)

    def sample(self, position, duration=None, *, attempt_id=None, generation=None, sequence=None):
        """Forward a separate position reading in seconds, including seeks."""
        # Match the capture handle's validation before a LocalSelection can
        # consult (and permanently retire) the recording file.
        if not PlaybackEvents._sample(position, duration):
            return EventResult.INVALID
        return self._forward(attempt_id, generation, sequence, 'sample', position, duration)

    def _forward(self, attempt_id, generation, sequence, event, position=None, duration=None):
        if attempt_id is None or generation is None or sequence is None:
            return EventResult.INVALID
        # PlaybackEvents serializes callbacks and samples under the same
        # nonblocking lock. Surface BUSY unchanged, without queuing or replay.
        return self._observe(attempt_id, generation, sequence, event, position, duration)
