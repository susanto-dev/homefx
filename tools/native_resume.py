"""Rehearse a single in-memory resume decision between local selections."""
from threading import Lock

from tools.native_playback import LocalSelection


_SPENT = object()


def _same_dispatch(previous, current):
    # Keep the owner weak across probes and dialogs. Even a replacement
    # player reporting the same file cannot inherit this resume.
    session = current._session() if current._session is not None else None
    if session is None or previous._session is None or previous._session() is not session:
        return False
    callbacks = session.callbacks
    if callbacks is None:
        return False
    selection, player, reader, owner = callbacks._timer_binding
    # The previous attempt is no longer session.current, so compare its
    # original binding directly instead of polling a stopped recording.
    old_player, old_reader, old_owner = previous._recording
    return (current is selection is callbacks._selection is session.current
            and current._session is owner and previous._session is old_owner
            and old_player is previous._player is current._player is session._player is player
            and old_reader is previous._playing_file is current._playing_file is session._playing_file is reader
            and current._check_recording())


class ResumeTransfer:
    """Use once after AV start on a fresh selection in the same profile.

    The harness supplies both attempts. Account generations are local to a
    profile. No position is persisted and no live player is constructed.
    """

    def __init__(self, previous):
        self._previous = previous
        self._lock = Lock()

    def __reduce__(self):
        # A copy would keep the prior stop available after a transfer.
        raise TypeError('noncopyable_resume_transfer')

    def offer(self, current, prompt, seek):
        """Consume before probing ownership or opening a potentially nested dialog."""
        with self._lock:
            previous, self._previous = self._previous, _SPENT
        if previous is _SPENT or type(current) is not LocalSelection:
            return False
        # Both the controls and direct transfers spend the destination's
        # single predecessor before any callback can open another offer.
        with current._lock:
            bound = hasattr(current, '_resume_source')
            if bound:
                source, current._resume_source = current._resume_source, None
        if type(previous) is not LocalSelection or previous._attempt_id == current._attempt_id:
            return False
        if bound and (source is None or source() is not previous or previous._attempt_id >= current._attempt_id):
            return False

        def attached():
            if bound:
                return _same_dispatch(previous, current)
            # Standalone fixtures may use different players, but each must
            # keep its own original recorder through the final seek.
            return (current._session is None and previous._session is None
                    and previous._check_recording() and current._check_recording())

        if not attached():
            return False
        # Source ownership checks may pump another resume action. Reserve
        # the destination during this read, before offer_resume takes over.
        if not current._offer_lock.acquire(blocking=False):
            return False
        try:
            bookmark = previous.stopped_bookmark()
        finally:
            current._offer_lock.release()

        if bookmark is None or not attached():
            return False

        def confirm(position):
            # The initial destination check can invalidate the source, and
            # reading the source can pump a new sample on the destination.
            if (previous.stopped_bookmark() != bookmark or not current._eligible('playing')
                    or not attached()):
                return False
            # After approval, offer_resume checks the destination again
            # following the last source probe, before entering seek.
            return (prompt(position) is True and attached() and current._eligible('playing')
                    and previous.stopped_bookmark() == bookmark and attached())

        def guarded_seek(position):
            # The final destination probe can also replace the recorder.
            return seek(position) if attached() else False

        return current._offer_resume(bookmark, confirm, guarded_seek)
