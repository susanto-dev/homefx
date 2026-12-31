"""R8B offline decision for a single owner's synthetic recording observations."""
from threading import Lock
from types import MethodType

from tools.reporting_restart import ReportingRestart
from tools.session_reporting import SessionReporting
from tools.viewing_evidence import ViewingEvidence


class CompletionReview:
    """Use instead of a separate SessionReporting instance, after event delivery.

    The trusted fixture must independently attest playback through the observed
    position (excluding skipped time), and freshness against manual corrections.
    Both probes and the simulated Trakt response receive a title copy, generation,
    attempt ID and immutable observation. No probe performs I/O or updates history.
    """

    def __init__(self, session, *, exclusive, played_through, unmodified, outcome, restart=None,
                 before_submit=None):
        if restart is not None and type(restart) is not ReportingRestart:
            raise ValueError('invalid_reporting_checkpoint')
        # _capture is purely local. Reserve the checkpoint around the actual
        # synthetic stop submission, never around the observation copy.
        self._restart = restart
        self._reporter = SessionReporting(session, exclusive, self._capture)
        self._played = played_through
        self._unmodified = unmodified
        self._outcome = outcome
        self._before_submit = before_submit
        self._busy = Lock()
        self._sample = None

    def __reduce__(self):
        raise TypeError('noncopyable_completion_review')

    def _capture(self, title, generation, attempt, sample):
        self._sample = sample
        return True

    def report(self, selection, *, revision=None):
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

            def current():
                return (self._reporter._attached(selection) and selection._verified_observation(sample.state)
                        and selection._sequence == selection._selected._events._sequence)

            def eligible():
                return (probe(self._unmodified) is True and self._reporter._owned(selection)
                        and probe(self._unmodified) is True and current())

            def ready():
                # A final view check can capture a delayed notification or
                # fail. Veto before the sink so an unsent reservation can clear.
                try:
                    return eligible() and (self._before_submit is None
                                           or probe(self._before_submit) is True and current())
                except Exception:
                    return False

            try:
                # Attempt numbers, generations and measurements can coincide
                # across sessions. Never borrow another recorder's prefix.
                evidence = self._played.__self__ if type(self._played) is MethodType else self._played
                if isinstance(evidence, ViewingEvidence) and evidence._session is not self._reporter._session:
                    return 'unverified'
                check = eligible if self._restart is not None else ready
                if probe(self._played) is not True or not check():
                    return 'unverified'
            except Exception:
                return 'unverified'

            try:
                # Only an explicit simulated service decision acknowledges
                # the stop. Do not infer completion from a percentage.
                decision = 'pending'

                def submit():
                    nonlocal decision
                    action = probe(self._outcome)
                    if type(action) is str:
                        decision = {'scrobble': 'watched', 'pause': 'resume'}.get(action, 'pending')
                    return decision != 'pending'

                if self._restart is not None:
                    result = self._restart._deliver(selection._generation, ready, submit, eligible,
                                                    revision=revision)
                    if result != 'recorded':
                        return 'unverified' if result == 'stale' else 'pending'
                else:
                    submit()
                    if not eligible():
                        return 'unverified'
            except Exception:
                return 'pending'
            return decision
        finally:
            self._sample = None
            self._busy.release()
