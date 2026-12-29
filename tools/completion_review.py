"""R8B offline decision for a single owner's synthetic recording observations."""
from threading import Lock

from tools.session_reporting import SessionReporting


class CompletionReview:
    """Use instead of a separate SessionReporting instance, after event delivery.

    The trusted fixture must independently attest playback through the observed
    position (excluding skipped time), and freshness against manual corrections.
    Both probes and the simulated Trakt response receive a title copy, generation,
    attempt ID and immutable observation. No probe performs I/O or updates history.
    """

    def __init__(self, session, *, exclusive, played_through, unmodified, outcome):
        self._reporter = SessionReporting(session, exclusive, self._capture)
        self._played = played_through
        self._unmodified = unmodified
        self._outcome = outcome
        self._busy = Lock()
        self._sample = None

    def __reduce__(self):
        raise TypeError('noncopyable_completion_review')

    def _capture(self, title, generation, attempt, sample):
        self._sample = sample
        return True

    def report(self, selection):
        """Rehearse a Trakt stop decision once after a recorded AV start.

        'watched' and 'resume' describe fixture outcomes only. A missing or
        ambiguous answer requires reconciliation, never an automatic retry.
        """
        if not self._busy.acquire(blocking=False):
            return 'busy'
        try:
            status = self._reporter.report(selection)
            if status != 'recorded':
                return status
            sample = self._sample
            if sample.state not in ('ended', 'stopped'):
                return 'recorded'
            if sample.progress is None or sample.progress <= 0 or selection._playing_file is None:
                return 'unverified'

            def probe(callback):
                return callback(dict(selection._identity), selection._generation,
                                selection._attempt_id, sample)

            def eligible():
                return (probe(self._unmodified) is True and self._reporter._owned(selection)
                        and selection._verified_observation(sample.state)
                        and selection._sequence == selection._selected._events._sequence)

            try:
                if probe(self._played) is not True or not eligible():
                    return 'unverified'
                action = probe(self._outcome)
                if not eligible():
                    return 'unverified'
            except Exception:
                return 'pending'
            # No percentage comparison. Only the injected service response
            # can distinguish a scrobble from a saved pause near the boundary.
            if type(action) is str:
                if action == 'scrobble':
                    return 'watched'
                if action == 'pause':
                    return 'resume'
            return 'pending'
        finally:
            self._sample = None
            self._busy.release()
