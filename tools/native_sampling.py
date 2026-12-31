"""Read one position from a file-checked local recording, without scheduling polls."""
from inspect import getattr_static
from types import FunctionType

from tools.native_capture import CapturedCallbacks
from tools.native_playback import EventResult, PlaybackEvents
from resources.lib.playback_events import EventError


def _reader(player, name, source):
    # Bind ordinary recorder methods without executing a dynamic lookup.
    if type(source) is FunctionType and getattr_static(type(player), name, None) is source:
        return source.__get__(player)
    if type(source) is not FunctionType and getattr_static(type(source), '__get__', None) is not None:
        return None
    return source


class PositionSampler:
    """Bind once to the handle retained for the original dispatch."""

    def __init__(self, callbacks):
        if (type(callbacks) is not CapturedCallbacks or callbacks._selection is None
                or callbacks._selection._playing_file is None):
            raise ValueError('file_checked_recording_required')
        self._callbacks = callbacks

    def sample(self, *, guard=None):
        """An optional passive binding check must also hold between recorder reads."""
        callbacks = self._callbacks
        selection, player, probe, owner = callbacks._timer_binding

        def attached():
            if (callbacks._selection is not selection or selection._player is not player
                    or selection._playing_file is not probe or selection._session is not owner):
                return False
            if owner is None:
                return True
            session = owner()
            return (session is not None and session._player is player and session._playing_file is probe
                    and session._current is selection and session._callbacks is callbacks)

        # Share the dialog reservation. A nested stop can still be delivered,
        # but another dispatch cannot take over the recorder mid-read.
        if not selection._offer_lock.acquire(blocking=False):
            return EventResult.BUSY
        try:
            marker = selection._pending_seek
            if marker is not None and not marker.delivered:
                return EventResult.STALE
            sequence = callbacks.sequence
            if not attached():
                return EventResult.STALE
            # A timer callback can replace the other reader without changing
            # the file or emitting a player event. Pin both for this pair.
            time_source = getattr_static(player, 'getTime')
            total_source = getattr_static(player, 'getTotalTime')
            read_time = _reader(player, 'getTime', time_source)
            read_total = _reader(player, 'getTotalTime', total_source)
            if not callable(read_time) or not callable(read_total):
                return EventResult.INVALID

            def bound():
                return ((guard is None or guard() is True) and attached() and selection._pending_seek is marker
                        and getattr_static(player, 'getTime', None) is time_source
                        and getattr_static(player, 'getTotalTime', None) is total_source)

            def active():
                # The snapshot's owner or clock probe can capture a pause.
                # Check its sequence before probing a possibly absent file.
                return (callbacks.sequence == sequence and bound() and selection._recording_started()
                        and callbacks.sequence == sequence and bound() and selection._file_and_owner_active()
                        and callbacks.sequence == sequence and bound())

            # Do not probe the playing file while a captured notification
            # still needs delivery. A failed probe permanently retires the file.
            if (selection._selected is None or selection._selected._events._sequence != sequence
                    or not active()):
                return EventResult.STALE
            position = read_time()
            if not PlaybackEvents._sample(position, None):
                return EventResult.INVALID
            if not active():
                return EventResult.STALE
            duration = read_total()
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
