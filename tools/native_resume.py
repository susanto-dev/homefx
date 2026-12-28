"""Rehearse a single in-memory resume decision between local selections."""
from threading import Lock

from tools.native_playback import LocalSelection


_SPENT = object()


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
        if bound:
            if (source is None or source() is not previous or previous._player is not current._player
                    or previous._attempt_id >= current._attempt_id):
                return False
        elif current._session is not None or previous._session is not None:
            # Unbound transfers belong only to standalone fixtures.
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

        return current._offer_resume(bookmark, confirm, seek)
