"""Offline played-through evidence for CompletionReview. No player or network."""
from threading import Lock

from tools.native_session import RecordingSession
from tools.native_playback import EventError
from resources.lib.playback_events import Observation, _integer


class ViewingEvidence:
    """Track a contiguous prefix for one recording session, without a history log.

    The trusted fixture calls observe after every accepted nonterminal event.
    It tags each seek landing separately and supplies monotonic capture times
    in nanoseconds. Only uninterrupted normal-speed playback earns credit.
    A resumed file must independently establish coverage from zero. No prior
    account progress, terminal event or wall time alone establishes viewing.
    Pass the instance as CompletionReview's played_through callback.
    A recorder may require additional terminal attribution with a local,
    read-only terminal_guard(selection). Run it outside the evidence lock.
    """

    def __init__(self, session, *, terminal_guard=None):
        if type(session) is not RecordingSession:
            raise ValueError('invalid_session')
        if terminal_guard is not None and not callable(terminal_guard):
            raise ValueError('invalid_terminal_guard')
        self._session = session
        self._terminal_guard = terminal_guard
        self._lock = Lock()
        self._selection = None
        self._valid = False

    def __reduce__(self):
        raise TypeError('noncopyable_evidence')

    def observe(self, selection, event, at_ns):
        """Consume start, sample, seek, pause or resume in delivery order."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if selection is None or self._session.current is not selection:
                return False
            valid, self._valid = self._valid, False
            if type(event) is not str or not _integer(at_ns):
                return False
            sequence = selection._sequence
            try:
                sample = selection.snapshot()
                # A queued transition can temporarily hide the file. Lose
                # coverage for the gap without retiring the recorder.
                if (selection._playing_file is None or not selection._dispatched
                        or sample.state not in ('playing', 'paused')
                        or sequence != selection._sequence or sequence != selection._selected._events._sequence
                        or not selection._file_and_owner_active()):
                    return False
            except EventError:
                return False
            if (selection is not self._session.current or sequence != selection._sequence
                    or sequence != selection._selected._events._sequence):
                return False
            if event == 'start':
                if selection is self._selection or sequence != 1 or sample.state != 'playing':
                    return False
                self._selection = selection
                self._covered = 0
            elif (selection is not self._selection or not valid
                  or sequence != self._sequence + 1 or at_ns < self._at
                  or not self._advance(event, sample, at_ns)):
                return False
            self._sequence, self._at, self._last = sequence, at_ns, sample
            self._valid = True
            return True
        finally:
            self._lock.release()

    def _advance(self, event, sample, at_ns):
        last = self._last
        if event in ('pause', 'resume'):
            # A pause can arrive before the first timer reading. Neither
            # transition establishes position, duration or played time.
            transition = ('playing', 'paused') if event == 'pause' else ('paused', 'playing')
            return ((last.state, sample.state) == transition and sample.position == last.position
                    and sample.duration == last.duration)
        if sample.state != last.state:
            return False
        if last.duration is None and event == 'sample':
            # An initial zero poll may precede duration discovery. Keep
            # checking sequence and clock, but credit nothing until a new
            # zero sample with known duration anchors the first interval.
            return sample.position == 0
        if sample.duration is None or last.duration is not None and sample.duration != last.duration:
            return False
        if event == 'seek':
            return True
        if event != 'sample':
            return False
        if last.position is None:
            return sample.position == 0
        elapsed = (at_ns - self._at) / 1_000_000_000 if last.state == 'playing' else 0
        if not last.position <= sample.position <= last.position + elapsed:
            return False
        # Rewatching a section never earns credit twice. A forward seek
        # leaves a gap until continuous viewing reaches that section again.
        if last.position <= self._covered:
            self._covered = max(self._covered, sample.position)
        return True

    def __call__(self, title, generation, attempt, sample):
        """Only the very next correlated terminal event can use the prefix."""
        selection = self._selection
        if selection is None or self._terminal_guard is not None and self._terminal_guard(selection) is not True:
            return False
        if not self._lock.acquire(blocking=False):
            return False
        try:
            return (self._valid and selection is self._selection is self._session.current
                    and title == selection._identity and generation == selection._generation
                    and attempt == selection._attempt_id and selection._finished
                    and type(sample) is Observation and sample.state in ('ended', 'stopped')
                    and selection._check_recording() and selection._verified_observation(sample.state)
                    and selection._sequence == self._sequence + 1 == selection._selected._events._sequence
                    and sample.duration is not None and sample.duration == self._last.duration
                    and sample.position == self._last.position and 0 < sample.position <= self._covered)
        finally:
            self._lock.release()
