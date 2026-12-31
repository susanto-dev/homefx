"""One offline R8B reporter for saved Home and Search recordings."""

from threading import get_ident

from tools.completion_review import CompletionReview
from tools.local_restart import LocalRestart, _target
from tools.native_playback import EventResult
from tools.reporting_restart import HISTORY_FILE, ReportingRestart, _ReportRevision, _stamp
from tools.resume_choice import _utc
from tools.skin_local_progress import _saved_evidence
from tools.skin_saved_next import _SavedNext
from tools.skin_subtitles import SubtitleView
from tools.viewing_evidence import ViewingEvidence
from resources.lib.playback_events import _integer


class SkinCompletion:
    """Retire an earlier exact pause after a confirmed synthetic scrobble.

    Bind before the first request. Supply pure exclusive and correction probes
    and a fabricated stop response only. Start after delivered AV start, sample
    via the bound timer, and observe each delivered pause or resume. Supply
    monotonic capture times in ns. Finish before returning focus. No player,
    history update, threshold or implicit Next offer is attached here.
    """

    def __init__(self, video, *, restart, reporting, exclusive, unmodified, outcome):
        self._video, self._source, self._home = video, video._source, video._tabs._editor
        session = self._source._menu._local
        profile = self._home._store._path.parent
        if (session.current is not None or type(restart) is not LocalRestart
                or type(reporting) is not ReportingRestart or restart._path.parent != profile
                or reporting._path.parent != profile or not restart._owns(*self._home._scope)
                or not reporting.matches(*self._home._scope)
                or not all(map(callable, (exclusive, unmodified, outcome)))):
            raise ValueError('invalid_saved_review')
        self._restart, self._reporting = restart, reporting
        self._exclusive, self._unmodified = exclusive, unmodified
        self._history = reporting._path.with_name(HISTORY_FILE)
        self._played = ViewingEvidence(session)
        self._handle = self._revision = None
        self._dialog_owner = self._pause = None
        self._review = CompletionReview(session, exclusive=self._current, played_through=self._played,
                                        unmodified=unmodified, outcome=outcome, restart=reporting,
                                        before_submit=self._ready)

    def __reduce__(self):
        raise TypeError('private_completion')

    def _clear(self):
        if self._revision is not None:
            self._revision.close()
            self._revision = None
        self._handle = self._evidence = self._options = self._origin = self._episode = None
        self._bound = self._chosen = self._pause = None

    def _current(self):
        # All recordings require their own delivery revision. Only a saved
        # successor must also prove continuity with a prior Next offer.
        successor = self._episode is not None and type(self._episode._read) is _SavedNext
        return (self._handle is not None and self._eligible and self._video._current(self._handle)
                and self._source._return is self._origin and self._source._episode is self._episode
                and self._exclusive() is True and self._reporting.matches(*self._home._scope)
                and self._history_stamp == _stamp(self._history)
                and (self._chosen is None or self._chosen.current(self._home))
                and self._evidence[4](self._revision if successor else None) and self._bound()
                and (self._revision is None or self._revision.current(self._reporting)))

    def _ready(self, title, generation, attempt, sample):
        return self._unmodified(title, generation, attempt, sample) is True and self._current()

    def _read(self, at):
        return _saved_evidence(self._home, self._origin[1], self._restart, episode=self._episode,
                               as_of=at, read_trakt=None, **self._options)

    def start(self, handle, *, at_ns, as_of, home_scope, snapshot, read_list, grant, edition, duration,
              list_id=None):
        """Bind the exact prior pause and visible pin before the first timer observation."""
        source = self._source
        if not source._lock.acquire(blocking=False):
            return False
        keep = False
        try:
            if self._handle is not None:
                if self._video._current(self._handle):
                    keep = True  # Keep the original observer, reject rebinding.
                    return False
                self._clear()
            binding = self._video._binding(handle, list_id)
            if (binding is None or handle is not source.local_callbacks
                    or source._timer is None or source._timer[0] is not handle
                    or not _utc(as_of) or type(duration) not in (int, float)
                    or self._exclusive() is not True or not self._restart._owns(*self._home._scope)
                    or not self._reporting.matches(*self._home._scope)):
                return False
            self._chosen, key = binding
            self._bound = source._recording_guard(handle)
            if (self._bound is None or not self._bound() or handle.sequence != 1
                    or self._chosen is not None and not self._chosen.current(self._home)
                    or self._reporting.recovery() != 'idle'):
                return False
            self._history_stamp = _stamp(self._history)
            self._report_stamp = _stamp(self._reporting._path)
            self._origin, self._episode = source._return, source._episode
            self._options = dict(home_scope=home_scope, snapshot=snapshot, read_list=read_list,
                                 grant=grant, edition=edition, duration=duration, list_id=key)
            evidence = self._read(as_of)
            if evidence is None:
                return False
            view, path, _, _, _ = evidence
            selection = handle._selection
            if (view.identity != selection._identity or path != selection._selected._fixture
                    or view.local.completed or view.local.duration != duration or view.local.at > as_of
                    or not self._played.observe(selection, 'start', at_ns)):
                return False
            self._handle, self._evidence, self._eligible = handle, evidence, True
            keep = self._review.report(selection) == 'recorded'
            return keep
        except Exception:
            return False
        finally:
            if not keep:
                self._clear()
            source._lock.release()

    def landing(self, handle, at_ns):
        """Measure and verify the first timer pair after a saved startup choice.

        Use instead of sample and Video.landing for this one observation.
        A resume offset earns no credit. Only a measured return to zero and
        continuous viewing on this recording can establish the missing prefix.
        """
        source = self._source
        if (handle is None or handle is not self._handle or not self._eligible
                or source._saved_guard is None or handle.sequence != 1 or handle._seek_captured):
            return False
        view = self._evidence[0]
        if (source._resume_media != (view.edition, view.duration)
                or self._video.sample(handle) != EventResult.ACCEPTED
                or not self._video.landing(handle, at_ns)):
            return False
        # The handoff checked the exact requested offset against fresh
        # activity. Record the same delivery without crediting the jump.
        return self._observe(handle, 'seek', at_ns)

    def subtitles(self, handle, dialog, *, requested):
        """Keep timed pause and resume callbacks on this manual Video search.

        The synchronous fixture supplies transition() after each delivery.
        Only its own thread can observe a transition under the dialog lock.
        """
        if handle is None or handle is not self._handle:
            return SubtitleView('stale')

        def show():
            self._dialog_owner = get_ident()
            try:
                return dialog()
            finally:
                self._dialog_owner = None

        return self._video.subtitles(handle, show if callable(dialog) else dialog, requested=requested)

    def sample(self, handle, at_ns):
        """A scrub interrupts coverage. Only the independent timer supplies position."""
        if handle is None or handle is not self._handle or not self._eligible:
            return False
        if self._dialog_owner is not None:
            # No timer pair can enter the dialog. Only a verified idle
            # interval can be skipped without losing continuous coverage.
            selection = handle._selection
            if (self._dialog_owner == get_ident() and self._pause is not None
                    and _integer(at_ns, self._pause[1]) and selection._pending_seek is None
                    and selection._verified_observation('paused')
                    and handle.sequence == self._pause[0] == selection._selected._events._sequence):
                self._pause = handle.sequence, at_ns
            else:
                self._eligible = False
            return False
        event = 'seek' if handle._selection._pending_seek is not None else 'sample'
        if self._video.sample(handle) != EventResult.ACCEPTED:
            return False
        return self._observe(handle, event, at_ns)

    def transition(self, handle, at_ns):
        """Account for a delivered pause or resume without crediting paused time."""
        return self._observe(handle, None, at_ns)

    def _observe(self, handle, event, at_ns):
        if handle is None or handle is not self._handle or not self._eligible:
            return False
        nested = event is None and self._dialog_owner == get_ident()
        if nested:
            # Do not admit another observation from a nested ownership probe.
            self._dialog_owner = None
        elif not self._source._lock.acquire(blocking=False):
            return False
        try:
            selection = handle._selection
            if event is None:
                event = 'pause' if selection.snapshot().state == 'paused' else 'resume'
            self._eligible = ((self._pause is None or _integer(at_ns, self._pause[1]))
                              and self._current() and self._played.observe(selection, event, at_ns)
                              and self._current())
            paused = event == 'pause' or self._pause is not None and event != 'resume'
            self._pause = (handle.sequence, at_ns) if paused and self._eligible else None
            return self._eligible
        except Exception:
            self._eligible = False
            return False
        finally:
            if nested:
                self._dialog_owner = get_ident()
            else:
                self._source._lock.release()

    def finish(self, handle, *, at):
        """Return (fixture result, pause retired). Never retry a spent terminal."""
        source = self._source
        if not source._lock.acquire(blocking=False):
            return 'busy', False
        status = 'unverified'
        try:
            if handle is None or handle is not self._handle or not handle.terminal_accepted:
                return 'stale', False
            self._bound = source._recording_guard(handle, stopped=True)
            selection = handle._selection
            sample = selection.snapshot()
            view, path, episode_id, _, _ = self._evidence
            if (source._saved_stop or self._bound is None or not _utc(at) or at < view.as_of
                    or at <= view.local.at or sample.duration != view.duration
                    or sample.state not in ('stopped', 'ended') or not self._current()
                    or source._resume_media is not None and (
                        not source._landed or source._resume_media != (view.edition, view.duration))
                    or not self._played(selection._identity, selection._generation, selection._attempt_id, sample)
                    or self._reporting.recovery() != 'idle' or self._report_stamp != _stamp(self._reporting._path)):
                return status, False
            fresh = self._read(at)
            if (fresh is None or fresh[1:4] != self._evidence[1:4] or fresh[0].local != view.local
                    or self._report_stamp != _stamp(self._reporting._path)):
                return status, False
            self._evidence = fresh
            origin = self._episode._read if self._episode is not None else None
            self._revision = _ReportRevision(self._reporting, origin, self._report_stamp)
            status = self._review.report(selection, revision=self._revision)
            if status in ('watched', 'pending'):
                # Do not let a stopped callback replace a completed or uncertain
                # decision with a pause, even if local retirement subsequently fails.
                source._saved_stop = True
            if (status != 'watched' or self._reporting.recovery() != 'idle'
                    or not self._revision.matches(self._reporting, 'cleared')):
                return status, False
            target = _target(self._restart._owner, view.identity, path, view.edition, episode_id)

            def verified():
                # Pure fixture checks only under the local checkpoint lock.
                return (self._ready(view.identity.copy(), selection._generation, selection._attempt_id, sample)
                        and selection._verified_observation(sample.state)
                        and handle.sequence == selection._selected._events._sequence
                        and self._revision.matches(self._reporting, 'cleared'))

            return status, self._restart._store(target, at, None, view.duration, verified, retire=True)
        except Exception:
            return status, False
        finally:
            if handle is self._handle and handle is not None and handle.terminal_accepted:
                self._clear()
            source._lock.release()
