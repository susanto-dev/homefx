"""Rehearse a single in-memory resume decision between local selections."""
from threading import Lock

from tools.native_playback import LocalSelection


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
            previous, self._previous = self._previous, None
        if (type(previous) is not LocalSelection or type(current) is not LocalSelection
                or previous is current or previous._attempt_id == current._attempt_id):
            return False
        # Source ownership checks may pump another resume action. Reserve
        # the destination during this read, before offer_resume takes over.
        if not current._offer_lock.acquire(blocking=False):
            return False
        try:
            bookmark = previous.stopped_bookmark()
        finally:
            current._offer_lock.release()
        if bookmark is None:
            return False

        def confirm(position):
            # The initial destination check can invalidate the source, and
            # reading the source can pump a new sample on the destination.
            if previous.stopped_bookmark() != bookmark or not current._eligible('playing'):
                return False
            # After approval, offer_resume checks the destination again
            # following the last source probe, before entering seek.
            return (prompt(position) is True and current._eligible('playing')
                    and previous.stopped_bookmark() == bookmark)

        return current.offer_resume(bookmark, confirm, seek)
