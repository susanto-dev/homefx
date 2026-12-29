"""Read one position from a file-checked local recording, without scheduling polls."""
from tools.native_capture import CapturedCallbacks
from tools.native_playback import EventResult, PlaybackEvents
from resources.lib.playback_events import EventError


class PositionSampler:
    """Bind once to the handle retained for the original dispatch."""

    def __init__(self, callbacks):
        if (type(callbacks) is not CapturedCallbacks or callbacks._selection is None
                or callbacks._selection._playing_file is None):
            raise ValueError('file_checked_recording_required')
        self._callbacks = callbacks

    def sample(self):
        callbacks = self._callbacks
        selection = callbacks._selection
        # Share the dialog reservation. A nested stop can still be delivered,
        # but another dispatch cannot take over the recorder mid-read.
        if not selection._offer_lock.acquire(blocking=False):
            return EventResult.BUSY
        try:
            sequence = callbacks.sequence

            def active():
                # The snapshot's owner or clock probe can capture a pause.
                # Check its sequence before probing a possibly absent file.
                return (callbacks.sequence == sequence and selection._recording_started()
                        and callbacks.sequence == sequence and selection._file_and_owner_active()
                        and callbacks.sequence == sequence)

            # Do not probe the playing file while a captured notification
            # still needs delivery. A failed probe permanently retires the file.
            if (selection._selected is None or selection._selected._events._sequence != sequence
                    or not active()):
                return EventResult.STALE
            position = selection._player.getTime()
            if not PlaybackEvents._sample(position, None):
                return EventResult.INVALID
            if not active():
                return EventResult.STALE
            duration = selection._player.getTotalTime()
            if not active():
                return EventResult.STALE
            if type(duration) in (int, float) and duration == 0:
                duration = None
            return callbacks.sample(position, duration, expected_sequence=sequence)()
        except EventError:
            return EventResult.BUSY
        except Exception:  # noqa: BLE001 - player errors can contain private file paths
            return EventResult.INVALID
        finally:
            selection._offer_lock.release()
