"""Rehearse attribution with a recording-only player and synthetic dispatch tags.

Kodi callback names don't include these tags. Only a harness that independently
knows the emitting dispatch can supply one. Matching files are never evidence
of which dispatch emitted a notification.
"""
from dataclasses import dataclass
from inspect import getattr_static
from threading import Lock
from typing import Callable, NamedTuple
from weakref import WeakKeyDictionary, ref

from tools.native_capture import CapturedCallbacks
from tools.native_controls import PlaybackControls
from tools.native_playback import EventError, EventResult, LocalSelection, _integer
from tools.native_sampling import PositionSampler
from tools.native_session import RecordingSession
from tools.native_tracks import _valid_track_filter
from tools.resume_handoff import _record_resume
from tools.viewing_evidence import ViewingEvidence


class _Origin:
    """Opaque identity retained by the harness while events may still arrive."""

    __slots__ = ('__weakref__',)


@dataclass(slots=True)
class _WaitingPause:
    sequence: int
    through_ns: int


@dataclass(slots=True)
class _Coverage:
    started_ns: int | None = None
    paused_ns: int | None = None
    waiting: _WaitingPause | None = None
    observed: bool = False
    continuous: bool = False
    suspended: bool = False

    @property
    def eligible(self):
        # Resume can release its own hold, never reverse a failed callback
        # or timer pair that arrived while the decision was pending.
        return self.continuous and not self.suspended


class _Dispatch(NamedTuple):
    callbacks: CapturedCallbacks
    sampler: PositionSampler
    readers: tuple
    selection: LocalSelection
    controls: PlaybackControls
    tracks: tuple | None
    record_visibility: Callable | None
    resume_account: str | None
    coverage: _Coverage


class _Recorder:
    def __init__(self, dispatch, playing_file, position, duration):
        self.play = dispatch
        self.getPlayingFile = playing_file
        self.getTime = position
        self.getTotalTime = duration
        self._accept = None

    def setSubtitleStream(self, index):
        accept, self._accept = self._accept, None
        if accept is None:
            raise ValueError('unrequested_track')
        return accept(index)


_SET_TRACK = _Recorder.setSubtitleStream


