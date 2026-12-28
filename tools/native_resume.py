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
            # Check the destination on both sides of the source probe.
            # Either ownership check can switch the file or pump a callback.
            # offer_resume performs the second check before entering seek.
            return (prompt(position) is True and current._eligible('playing')
                    and previous.stopped_bookmark() == bookmark)

        return current.offer_resume(bookmark, confirm, seek)
