"""Rehearse attribution with a recording-only player and synthetic dispatch tags.

Kodi callback names don't include these tags. Only a harness that independently
knows the emitting dispatch can supply one. Matching files are never evidence
of which dispatch emitted a notification.
"""
from threading import Lock
from typing import NamedTuple
from weakref import WeakKeyDictionary, ref

from tools.list_origin import _GuardedOrigin
from tools.native_capture import CapturedCallbacks
from tools.native_controls import PlaybackControls
from tools.native_playback import EventResult, LocalSelection
from tools.native_sampling import PositionSampler
from tools.native_session import RecordingSession


class _Origin:
    """Opaque identity retained by the harness while events may still arrive."""

    __slots__ = ('__weakref__',)


class _Dispatch(NamedTuple):
    callbacks: CapturedCallbacks
    sampler: PositionSampler
    selection: LocalSelection
    controls: PlaybackControls


class _Recorder:
    def __init__(self, dispatch, playing_file, position, duration):
        self.play = dispatch
        self.getPlayingFile = playing_file
        self.getTime = position
        self.getTotalTime = duration


class RecordingAdapter:
    """One session with fabricated file and timer readers, never a live player."""

    def __init__(self, generation, cancelled, current_generation, *, record, playing_file, position, duration):
        if not all(callable(reader) for reader in (record, playing_file, position, duration)):
            raise ValueError('recording_fixture_required')
        self._lock = Lock()
        self._last = None
        self._origins = WeakKeyDictionary()

        # Bind both call targets before the picker can change adapter fields.
        dispatch = self._dispatch

        def play(*, item):
            return dispatch(record, item=item)

        self._player = _Recorder(play, playing_file, position, duration)
        self._session = RecordingSession(self._player, generation, cancelled, current_generation,
                                         playing_file=playing_file)

    @property
    def session(self):
        return self._session

    def __reduce__(self):
        raise TypeError('noncopyable_recording_adapter')

    def _dispatch(self, record, *, item):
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
            self._last = ref(callbacks)
            self._origins[origin] = _Dispatch(callbacks, PositionSampler(callbacks), selection, controls)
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

    def search_subtitles(self, open_dialog, *, requested, origins=()):
        """A viewer request belongs to the dispatch that opened the controls."""
        if requested is not True:
            return 'ignored'
        dispatch = self._resolve(origins)
        if dispatch is None or not self._attached(dispatch):
            return 'stale'
        origin = self.session._origin
        vetoed = False

        def current():
            return (self._attached(dispatch) and self.session._origin is origin
                    and not dispatch.callbacks.terminal_captured)

        def authorized():
            if not current():
                return False
            check = dispatch.selection._subtitle_active
            if isinstance(origin, _GuardedOrigin):
                # Interactive view checks may change profile. The owner
                # check may itself withdraw the saved row.
                return origin.valid(final_check=check) and current()
            return (origin is None or origin.valid()) and check() and current()

        def guarded_dialog():
            nonlocal vetoed
            if not authorized():
                vetoed = True
                return None
            return open_dialog()

        if origin is not None and not origin.valid():
            return 'stale'
        if not current():
            return 'stale'
        outcome = dispatch.controls.search_subtitles(guarded_dialog, requested=True)
        if vetoed or not authorized():
            return 'stale'
        return outcome

    def return_index(self, source_ref, result, *, origins=()):
        """Consume the saved return only after delivery of this tag's terminal event."""
        dispatch = self._resolve(origins)
        if dispatch is None or not dispatch.callbacks.terminal_accepted or not self._attached(dispatch):
            return None
        index = self.session.return_index(dispatch.selection, source_ref, result)
        return index if index is not None and self._attached(dispatch) else None
