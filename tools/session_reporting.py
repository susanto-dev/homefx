"""Single-owner playback reporting rehearsal. No transport or watched policy."""
from threading import Lock

from tools.native_session import RecordingSession
from tools.reporting_restart import ReportingRestart
from tools.native_playback import EventError


class SessionReporting:
    """Call after delivery with the original selection, never a lookup by title.

    One harness owns the recorder. The injected exclusive probe confirms no
    other reporter is active. The sink records synthetic observations only.
    An unacknowledged observation suspends this session until manual review.
    """

    def __init__(self, session, exclusive, record, *, restart=None):
        if restart is not None and type(restart) is not ReportingRestart:
            raise ValueError('invalid_reporting_checkpoint')
        self._restart = restart
        if type(session) is not RecordingSession or not callable(exclusive) or not callable(record):
            raise ValueError('invalid_reporter')
        self._session, self._exclusive, self._record = session, exclusive, record
        self._busy = Lock()
        self._last = self._state = None
        self._pending = False
        with session._lock:
            if getattr(session, '_reporter_bound', False):
                raise ValueError('reporter_already_bound')
            session._reporter_bound = True

    def __reduce__(self):
        raise TypeError('noncopyable_reporter')

    def _attached(self, selection):
        # A stopped player need not expose a file. Its original reader and
        # recorder must still belong to this attempt, including during ack.
        return self._session.current is selection and selection._check_recording()

    def _owned(self, selection):
        try:
            return (self._exclusive() is True and selection._control_owner()
                    and self._attached(selection))
        except Exception:
            return False

    def report(self, selection):
        if not self._busy.acquire(blocking=False):
            return 'busy'
        try:
            if self._pending:
                return 'pending'
            if selection is None or self._session.current is not selection or not selection._dispatched:
                return 'stale'
            sequence = selection._sequence
            try:
                sample = selection.snapshot()
            except EventError:
                return 'unavailable'
            state = sample.state
            if state not in ('playing', 'paused', 'ended', 'stopped'):
                return 'ignored'
            # Kodi can stop before AV start. Require a recorded start, including
            # on a fresh dispatch of the exact same movie.
            if selection is not self._last and state != 'playing':
                return 'ignored'
            if selection is self._last and state == self._state:
                return 'duplicate'
            def current_sample():
                return sequence == selection._sequence == selection._selected._events._sequence

            # A queued transition may temporarily hide the playing file.
            # Probing it now would permanently invalidate the recording.
            if state in ('playing', 'paused') and (
                    not current_sample() or not selection._file_and_owner_active()):
                return 'stale'

            def ready():
                if (not self._owned(selection) or not current_sample()
                        or not selection._verified_observation(state)):
                    return False
                # Exclusivity checks can switch files without delivering a stop.
                # Terminal reports no longer have a playing file to inspect.
                if state in ('playing', 'paused') and not selection._file_and_owner_active():
                    return False
                # Captured callbacks can supersede this snapshot inside a probe.
                if not current_sample():
                    return False
                if state in ('playing', 'paused') and selection._terminal_captured:
                    return False
                if state in ('ended', 'stopped') and not selection._finished:
                    return False
                return True

            def record():
                return self._record(dict(selection._identity), selection._generation,
                                    selection._attempt_id, sample)

            if not ready():
                return 'stale'
            self._pending = True
            try:
                if self._restart is None:
                    if record() is not True or not self._owned(selection):
                        return 'pending'
                else:
                    result = self._restart._deliver(selection._generation, ready, record,
                                                    lambda: self._owned(selection))
                    if result != 'recorded':
                        self._pending = result != 'stale'
                        return result
            except Exception:
                return 'pending'
            self._last, self._state = selection, state
            self._pending = False
            return 'recorded'
        finally:
            self._busy.release()
