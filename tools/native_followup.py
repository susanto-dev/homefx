"""Rehearse a next offer and a separate, explicit local source choice."""
from threading import Lock

from tools.native_next import next_identity
from tools.native_playback import LocalSelection, PlaybackResult


class NextSelection:
    """One handoff within a recording harness. Never initiate play from an offer.

    The harness provides fresh, reconciled offline evidence and a new attempt
    ID. Only explicitly tagged callbacks can establish AV start on that attempt.
    """

    def __init__(self, previous):
        self._previous = previous
        self._lock = Lock()
        self._offered = False
        self._pending = None
        self._current = None

    @property
    def current(self):
        """Callback target during dispatch, including after a lost acknowledgement."""
        return self._current

    def offer(self, candidate, prompt, recheck):
        with self._lock:
            if self._offered:
                return False
            self._offered = True
        previous = self._previous
        if type(previous) is not LocalSelection or not callable(recheck):
            return False
        identity = previous.offer_next(candidate, prompt, recheck=recheck)
        if identity is None:
            return False
        with self._lock:
            self._pending = (identity, recheck)
        return True

    def choose(self, attempt_id, candidates, picker):
        """Return an acknowledged selection only. Never replay an uncertain dispatch."""
        with self._lock:
            pending, self._pending = self._pending, None
        previous = self._previous
        if pending is None or type(attempt_id) is not int or attempt_id == previous._attempt_id:
            return None
        identity, recheck = pending
        try:
            selection = LocalSelection(previous._player, attempt_id, previous._generation,
                                       previous._cancelled, previous._current, confirmed=identity,
                                       candidates=candidates, clock=previous._clock)
        except ValueError:
            return None

        # Each synthetic file represents one episode. Reject a relabeled replay.
        if previous._selected._fixture in selection._files:
            return None

        def pick(labels):
            if not previous._eligible('ended'):
                return -1
            choice = picker(labels)
            if type(choice) is not int or not 0 <= choice < len(labels):
                return -1
            # The picker may pump an account change or a watched-status update.
            if (not previous._eligible('ended')
                    or next_identity(previous._identity, recheck(), previous._generation) != identity
                    or not previous._eligible('ended')):
                return -1
            self._current = selection
            return choice

        result = selection.choose(pick)
        if result == PlaybackResult.ACCEPTED:
            return selection
        if result != PlaybackResult.START_UNCERTAIN:
            self._current = None
        return None
