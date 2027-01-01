"""Bind simulated notifications to one recording attempt at capture time."""
from dataclasses import dataclass
from threading import Lock
from typing import NamedTuple

from tools.native_callbacks import NativeCallbacks, _EVENTS
from tools.native_playback import EventResult, LocalSelection, PlaybackEvents
from resources.lib.playback_events import MAX_ID, _integer


class _TimedTransition(NamedTuple):
    event: str
    at_ns: int
    accepted: int
    settled: int


class RecordingStatus(NamedTuple):
    """Delivery evidence from one capture handle, independent of player state."""

    startup: str
    terminal: str


@dataclass(slots=True)
class _Delivery:
    captured: bool = False
    pending: int = 0
    accepted: bool = False

    def label(self):
        # Late or duplicate callbacks cannot undo a confirmed observation.
        if self.accepted:
            return 'accepted'
        if self.pending:
            return 'pending'
        return 'unconfirmed' if self.captured else 'unseen'


@dataclass(slots=True)
class _Seek:
    delivered: bool = False


class CapturedCallbacks:
    """One handle per selection, supplied to the recorder for that dispatch.

    The caller keeps any delayed deliveries. No queue or lookup of the latest
    selection is involved. Real untagged Kodi notifications cannot use this
    as proof of which dispatch produced them.
    """

    def __init__(self, selection):
        if type(selection) is not LocalSelection:
            raise ValueError('invalid_capture_target')
        self._bind(selection, selection._attempt_id, selection._generation)

    def __reduce__(self):
        # A shallow copy would share the lock but fork the sequence counter
        # and retirement flags, losing real stops or reviving a closed handle.
        raise TypeError('noncopyable_capture')

    @classmethod
    def for_dispatch(cls, observer, attempt_id, generation):
        """Bind once at direct recorder dispatch, before any events arrive."""
        if (type(observer) is not PlaybackEvents or not _integer(attempt_id, 1)
                or not _integer(generation) or observer._attempt != attempt_id
                or observer._generation != generation):
            raise ValueError('invalid_capture_target')
        capture = cls.__new__(cls)
        capture._bind(observer, attempt_id, generation)
        return capture

    def _bind(self, target, attempt_id, generation):
        # A second sequence counter could discard a real stop or revive a
        # retired dispatch. Keep the claim on the target even after close.
        # A probe can reenter during observation, so never wait for its lock.
        if not target._lock.acquire(blocking=False):
            raise ValueError('invalid_capture_target')
        try:
            # Local callbacks can arrive synchronously inside play(). A handle
            # bound after dispatch could reuse an already accepted sequence.
            if (getattr(target, '_capture_bound', False)
                    or type(target) is PlaybackEvents and target._state != 'waiting'
                    or type(target) is LocalSelection and target._selected is not None and target._selected._issued):
                raise ValueError('invalid_capture_target')
            target._capture_bound = True
        finally:
            target._lock.release()
        self._selection = target if type(target) is LocalSelection else None
        # Keep the original weak session reference. A timer can be set up
        # after a player replacement, even for a replay of the same file.
        if self._selection is not None:
            self._timer_binding = (target, *target._recording)
        self._bridge = NativeCallbacks(target)
        self._attempt, self._generation = attempt_id, generation
        # LocalSelection also accepts explicitly tagged observations. Share
        # its lock and sequence so the next capture follows both input paths.
        if self._selection is None:
            self._lock = Lock()
            self._sequence = 0
        else:
            self._lock = self._selection._lock
        self._closed = False
        self._transition = None
        self._seek_captured = False
        self._startup = _Delivery()
        self._terminal = _Delivery()

    def status(self):
        """Read both outcomes atomically without polling or consuming events.

        Pending includes captures the caller never delivers. Unconfirmed means
        all captured deliveries returned without acceptance or raised.
        """
        with self._lock:
            return RecordingStatus(self._startup.label(), self._terminal.label())

    @property
    def _counter(self):
        return self._selection if self._selection is not None else self

    @property
    def sequence(self):
        with self._lock:
            return self._counter._sequence

    def _accepted_sequence(self):
        selected = self._selection._selected if self._selection is not None else None
        return selected._events._sequence if selected is not None else None

    @property
    def _settled_sequence(self):
        """Timer barrier only. Never advance the accepted observer sequence."""
        with self._lock:
            accepted = self._accepted_sequence()
            transition = self._transition
            if transition is not None and transition.accepted == accepted:
                return transition.settled
            return accepted

    @property
    def terminal_captured(self):
        with self._lock:
            return self._terminal.captured

    @property
    def terminal_accepted(self):
        """Remember a proven finish even if a later account change hides the snapshot."""
        with self._lock:
            return self._terminal.accepted

    def _record_fixture(self, items, item):
        return self._record(items, item, 'waiting')

    def _record_subtitle(self, requests, value):
        """Reserve a track index or visibility choice on the active local recording."""
        return self._selection is not None and self._record(requests, value, 'playing', 'paused')

    def _record(self, items, item, *states):
        """Serialize one in-memory append with capture. Never run a probe under this lock."""
        if type(items) is not list or not self._lock.acquire(blocking=False):
            return False
        try:
            if self._closed or self._terminal.captured:
                return False
            if self._selection is not None and (not self._selection._check_recording()
                                                or not self._selection._selected._still_observed(*states)):
                return False
            items.append(item)
            return True
        finally:
            self._lock.release()

    def close_if_unused(self):
        """Retire a rejected dispatch only if no notification is in flight or delivered."""
        with self._lock:
            if self._counter._sequence:
                return False
            self._closed = True
            return True

    def _capture_seek(self, *, hint=False):
        # A seek has no measured position. Reserve the next timer pair at
        # capture, even if delivery is delayed or the viewer scrubs again.
        marker = _Seek()
        selection = self._selection
        if selection is None:
            return lambda: EventResult.INVALID

        def eligible():
            # The capture handle shares the selection lock. A queued AV
            # start establishes ordering only. The sampler still requires
            # a delivered start before reading the recorder.
            if self._closed or selection._selected is None:
                return False
            state = selection._selected._events._state
            return (not selection._terminal_captured and not selection._finished
                    and (state in ('playing', 'paused') or state == 'waiting' and self._startup.pending > 0)
                    and selection._check_recording())

        with selection._lock:
            # A snapshot's owner probe can capture a seek while holding
            # the observer lock. Record the interruption without polling it.
            # A polling hint cannot acknowledge or supersede a queued
            # notification. Check under the same lock as marker replacement.
            pending = selection._pending_seek
            if (hint and pending is not None and not pending.delivered) or not eligible():
                return lambda: EventResult.STALE
            self._seek_captured = True
            selection._resume_closed = True
            selection._pending_seek = marker

        def deliver():
            with selection._lock:
                if marker.delivered or selection._pending_seek is not marker or not eligible():
                    return EventResult.STALE
                marker.delivered = True
                return EventResult.ACCEPTED

        return deliver

    def _accept_timer(self, marker, *, sequence=None):
        """Only the sampler that saw this exact interruption can clear it."""
        with self._lock:
            selection = self._selection
            if selection._pending_seek is not marker:
                return False
            if sequence is not None:
                if selection._sequence != sequence or selection._pending_timer != sequence:
                    return False
                selection._pending_timer = 0
            selection._pending_seek = None
            return True

    def callback(self, name, *, at_ns=None):
        if type(name) is not str or name not in _EVENTS:
            return lambda: EventResult.INVALID
        return self._capture(_EVENTS[name], self._bridge.callback, name, at_ns=at_ns)

    def sample(self, position, duration=None, *, expected_sequence=None):
        if not PlaybackEvents._sample(position, duration):
            return lambda: EventResult.INVALID
        return self._capture('sample', self._bridge.sample, position, duration,
                             expected_sequence=expected_sequence)

    def _capture(self, event, forward, *args, expected_sequence=None, at_ns=None):
        selection = self._selection
        counter = self._counter
        with self._lock:
            # A simultaneous notification must not be overtaken by a pair of
            # timer reads started before it. Check and allocate under one lock.
            if expected_sequence is not None and (
                    not _integer(expected_sequence) or expected_sequence != counter._sequence):
                return lambda: EventResult.STALE
            if self._closed:
                return lambda: EventResult.STALE
            if selection is not None and (selection._selected is None or not selection._selected._issued):
                return lambda: EventResult.STALE
            if counter._sequence >= MAX_ID:
                return lambda: EventResult.INVALID
            # A queued notification can veto a control even if delivery
            # later returns BUSY or STALE. Only delivery can finish a play.
            delivery = None
            if event in {'stopped', 'ended', 'error'}:
                delivery = self._terminal
            elif event == 'av_started':
                delivery = self._startup
            if delivery is not None:
                delivery.captured = True
                delivery.pending += 1
            if selection is not None and event != 'av_started':
                # A reading during a seek may still describe the old position.
                # Reject at capture so delayed delivery cannot revive it.
                if event == 'sample' and selection._seeking:
                    return lambda: EventResult.STALE
                selection._resume_closed = True
                if self._terminal.captured:
                    selection._terminal_captured = True
            # The original player could be restored before delivery. Retire
            # the evidence now, but preserve sequencing and tagged cleanup.
            if selection is not None and not selection._finished:
                selection._check_recording()
            counter._sequence += 1
            sequence = counter._sequence
        attempt, generation = self._attempt, self._generation

        def deliver():
            nonlocal forward
            with self._lock:
                send, forward = forward, None
            if send is None:
                return EventResult.STALE
            # Consume before calling the observer, even when it reports BUSY.
            result = None
            try:
                result = send(*args, attempt_id=attempt, generation=generation, sequence=sequence)
                return result
            finally:
                timed = (selection is not None and _integer(at_ns)
                         and event in ('av_started', 'paused', 'resumed'))
                if delivery is not None or timed:
                    with self._lock:
                        if delivery is not None:
                            delivery.pending -= 1
                            if result == EventResult.ACCEPTED:
                                delivery.accepted = True
                        if timed:
                            self._settle(event, at_ns, sequence, result)

        return deliver

    def _settle(self, event, at_ns, sequence, result):
        # A delivered duplicate is no longer pending. Only match consecutive
        # copies with the original timestamp. Never skip a busy, missing,
        # reordered or different notification to reach another timer read.
        accepted = self._accepted_sequence()
        previous = self._transition
        if result == EventResult.ACCEPTED and sequence == accepted:
            self._transition = _TimedTransition(event, at_ns, accepted, sequence)
        elif (result == EventResult.INVALID and previous is not None
              and previous.accepted == accepted and previous.settled + 1 == sequence
              and previous.event == event and previous.at_ns == at_ns):
            self._transition = previous._replace(settled=sequence)
