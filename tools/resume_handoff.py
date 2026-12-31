"""Correlate one synthetic R9 decision with the next independently measured sample."""
from threading import Lock

from tools.resume_choice import Activity, recommend
from tools.resume_prompt import _prompt_resume, _recordable_view
from tools.viewing_evidence import ViewingEvidence


def record_resume(session, selection, *, account, as_of, read, prompt):
    """Return the normal prompt result and, only on acceptance, a one-use verifier.

    The fixture must already have delivered AV start to ViewingEvidence. Supply
    the next recorded sample independently, then call observe instead of tagging
    that sample manually. A failed verification leaves a gap in the evidence.
    """
    return _record_resume(session, selection, account=account, as_of=as_of, read=read, prompt=prompt)


def _record_resume(session, selection, *, account, as_of, read, prompt, restart_read=None):
    recording = []
    decision = _prompt_resume(session, selection, account=account, as_of=as_of,
                              read=read, prompt=prompt, recording=recording, restart_read=restart_read)
    if decision[0] not in ('resume', 'beginning'):
        return decision, None
    sequence, snapshot = recording[0]
    return decision, _Landing(selection, sequence, snapshot, decision[1], read, as_of, restart_read)


class _Landing:
    def __init__(self, selection, sequence, snapshot, position, read, as_of, restart_read):
        self._lock = Lock()
        self._pending = (selection, sequence + 1, snapshot, position, read, as_of, restart_read)

    def __reduce__(self):
        raise TypeError('noncopyable_resume_landing')

    def observe(self, evidence, at_ns):
        """Match the exact fixture offset. A resumed prefix earns no viewing time."""
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is None:
            return False
        selection, sequence, (original, local, choice), position, read, as_of, restart_read = pending
        if (type(evidence) is not ViewingEvidence
                or evidence._session.current is not selection or selection._sequence != sequence):
            return False
        try:
            # Capture increments the counter before delivery. Require the
            # expected measurement on the original recorder before reopening
            # private activity. Either local probe can pump another callback.
            sample = selection.snapshot()
            if (selection._selected._events._sequence != sequence or sample.state != 'playing'
                    or sample.duration != original.duration or sample.position != (0 if position is None else position)
                    or not selection._file_and_owner_active() or selection._sequence != sequence):
                return False
            view = read()
            # Equality alone accepts e.g. verified=1 and a non-UTC clock
            # representing the same instant. Revalidate before comparing.
            if not _recordable_view(view):
                return False
            if restart_read is not None:
                observed = restart_read()
                if type(observed) is not Activity or observed != local:
                    return False
                local = observed
            fresh = recommend(selection._identity, original.account, selection._generation,
                              view.edition, view.duration, as_of=as_of, local=local, trakt=view.trakt, review=True,
                              trakt_completion=view.trakt_completion)
            if fresh != choice or view != original or selection._sequence != sequence:
                return False
            event = 'sample' if position is None else 'seek'
            return evidence.observe(selection, event, at_ns) and selection._sequence == sequence
        except Exception:  # Fixture failures must not expose file or account data.
            return False
