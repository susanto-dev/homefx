"""Rehearse attribution with a recording-only player and synthetic dispatch tags.

Kodi callback names don't include these tags. Only a harness that independently
knows the emitting dispatch can supply one. Matching files are never evidence
of which dispatch emitted a notification.
"""
from inspect import getattr_static
from threading import Lock
from typing import NamedTuple
from weakref import WeakKeyDictionary, ref

from tools.list_origin import _GuardedOrigin
from tools.native_capture import CapturedCallbacks
from tools.native_controls import PlaybackControls
from tools.native_playback import EventError, EventResult, LocalSelection
from tools.native_sampling import PositionSampler
from tools.native_session import RecordingSession
from tools.resume_handoff import record_resume
from tools.viewing_evidence import ViewingEvidence


class _Origin:
    """Opaque identity retained by the harness while events may still arrive."""

    __slots__ = ('__weakref__',)


class _Dispatch(NamedTuple):
    callbacks: CapturedCallbacks
    sampler: PositionSampler
    selection: LocalSelection
    controls: PlaybackControls
    tracks: tuple | None
    resume_account: str | None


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
                 read_tracks=None, record_track=None, resume_account=None):
        if not all(callable(reader) for reader in (record, playing_file, position, duration)):
            raise ValueError('recording_fixture_required')
        if ((read_tracks is not None or record_track is not None)
                and not (callable(read_tracks) and callable(record_track))):
            raise ValueError('paired_track_fixtures_required')
        self._lock = Lock()
        self._resume_lock = Lock()
        self._resume_account = resume_account
        self._landing = None
        self._last = None
        self._origins = WeakKeyDictionary()

        # Bind the call targets and profile before a picker can change adapter fields.
        dispatch = self._dispatch

        def play(*, item):
            return dispatch(record, tracks, resume_account, item=item)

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

    @property
    def session(self):
        return self._session

    def __reduce__(self):
        raise TypeError('noncopyable_recording_adapter')

    def _dispatch(self, record, tracks, resume_account, *, item):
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
            self._last = ref(callbacks)
            self._origins[origin] = _Dispatch(callbacks, PositionSampler(callbacks), selection,
                                              controls, tracks, resume_account)
        return record(item, origin)

    def _resolve(self, origins):
        # A missing tag, multiple possible sources (even duplicates), or a
        # tag issued by another recorder cannot identify one dispatch.
        if type(origins) is tuple and len(origins) == 1 and type(origins[0]) is _Origin:
            with self._lock:
                return self._origins.get(origins[0])
        return None

    def capture(self, name, *, origins=()):
        """Capture now, returning a one-shot delivery for the original attempt."""
        dispatch = self._resolve(origins)
        if dispatch is None:
            return lambda: EventResult.INVALID
        return dispatch.callbacks.callback(name)

    def sample(self, *, origins=()):
        """Read both timer values only for the tagged, still attached dispatch."""
        dispatch = self._resolve(origins)
        if dispatch is None:
            return EventResult.INVALID
        return dispatch.sampler.sample()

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
            evidence = ViewingEvidence(self.session)
            accepted = False

            def current(sequence):
                return (self._attached(dispatch) and self.session._origin is origin
                        and self._player is selection._player
                        and type(self._resume_account) is str and self._resume_account == account
                        and dispatch.callbacks.sequence == sequence and not dispatch.callbacks.terminal_captured
                        and (accepted or not selection._resume_closed))

            def visible(sequence):
                if not current(sequence):
                    return False
                check = selection._file_and_owner_active
                if isinstance(origin, _GuardedOrigin):
                    return origin.valid(final_check=check) and current(sequence)
                return (origin is None or origin.valid()) and check() and current(sequence)

            def fresh():
                sequence = 2 if accepted else 1
                if not visible(sequence):
                    return None
                view = read()
                return view if visible(sequence) else None

            def guarded_prompt(*args):
                return prompt(*args) if visible(1) else None

            if not current(1) or not evidence.observe(selection, 'start', started_ns):
                return stale
            decision, landing = record_resume(self.session, selection, account=account, as_of=as_of,
                                              read=fresh, prompt=guarded_prompt)
            accepted = landing is not None
            if not visible(1):
                return stale
            if accepted:
                with self._lock:
                    if not current(1):
                        return stale
                    self._landing = dispatch, evidence, landing, visible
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
            _, evidence, landing, visible = self._landing
            self._landing = None
        try:
            return (visible(1) and dispatch.sampler.sample() == EventResult.ACCEPTED
                    and visible(2) and landing.observe(evidence, at_ns) and visible(2))
        except EventError:
            return False

    def search_subtitles(self, open_dialog, *, requested, origins=()):
        """A viewer request belongs to the dispatch that opened the controls."""
        return self._manual(open_dialog, requested, origins, track=False)

    def select_subtitle(self, picker, *, requested, preferred=None, origins=()):
        """Record one explicit embedded index and its tag. Never fall back to search."""
        return self._manual(picker, requested, origins, track=True, preferred=preferred)

    def _manual(self, dialog, requested, origins, *, track, preferred=None):
        if requested is not True:
            return 'ignored'
        dispatch = self._resolve(origins)
        if dispatch is None or not self._attached(dispatch):
            return 'stale'
        origin = self.session._origin
        player, tracks = self._player, dispatch.tracks
        if track and tracks is None:
            return 'unavailable'
        vetoed = False
        issued = []

        def current():
            return (self._attached(dispatch) and self.session._origin is origin
                    and not dispatch.callbacks.terminal_captured
                    and (not track or self._player is dispatch.selection._player is player
                         and getattr_static(player, 'getAvailableSubtitleStreams', None) is tracks[0]
                         and getattr_static(player, 'setSubtitleStream', None) is _SET_TRACK))

        def authorized():
            if not current():
                return False
            check = dispatch.selection._subtitle_active
            if isinstance(origin, _GuardedOrigin):
                # Interactive view checks may change profile. The owner
                # check may itself withdraw the saved row.
                return origin.valid(final_check=check) and current()
            return (origin is None or origin.valid()) and check() and current()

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
        if track:
            def prepare(choice):
                # Arm only after the final stream comparison. No picker,
                # stream reader or owner probe may consume this call.
                def accept(index):
                    nonlocal vetoed
                    if (issued or type(index) is not int or index != choice or not current()
                            or not dispatch.callbacks._record_track(issued, index)):
                        vetoed = True
                        raise ValueError('stale_track')
                    return tracks[1](issued[0], origins[0])

                if player._accept is not None or not current():
                    return False
                player._accept = accept
                return True

            try:
                outcome = dispatch.controls.select_subtitle(
                    guarded_dialog, requested=True, preferred=preferred, guard=authorized, prepare=prepare)
            finally:
                player._accept = None
        else:
            outcome = dispatch.controls.search_subtitles(guarded_dialog, requested=True)
        if vetoed or not authorized():
            return 'uncertain' if issued else 'stale'
        return outcome

    def return_index(self, source_ref, result, *, origins=()):
        """Consume the saved return only after delivery of this tag's terminal event."""
        dispatch = self._resolve(origins)
        if dispatch is None or not dispatch.callbacks.terminal_accepted or not self._attached(dispatch):
            return None
        index = self.session.return_index(dispatch.selection, source_ref, result)
        return index if index is not None and self._attached(dispatch) else None
