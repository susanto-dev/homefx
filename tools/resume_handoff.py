"""Correlate one synthetic R9 decision with the next independently measured sample."""
from threading import Lock

from tools.resume_prompt import ResumeView, _prompt_resume
from tools.viewing_evidence import ViewingEvidence
from resources.lib.playback_events import _seconds, MAX_SECONDS


def record_resume(session, selection, *, account, as_of, read, prompt):
    """Return the normal prompt result and, only on acceptance, a one-use verifier.

    The fixture must already have delivered AV start to ViewingEvidence. Supply
    the next recorded sample independently, then call observe instead of tagging
    that sample manually. A failed verification leaves a gap in the evidence.
    """
    recording = []
    decision = _prompt_resume(session, selection, account=account, as_of=as_of,
                              read=read, prompt=prompt, recording=recording)
    if decision[0] not in ('resume', 'beginning'):
        return decision, None
    sequence, view = recording[0]
    return decision, _Landing(selection, sequence, view, decision[1], read)


class _Landing:
    def __init__(self, selection, sequence, view, position, read):
        self._lock = Lock()
        self._pending = (selection, sequence + 1, view, position, read)

    def __reduce__(self):
        raise TypeError('noncopyable_resume_landing')

    def observe(self, evidence, at_ns):
        """Match the exact fixture offset. A resumed prefix earns no viewing time."""
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is None:
            return False
        selection, sequence, original, position, read = pending
        if (type(evidence) is not ViewingEvidence
                or evidence._session.current is not selection or selection._sequence != sequence):
            return False
        try:
            view = read()
            sample = selection.snapshot()
            if (type(view) is not ResumeView or type(view.account) is not str
                    or type(view.fixture) is not str or type(view.edition) is not str
                    or not _seconds(view.duration, MAX_SECONDS)
                    or view != original
                    or sample.duration != view.duration or sample.state != 'playing'
                    or sample.position != (0 if position is None else position)
                    or selection._sequence != sequence):
                return False
            event = 'sample' if position is None else 'seek'
            return evidence.observe(selection, event, at_ns) and selection._sequence == sequence
        except Exception:  # Fixture failures must not expose file or account data.
            return False