class RecordingAdapter:
    """One session with fabricated file and timer readers, never a live player."""

    def __init__(self, generation, cancelled, current_generation, *, record, playing_file, position, duration,
                 read_tracks=None, record_track=None, record_visibility=None, resume_account=None):
        if not all(callable(reader) for reader in (record, playing_file, position, duration)):
            raise ValueError('recording_fixture_required')
        if ((read_tracks is not None or record_track is not None)
                and not (callable(read_tracks) and callable(record_track))):
            raise ValueError('paired_track_fixtures_required')
        if record_visibility is not None and not callable(record_visibility):
            raise ValueError('visibility_fixture_required')
        self._lock = Lock()
        self._resume_lock = Lock()
        self._resume_account = resume_account
        self._landing = None
        self._terminal = None
        self._last = None
        self._origins = WeakKeyDictionary()

        # Bind the call targets and profile before a picker can change adapter fields.
        dispatch = self._dispatch

        def play(*, item):
            return dispatch(record, tracks, record_visibility, resume_account, (position, duration), item=item)

        self._player = _Recorder(play, playing_file, position, duration)
        tracks = None
        if read_tracks is not None:
            # Keep fixture callables (including bound methods) behind one
            # stable, ordinary function for the native binding checks.
            def streams():
                return read_tracks()

            self._player.getAvailableSubtitleStreams = streams
            tracks = streams, record_track
        self._session = RecordingSession(self._player, generation, cancelled, current_generation,
                                         playing_file=playing_file)
        self._evidence = ViewingEvidence(self._session, terminal_guard=self._verified_terminal)

    @property
    def session(self):
        return self._session

    @property
    def evidence(self):
        """Pass directly to CompletionReview as played_through. Never observe twice."""
        return self._evidence

    def __reduce__(self):
        raise TypeError('noncopyable_recording_adapter')

    def _dispatch(self, record, tracks, record_visibility, resume_account, readers, *, item):
        # RecordingSession serializes choices through the entire player call.
        # Bind the independent tag here, before the recorder can synchronously
        # emit AV start or lose acknowledgement. Never bind on notification.
        with self._lock:
            callbacks = self.session.callbacks
            selection = callbacks._selection if callbacks is not None else None
            # A borrowed or reentered play method cannot mint a second tag
            # against the original recorder's pending or previous choice.
            if (selection is None or selection._player is not self._player
                    or selection._selected is None or not selection._selected._issued
                    or self._last is not None and self._last() is callbacks):
                raise ValueError('unbound_dispatch')
            controls = self.session.controls
            if type(controls) is not PlaybackControls or controls._selection is not selection:
                raise ValueError('unbound_controls')
            origin = _Origin()
            self._landing = None
            self._terminal = None
            self._last = ref(callbacks)
            # Timer observations stay hidden until the original reader pair
            # and event sequence have also survived the delivery probes.
            selection._pending_timer = 0
            self._origins[origin] = _Dispatch(callbacks, PositionSampler(callbacks), readers, selection,
                                              controls, tracks, record_visibility, resume_account, _Coverage())
        return record(item, origin)

    def _resolve(self, origins):
        # A missing tag, multiple possible sources (even duplicates), or a
        # tag issued by another recorder cannot identify one dispatch.
        if type(origins) is tuple and len(origins) == 1 and type(origins[0]) is _Origin:
            with self._lock:
                return self._origins.get(origins[0])
        return None

    def _same_profile(self, dispatch):
        account = dispatch.resume_account
        return (account is None and self._resume_account is None
                or type(account) is str and type(self._resume_account) is str and self._resume_account == account)

    def _verified_terminal(self, selection):
        dispatch = self._terminal
        return (dispatch is not None and dispatch.selection is selection and dispatch.coverage.eligible
                and self._same_profile(dispatch) and self._attached(dispatch))

    def _observe(self, dispatch, event, at_ns):
        coverage = dispatch.coverage
        if not (coverage.eligible and self._same_profile(dispatch)
                and (coverage.paused_ns is None or _integer(at_ns, coverage.paused_ns))
                and self.evidence.observe(dispatch.selection, event, at_ns) and self._same_profile(dispatch)):
            coverage.continuous = False
        elif event == 'resume':
            coverage.paused_ns = None
        elif event == 'pause' or coverage.paused_ns is not None:
            coverage.paused_ns = at_ns
        return coverage.eligible

    def _start(self, dispatch):
        coverage = dispatch.coverage
        if not coverage.observed and coverage.started_ns is not None:
            coverage.observed = self._observe(dispatch, 'start', coverage.started_ns)
        return coverage.observed

    def status(self, *, origins=()):
        """Report only the tagged dispatch's callback history, including after replay."""
        dispatch = self._resolve(origins)
        return dispatch.callbacks.status() if dispatch is not None else None

    def capture(self, name, *, origins=(), at_ns=None):
        """Supply monotonic capture times for AV start, pause and resume.

        Delivery still reports the callback result. Missing observations leave
        gaps in coverage. A terminal callback never supplies a timer reading.
        onPlayBackSeek marks an interruption only. The next timer pair
        supplies both the landing position and the observation timestamp.
        """
        dispatch = self._resolve(origins)
        if dispatch is None or type(name) is not str:
            return lambda: EventResult.INVALID
        if name == 'onPlayBackSeek':
            return dispatch.callbacks._capture_seek()
        event = {'onAVStarted': 'start', 'onPlayBackPaused': 'pause', 'onPlayBackResumed': 'resume'}.get(name)
        if event and at_ns is not None and not _integer(at_ns):
            # A malformed pause cannot disappear between valid timer pairs.
            if not dispatch.callbacks.terminal_captured:
                dispatch.coverage.continuous = False
            return lambda: EventResult.INVALID
        coverage = dispatch.coverage
        timed_pause = event == 'pause' and at_ns is not None and coverage.eligible
        before = dispatch.callbacks.sequence if timed_pause else None
        callback = dispatch.callbacks.callback(name, at_ns=at_ns)
        same_profile = self._same_profile(dispatch)
        waiting = None
        if (timed_pause and same_profile and dispatch.callbacks.sequence == before + 1
                and dispatch.selection._selected._events._sequence == before):
            waiting = coverage.waiting = _WaitingPause(before + 1, at_ns)

        def deliver():
            if waiting is not None:
                with self._lock:
                    if coverage.waiting is waiting:
                        coverage.waiting = None
            result = callback()
            if result != EventResult.ACCEPTED:
                return result
            if not same_profile or not self._same_profile(dispatch):
                coverage.continuous = False
            elif event == 'start':
                coverage.started_ns = at_ns
                coverage.continuous = True
                # The recorder may announce AV start inside play(). Queue
                # the original observation for acknowledgement so a pause
                # before the first timer cannot overtake it.
                if at_ns is not None:
                    selection = dispatch.selection
                    with selection._lock:
                        if not selection._dispatched:
                            selection._pending_start = lambda: self._start(dispatch)
                            return result
                    self._start(dispatch)
            elif event is None:
                self._terminal = dispatch
            else:
                observed = self._observe(dispatch, event, at_ns)
                if observed and waiting is not None:
                    # Observe the original capture time, but a later resume
                    # cannot precede a poll deferred behind this exact pause.
                    coverage.paused_ns = waiting.through_ns
            return result

        return deliver

    def sample(self, *, origins=(), at_ns=None, seek=False):
        """Read a timer pair. Use seek=True for landings without a tagged seek notification."""
        dispatch = self._resolve(origins)
        if dispatch is None:
            return EventResult.INVALID
        if dispatch.callbacks.terminal_captured:
            # A late poll cannot revise the last observation before the stop.
            return EventResult.STALE
        selection = dispatch.selection
        if seek is True:
            # An explicit scrub without a notification still interrupts the
            # previous position and any Resume choice, even if the timer
            # cannot run. Never acknowledge a queued callback on its behalf.
            deliver = dispatch.callbacks._capture_seek(hint=True)
            if deliver() != EventResult.ACCEPTED:
                return EventResult.STALE
        marker = selection._pending_seek
        if type(seek) is not bool or at_ns is not None and not _integer(at_ns):
            dispatch.coverage.continuous = False
            return EventResult.INVALID
        if marker is not None and not marker.delivered:
            return EventResult.STALE
        coverage = dispatch.coverage
        if at_ns is not None and coverage.eligible and self._same_profile(dispatch):
            self._start(dispatch)
        else:
            coverage.continuous = False
        # A single captured pause already precedes this poll. Keep it
        # pending, without reading either timer or assuming delivery.
        waiting = coverage.waiting
        if (waiting is not None and coverage.eligible and not seek and marker is None
                and selection._verified_observation('playing')
                and dispatch.callbacks.sequence == waiting.sequence == selection._selected._events._sequence + 1):
            with self._lock:
                if coverage.waiting is waiting and _integer(at_ns, waiting.through_ns):
                    waiting.through_ns = at_ns
                    return EventResult.STALE
        # A subtitle action owns the timer reservation. Between verified
        # pause and resume there is no playing interval to sample. Defer
        # only ordinary polls before any read, never a seek or failed pair.
        if (selection._subtitle_busy and coverage.eligible and coverage.paused_ns is not None
                and _integer(at_ns, coverage.paused_ns) and not seek and marker is None
                and selection._verified_observation('paused')
                and dispatch.callbacks.sequence == selection._selected._events._sequence):
            coverage.paused_ns = at_ns
            return EventResult.BUSY
        result = self._timer(dispatch, marker)
        if result == EventResult.ACCEPTED:
            seek = seek or marker is not None
            self._observe(dispatch, 'seek' if seek else 'sample', at_ns)
        else:
            # A failed timer pair cannot bridge two successful observations.
            coverage.continuous = False
        return result

    def _timer(self, dispatch, marker):
        """Commit one uninterrupted pair for either a regular poll or a resume landing."""
        callbacks = dispatch.callbacks
        sequence = callbacks.sequence
        position, duration = dispatch.readers
        player = dispatch.selection._player

        def bound():
            return (self._attached(dispatch) and self._same_profile(dispatch)
                    and self._player is player and dispatch.selection._pending_seek is marker
                    and getattr_static(player, 'getTime', None) is position
                    and getattr_static(player, 'getTotalTime', None) is duration)

        result = dispatch.sampler.sample(guard=bound)
        if result != EventResult.ACCEPTED:
            return result
        # The observer can pump another notification after the last read.
        # A rejected sample must never become a bookmark on the next stop.
        if (not bound() or not dispatch.selection._check_recording()
                or not callbacks._accept_timer(marker, sequence=sequence + 1)):
            return EventResult.STALE
        return EventResult.ACCEPTED

    def _attached(self, dispatch):
        session = self.session
        with session._lock:
            return (not session._choosing and session._current is dispatch.selection
                    and session._controls is dispatch.controls and session._callbacks is dispatch.callbacks
                    and dispatch.controls._selection is dispatch.callbacks._selection is dispatch.selection)

    def resume(self, *, started_ns, as_of, read, prompt, origins=()):
        """Record one explicit choice after tagged AV start. Never issue a seek.

        Use one adapter per profile and retain the preceding tag for a local
        stop. The fixture supplies AV start time and fresh ResumeView values.
        """
        return self._resume(started_ns, as_of, read, prompt, origins)

    def _resume(self, started_ns, as_of, read, prompt, origins, *,
                restart_read=None, restart_current=None, restart_verify=None, restart_reconcile=None):
        stale = ('stale', None)
        dispatch = self._resolve(origins)
        if (dispatch is None or type(dispatch.resume_account) is not str or not self._attached(dispatch)
                or not callable(read) or not callable(prompt)):
            return stale
        if not self._resume_lock.acquire(blocking=False):
            return 'busy', None
        try:
            selection = dispatch.selection
            account = dispatch.resume_account
            origin = self.session._origin
            coverage = dispatch.coverage
            accepted = withdrawn = False

            def current(sequence):
                return (not withdrawn and coverage.continuous and selection._pending_seek is None and self._attached(dispatch)
                        and self.session._origin is origin and self._player is selection._player
                        and type(self._resume_account) is str and self._resume_account == account
                        and dispatch.callbacks.sequence == sequence and not dispatch.callbacks.terminal_captured
                        and (accepted or not selection._resume_closed))

            def visible(sequence, *, verify=False, reconcile=False):
                if not current(sequence):
                    return False
                check = selection._file_and_owner_active
                allowed = check() if origin is None else origin.valid(final_check=check)
                # Only reopen a changed journal between user actions. Never
                # refresh evidence during a final check or a timer pair.
                if reconcile and restart_reconcile is not None:
                    return (allowed and current(sequence) and restart_reconcile(lambda: visible(sequence))
                            and current(sequence))
                if not (allowed and (restart_current is None or restart_current()) and current(sequence)):
                    return False
                # Compare the two independent snapshots after the last
                # interactive guard, before disclosure or restoring coverage.
                if verify and restart_verify is not None:
                    return restart_verify(lambda: visible(sequence)) and current(sequence)
                return True

            def fresh():
                sequence = 2 if accepted else 1
                if not visible(sequence, reconcile=not accepted):
                    return None
                view = read()
                return view if visible(sequence) else None

            def checkpoint():
                # Recheck the tagged file and view around the private read,
                # including when the independent landing is measured.
                sequence = 2 if accepted else 1
                if not visible(sequence):
                    return None
                activity = restart_read()
                return activity if visible(sequence) else None

            def guarded_prompt(*args):
                nonlocal withdrawn
                # Do not reopen private activity when the dialog validates
                # a missing answer after a late veto.
                withdrawn = not visible(1, verify=True)
                return None if withdrawn else prompt(*args)

            if not current(1) or not _integer(started_ns) or not coverage.eligible:
                return stale
            if coverage.started_ns is None:
                coverage.started_ns = started_ns
            if coverage.started_ns != started_ns or not self._start(dispatch):
                return stale
            # A pending or rejected choice must not be bypassed by an
            # ordinary timer sample, even one that happens to read zero.
            coverage.suspended = True
            decision, landing = _record_resume(self.session, selection, account=account, as_of=as_of,
                                               read=fresh, prompt=guarded_prompt,
                                               restart_read=checkpoint if restart_read is not None else None)
            accepted = landing is not None
            if not visible(1, verify=accepted or decision[0] == 'completed'):
                return stale
            if accepted:
                with self._lock:
                    if not current(1):
                        return stale
                    self._landing = dispatch, landing, visible
            elif decision[0] in ('empty', 'completed'):
                coverage.suspended = False
            return decision
        except EventError:
            return stale
        finally:
            self._resume_lock.release()

    def observe_landing(self, at_ns, *, origins=()):
        """Spend this tag's decision on one independent timer pair, even on mismatch."""
        dispatch = self._resolve(origins)
        with self._lock:
            if self._landing is None or self._landing[0] is not dispatch:
                return False
            _, landing, visible = self._landing
            self._landing = None
        try:
            if (visible(1, reconcile=True) and self._timer(dispatch, None) == EventResult.ACCEPTED
                    and visible(2) and landing.observe(self.evidence, at_ns) and visible(2, verify=True)):
                dispatch.coverage.suspended = False
                return dispatch.coverage.eligible
            return False
        except EventError:
            return False

    def search_subtitles(self, open_dialog, *, requested, origins=()):
        """A viewer request belongs to the dispatch that opened the controls."""
        return self._manual('search', open_dialog, requested, origins)

    def select_subtitle(self, picker, *, requested, preferred=None, origins=(), compact=False, language=None):
        """Compact pickers receive up to ten rows and a focus index per prompt.

        In compact mode, language narrows the menu to an exact two- or
        three-letter code. Preferred only hints at focus. Both modes
        require an explicit final choice. Never fall back to search.
        """
        if requested is True and not _valid_track_filter(compact, language):
            return 'invalid'
        return self._manual('track', picker, requested, origins, preferred=preferred,
                            compact=compact, language=language)

    def set_subtitle_visibility(self, visible, *, requested, origins=()):
        """Record show or hide for this tag without selecting a stream or opening search.

        A recorded request makes no claim about the presence or rendering of text.
        """
        return self._manual('visibility', None, requested, origins, visible=visible)

    def _manual(self, action, dialog, requested, origins, *, preferred=None, visible=None, compact=False,
                language=None):
        if requested is not True:
            return 'ignored'
        if action == 'visibility' and type(visible) is not bool:
            return 'invalid'
        dispatch = self._resolve(origins)
        if dispatch is None or not self._attached(dispatch):
            return 'stale'
        origin = self.session._origin
        player, tracks = self._player, dispatch.tracks
        track = action == 'track'
        vetoed = False
        issued = []

        def current():
            return (self._attached(dispatch) and self._same_profile(dispatch) and self.session._origin is origin
                    and self._player is dispatch.selection._player is player
                    and not dispatch.callbacks.terminal_captured
                    and (not track or tracks is None
                         or getattr_static(player, 'getAvailableSubtitleStreams', None) is tracks[0]
                         and getattr_static(player, 'setSubtitleStream', None) is _SET_TRACK))

        def authorized():
            if not current():
                return False
            check = dispatch.selection._subtitle_active
            # Interactive view checks may change profile. The recorder
            # check may itself withdraw the saved row or Continue feed.
            return (check() if origin is None else origin.valid(final_check=check)) and current()

        def guarded_dialog(*args):
            nonlocal vetoed
            if not authorized():
                vetoed = True
                return None
            return dialog(*args)

        if origin is not None and not origin.valid():
            return 'stale'
        if not current():
            return 'stale'
        if (track and tracks is None) or (action == 'visibility' and dispatch.record_visibility is None):
            # A manual request still closes startup on the active recording.
            # Use the same reservation without invoking a picker or setter.
            selection = dispatch.selection
            outcome = selection._manual_subtitles(True, selection._attempt_id, selection._generation,
                                                   lambda: 'unavailable')
        elif track:
            def prepare(choice):
                # Arm only after the final stream comparison. No picker,
                # stream reader or owner probe may consume this call.
                def accept(index):
                    nonlocal vetoed
                    if (issued or type(index) is not int or index != choice or not current()
                            or not dispatch.callbacks._record_subtitle(issued, index)):
                        vetoed = True
                        raise ValueError('stale_track')
                    return tracks[1](issued[0], origins[0])

                if player._accept is not None or not current():
                    return False
                player._accept = accept
                return True

            try:
                outcome = dispatch.controls.select_subtitle(
                    guarded_dialog, requested=True, preferred=preferred, guard=authorized,
                    prepare=prepare, compact=compact, language=language)
            finally:
                player._accept = None
        elif action == 'visibility':
            def change():
                # Reserve against terminal capture, then release the capture
                # lock before the recorder can deliver a synchronous stop.
                if not authorized() or not dispatch.callbacks._record_subtitle(issued, visible):
                    return 'stale'
                try:
                    result = dispatch.record_visibility(visible, origins[0])
                except Exception:
                    return 'uncertain'
                return 'recorded' if result is None else 'uncertain'

            selection = dispatch.selection
            outcome = selection._manual_subtitles(True, selection._attempt_id, selection._generation, change)
        else:
            outcome = dispatch.controls.search_subtitles(guarded_dialog, requested=True)
        if vetoed or not authorized():
            return 'uncertain' if issued else 'stale'
        return outcome

    def return_index(self, source_ref, result, *, origins=(), _continue_folder=False):
        """Consume the saved return only after delivery of this tag's terminal event."""
        dispatch = self._resolve(origins)
        if dispatch is None or not dispatch.callbacks.terminal_accepted or not self._attached(dispatch):
            return None
        target = self.session.return_index(dispatch.selection, source_ref, result, _continue_folder=_continue_folder)
        return target if target is not None and self._attached(dispatch) else None
