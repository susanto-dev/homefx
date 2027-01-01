"""Route one synthetic menu choice to a profile's offline recording sessions."""
from dataclasses import dataclass
from threading import Lock

from tools.cloud_handoff import CloudFixture, prepare_cloud
from tools.completion_next import review_and_offer
from tools.completion_review import CompletionReview
from tools.direct_media import media_session, play_supplied
from tools.direct_selection import _title
from tools.direct_session import DirectRecordingSession
from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventError, EventResult, PlaybackResult, _blocked_owner
from tools.native_session import RecordingSession
from tools.native_tracks import _valid_track_filter, pick_track
from tools.personal_sources import choose_source
from tools.resume_handoff import _record_resume
from tools.resume_prompt import ResumeView
from tools.source_grants import SourceGrants
from tools.viewing_evidence import ViewingEvidence


@dataclass(frozen=True, repr=False)
class LocalFixture:
    """Synthetic recorder and probes. Retain the tag supplied to record(item, tag)."""

    record: object
    playing_file: object
    position: object
    duration: object
    read_tracks: object = None
    record_track: object = None
    record_visibility: object = None


class _TaggedLocal:
    """Only expose tagged interactions. The source menu owns all dispatches."""

    def __init__(self, adapter, reservation, guard):
        self._adapter = adapter
        self._reservation = reservation
        self._guard = guard
        self._active = False
        self._review = None
        # Delivery can be synchronous inside dispatch or a dialog. Never
        # wait on the menu reservation to capture callbacks.
        self.capture = adapter.capture

    def __reduce__(self):
        raise TypeError('noncopyable_local_recording')

    def bind_review(self, *, exclusive, unmodified, outcome, restart=None):
        """Bind the session's sole reporter to the adapter's measured evidence."""
        adapter = self._adapter
        session = adapter.session

        def current(title, generation, attempt, sample):
            # The session reserves the successor before its last series read.
            # The adapter still holds the completed tag until record entry.
            if unmodified(title, generation, attempt, sample) is not True:
                return False
            terminal = adapter._terminal
            grants = self._guard.local_grants
            return (terminal is not None and terminal.selection._attempt_id == attempt
                    and adapter._same_profile(terminal) and adapter.session is session
                    and adapter._player is session._player and (grants is None or grants.current()))

        self._review = CompletionReview(session, played_through=adapter.evidence, exclusive=exclusive,
                                        unmodified=current, outcome=outcome, restart=restart)

    def report(self, *, origins=()):
        dispatch = self._adapter._resolve(origins)
        if dispatch is None or self._review is None:
            return 'stale'
        return self._run('busy', 'stale', self._review.report, dispatch.selection)

    def review_and_offer(self, successor, read_rows, prompt, *, origins=()):
        """Use in place of the terminal report. Approval alone never dispatches."""
        dispatch = self._adapter._resolve(origins)
        if dispatch is None or self._review is None:
            return 'stale', False

        def series(show):
            # The third read happens with the new source menu open.
            return _observe_grants(self._guard.local_grants, read_rows, show)

        return self._run(('busy', False), ('stale', False), review_and_offer, self._review,
                         dispatch.selection, successor, series, prompt)

    def choose_next(self, identity, *, local, picker, origins=(), view_current=None):
        """Spend an approval on a fresh local snapshot and an explicit picker(labels) index.

        Supply the completed dispatch's tag and the proposed successor's identity.
        The recording session checks the entire batch against its approved episode.
        No other route, automatic choice or retry is available here.
        """
        dispatch = self._adapter._resolve(origins)
        if dispatch is None:
            return 'stale'
        return self._run('busy', 'stale', self._choose_next, dispatch.selection,
                         identity, local, picker, view_current)

    def _choose_next(self, previous, identity, local, picker, view_current, *, origin=None, compact=False):
        session = self._adapter.session
        if previous is not session.current:
            return 'stale'
        if not previous._finished:
            return 'already_attempted'
        title = _title(identity)
        candidates = None
        try:
            if title is not None and callable(picker) and (view_current is None or callable(view_current)):
                grants = SourceGrants(identity, previous._generation)
                grants.wrap('local', lambda _: local)(title)
                candidates = grants.local_candidates()
                self._guard.choice = identity, title
                self._guard.local_grants = grants
                self._guard.local_view = view_current
            # Even an invalid batch must spend the session's one approval.
            result = session.choose_next(previous, candidates, picker, origin=origin, compact=compact)
            if result != PlaybackResult.ALREADY_ATTEMPTED:
                self._active = result in (PlaybackResult.ACCEPTED, PlaybackResult.START_UNCERTAIN)
            return result.value
        finally:
            self._guard.finish_choice()

    def _retire(self):
        self._active = False
        # Release the pending series reader even when a new menu backs out
        # or selects a non-local route without calling RecordingSession.choose.
        session = self._adapter.session
        with session._lock:
            session._pending = None

    def _run(self, busy, stale, callback, *args, **kwargs):
        if not self._reservation.acquire(blocking=False):
            return busy
        try:
            return callback(*args, **kwargs) if self._active else stale
        finally:
            self._reservation.release()

    def sample(self, *, origins=(), at_ns=None, seek=False):
        result = self._run(None, EventResult.STALE, self._adapter.sample,
                           origins=origins, at_ns=at_ns, seek=seek)
        if result is not None:
            return result
        # The dialog owns the timer, but a scrub still interrupts Resume
        # and the previous position. Deliver only the interruption, no poll.
        if seek is True and self._active:
            dispatch = self._adapter._resolve(origins)
            if dispatch is not None:
                dispatch.callbacks._capture_seek(hint=True)()
        return EventResult.BUSY

    def resume(self, **kwargs):
        return self._run(('busy', None), ('stale', None), self._adapter.resume, **kwargs)

    def observe_landing(self, at_ns, *, origins=()):
        return self._run(False, False, self._adapter.observe_landing, at_ns, origins=origins)

    def select_subtitle(self, picker, **kwargs):
        return self._run('busy', 'stale', self._adapter.select_subtitle, picker, **kwargs)

    def set_subtitle_visibility(self, visible, **kwargs):
        return self._run('busy', 'stale', self._adapter.set_subtitle_visibility, visible, **kwargs)

    def search_subtitles(self, open_dialog, **kwargs):
        return self._run('busy', 'stale', self._adapter.search_subtitles, open_dialog, **kwargs)

    def return_index(self, source_ref, result, *, origins=()):
        return self._run(None, None, self._adapter.return_index, source_ref, result, origins=origins)


def _observe_grants(grants, callback, *args):
    """Latch any change either side of a probe, even if the next one undoes it."""
    if grants is None:
        return callback(*args)
    grants.current()
    try:
        return callback(*args)
    finally:
        grants.current()


@dataclass(frozen=True, slots=True, repr=False)
class _RecorderCheckedView:
    """WidgetSource rechecks this saved row in the recorder before appending."""
    check: object

    def __call__(self):
        return self.check()


class _DispatchGuard:
    """Check the live menu identity only while its reservation is held."""

    def __init__(self, cancelled, current_generation):
        self.cancelled = cancelled
        self._current = current_generation
        self.finish_choice()

    def finish_choice(self):
        self.choice = None
        self.local_grants = self.local_view = self.recording = None

    def watch_recording(self, session, view):
        # Saved Video fixtures already confirm the view inside play(),
        # when a terminal callback can be attributed to this attempt.
        if view is None or type(view) is _RecorderCheckedView:
            return
        self.recording = session, view

    def generation(self):
        return _observe_grants(self.local_grants, self._current)

    def __call__(self):
        grants = self.local_grants
        if grants is not None and not grants.current():
            return True
        stop = self.cancelled()
        choice = self.choice
        if stop is not False or choice is None:
            return stop
        if grants is not None:
            if not grants.current():
                return True
            if self.local_view is not None:
                # Close the view check with a shutdown probe. Neither may
                # restore a grant withdrawn during the previous callback.
                if self.local_view() is not True or not grants.current():
                    return True
                if self.cancelled() is not False or not grants.current():
                    return True
        if self.recording is not None:
            # Native startup polls cancellation after each owner probe.
            # Stop checking the menu on entry to play(), including events
            # delivered synchronously inside the recorder.
            session, current = self.recording
            selection = session._current
            dispatch = selection._selected if selection is not None else None
            if dispatch is None or not dispatch._issued:
                valid = current()
                if valid is not True:
                    return True if valid is False else None
                stop = self.cancelled()
                if stop is not False:
                    return stop
        identity, title = choice
        return _title(identity) != title


class SourceHandoff:
    """Use one coordinator per rehearsal profile, with fabricated account responses.

    Local and direct media recorders receive play(item=...). Direct media
    also requires getPlayingFile() to check identity. The host recorder receives
    (url, title, resume). Capture each route's callback handle during dispatch.
    All routes use the same generation in this fixture. The profile guard
    must work offline, including when there is no provider. For tagged local
    events supply local_fixture instead of local_player and use local_adapter.
    """

    def __init__(self, generation, cancelled, current_generation, *, local_player=None,
                 provider=None, host_player=None, media_player=None, cloud_fixture=None,
                 resume_account=None, local_fixture=None):
        self._generation = generation
        self._cancelled = cancelled
        self._current = current_generation
        self._lock = Lock()
        self._pending = None
        self._resume_account = resume_account
        self._landing = self._previous_local = None
        self._last_local = False
        self._dispatch_guard = _DispatchGuard(cancelled, current_generation)
        self._tagged = None
        if local_fixture is not None:
            if (type(local_fixture) is not LocalFixture or local_player is not None
                    or not callable(local_fixture.record)):
                raise ValueError('invalid_local_fixture')
            record, finish_choice = local_fixture.record, self._dispatch_guard.finish_choice

            def record_local(item, tag):
                # The adapter has bound this dispatch. The picker may close
                # before a synchronous AV start. Keep shutdown and owner
                # probes live without polling the old menu or its grants.
                finish_choice()
                return record(item, tag)

            adapter = RecordingAdapter(generation, self._dispatch_guard, self._dispatch_guard.generation,
                                       record=record_local, playing_file=local_fixture.playing_file,
                                       position=local_fixture.position, duration=local_fixture.duration,
                                       read_tracks=local_fixture.read_tracks, record_track=local_fixture.record_track,
                                       record_visibility=local_fixture.record_visibility,
                                       resume_account=resume_account)
            self._local = adapter.session
            self._tagged = _TaggedLocal(adapter, self._lock, self._dispatch_guard)
        else:
            read_file = getattr(local_player, 'getPlayingFile', None)
            self._local = RecordingSession(local_player, generation, self._dispatch_guard, current_generation,
                                           playing_file=read_file if callable(read_file) else None)
        self._media_player = media_player
        self._has_local = self._tagged is not None or callable(getattr(local_player, 'play', None))
        self._media = media_session(media_player, generation, self._dispatch_guard, current_generation)
        self._cloud = None
        self._cloud_fixture = cloud_fixture if type(cloud_fixture) is CloudFixture else None
        self._provider = provider
        self._host = None
        if provider is not None and callable(host_player):
            guard, profile = self._dispatch_guard, self._cloud_fixture

            def stop_host():
                # Keep a late account change from authorizing a different grant.
                return (_blocked_owner(guard, current_generation, generation) is not None
                        or _blocked_owner(guard, provider.current_generation, generation) is not None
                        or (profile is not None and profile.current_owner() is not profile.owner))

            self._host = DirectRecordingSession(provider, host_player, stop_host, track_player=host_player)

    def __reduce__(self):
        raise TypeError('noncopyable_handoff')

    @property
    def local_callbacks(self):
        return self._local.callbacks if self._tagged is None else None

    @property
    def local_adapter(self):
        return self._tagged

    @property
    def media_callbacks(self):
        return self._media.callbacks if self._media else None

    @property
    def host_callbacks(self):
        return self._host.callbacks if self._host else None

    @property
    def cloud_callbacks(self):
        return self._cloud.callbacks if self._cloud else None

    def resume_local(self, callbacks, *, started_ns, as_of, read, prompt):
        """After tagged AV start, rehearse one choice for this profile. Never seek.

        Bind resume_account at construction. Replace the coordinator on profile
        changes. The fixture supplies the original AV start time in nanoseconds.
        """
        return self._resume(callbacks, started_ns, as_of, read, prompt, provider=False)

    def resume_provider(self, callbacks, *, started_ns, as_of, read, prompt):
        """Review verified Trakt progress for direct media or an existing download.

        Supply the native fixture key for the current route. A previous file
        in the recorder is never evidence of a provider bookmark.
        """
        return self._resume(callbacks, started_ns, as_of, read, prompt, provider=True)

    def _resume_session(self, callbacks, provider):
        if callbacks is None:
            return None
        if not provider:
            return self._local if callbacks is self.local_callbacks else None
        if callbacks is self.media_callbacks:
            return self._media
        if callbacks is self.cloud_callbacks:
            return self._cloud
        return None

    def _resume(self, callbacks, started_ns, as_of, read, prompt, *, provider, restart_read=None):
        if not self._lock.acquire(blocking=False):
            return 'busy', None
        try:
            session = self._resume_session(callbacks, provider)
            account = self._resume_account
            if (session is None or callbacks.terminal_captured
                    or self._landing is not None or type(account) is not str):
                return 'stale', None
            selection = session.current
            if restart_read is not None and (provider or self._previous_local is not None
                                             or selection._attempt_id != 1 or not callable(restart_read)):
                return 'stale', None
            evidence = ViewingEvidence(session)
            if not evidence.observe(selection, 'start', started_ns):
                return 'stale', None
            if provider:
                # Media sessions can survive a replay of the same fixture.
                # Sever that link even when the prior selection is still live.
                with selection._lock:
                    selection._resume_source = None

            def same_profile():
                return type(self._resume_account) is str and self._resume_account == account

            def guarded_prompt(*args):
                # File and ownership probes may switch profiles after the read.
                if not same_profile() or callbacks.terminal_captured or callbacks.sequence != 1:
                    return None
                return prompt(*args)

            def remote():
                if not same_profile():
                    return None
                view = read()
                if (type(view) is not ResumeView or view.trakt is None or view.stopped_at is not None
                        or view.stopped_edition is not None or not same_profile()):
                    return None
                return view

            decision, landing = _record_resume(session, selection, account=account, as_of=as_of,
                                              read=remote if provider else read, prompt=guarded_prompt,
                                              restart_read=restart_read)
            if provider and (not selection._recording_active() or not same_profile()
                             or callbacks.terminal_captured or callbacks.sequence != 1):
                return 'stale', None
            self._previous_local = None
            if landing is not None:
                self._landing = callbacks, evidence, landing, account
            return decision
        except EventError:
            return 'stale', None
        finally:
            self._lock.release()

    def observe_local_landing(self, callbacks, at_ns):
        """Consume the next separately delivered sample, never manufacture it."""
        return self._observe_landing(callbacks, at_ns, provider=False)

    def observe_provider_landing(self, callbacks, at_ns):
        """Check one independent sample for the exact direct or Cloud recording."""
        return self._observe_landing(callbacks, at_ns, provider=True)

    def _observe_landing(self, callbacks, at_ns, *, provider):
        if not self._lock.acquire(blocking=False):
            return False
        try:
            session = self._resume_session(callbacks, provider)
            if session is None or self._landing is None or callbacks is not self._landing[0]:
                return False
            _, evidence, landing, account = self._landing
            self._landing = None
            return (session is evidence._session and not callbacks.terminal_captured
                    and (not provider or session.current._recording_active())
                    and type(self._resume_account) is str and self._resume_account == account
                    and landing.observe(evidence, at_ns)
                    and type(self._resume_account) is str and self._resume_account == account
                    and callbacks.sequence == 2 and not callbacks.terminal_captured)
        except EventError:
            return False
        finally:
            self._lock.release()

    def select_subtitle(self, callbacks, picker, *, requested, preferred=None, compact=False, language=None):
        """Use the original event handle, even when replaying the same item.

        Hold the menu reservation until the dialog and setter finish. A stop
        delivered inside either must not allow another route to take over.
        """
        if requested is not True:
            return 'ignored'
        if not _valid_track_filter(compact, language):
            return 'invalid'
        options = dict(compact=compact, language=language)
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if callbacks is None:
                return 'stale'
            if callbacks is self.host_callbacks:
                return self._host.tracks.select_subtitle(picker, requested=True, preferred=preferred, **options)
            if callbacks is self.local_callbacks:
                return self._local.controls.select_subtitle(picker, requested=True, preferred=preferred, **options)
            if callbacks is self.media_callbacks:
                selection, player = self._media.current, self._media_player
            elif callbacks is self.cloud_callbacks:
                selection, player = self._cloud.current, self._cloud_fixture.player
            else:
                return 'stale'
            # File adapters translate opaque fixture keys for playback only.
            # Use the underlying recorder's streams with the native guards.
            return selection._manual_subtitles(
                True, selection._attempt_id, selection._generation,
                lambda: pick_track(player, picker, selection._subtitle_active, preferred, **options), track=True)
        finally:
            self._lock.release()

    def _record_visibility(self, callbacks, visible, requests, current):
        """Reserve one viewer request against a concurrent source change or terminal capture."""
        if type(visible) is not bool:
            return 'invalid'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        recorded = False
        try:
            if callbacks is None or callbacks is not self.local_callbacks or not current():
                return 'stale'
            selection = self._local.current

            def change():
                nonlocal recorded
                # Only the list append shares the terminal capture lock.
                recorded = current() and callbacks._record_subtitle(requests, visible)
                return 'recorded' if recorded else 'stale'

            result = selection._manual_subtitles(True, selection._attempt_id, selection._generation, change)
            if not current():
                return 'uncertain' if recorded else 'stale'
            return result
        except Exception:
            return 'uncertain' if recorded else 'stale'
        finally:
            self._lock.release()

    def search_local_subtitles(self, callbacks, open_dialog, *, requested):
        """Only a verified local file may open a simulated zero-argument dialog."""
        if requested is not True:
            return 'ignored'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if (callbacks is None or callbacks is not self.local_callbacks
                    or self._local.current._playing_file is None):
                return 'stale'
            return self._local.controls.search_subtitles(open_dialog, requested=True)
        finally:
            self._lock.release()

    def _selection_owner(self):
        return self._cancelled, self._current

    def _begin_choice(self):
        self._pending = None
        for handle in (self._local.callbacks, self.media_callbacks, self.host_callbacks, self.cloud_callbacks):
            if handle is not None and not handle.terminal_accepted:
                return False
        if self._tagged is not None:
            # Even a cancelled new menu supersedes an unclaimed return or Next.
            self._tagged._retire()
        return True

    def choose(self, identity, *, local, supplied, cloud, picker, confirm=None, confirm_cloud=None,
               search=None, reviewed=False, configured=False, enabled=False, local_origin=None):
        """A fresh menu supersedes a prior host confirmation, even on Back.

        Return (status, opaque ticket). Only a supplied supported host can
        produce a ticket. A cloud reference requires a separate opt-in
        recording fixture and fresh confirmation. External sources stay
        unavailable. An explicitly supplied playable fixture bypasses RD.
        For a tagged recording, local_origin can bind a guarded return row.
        """
        return self._choose(identity, local=local, supplied=supplied, cloud=cloud, picker=picker,
                            confirm=confirm, confirm_cloud=confirm_cloud, search=search, reviewed=reviewed,
                            configured=configured, enabled=enabled, local_origin=local_origin)

    def _choose(self, identity, *, local, supplied, cloud, picker, confirm, confirm_cloud,
                search, reviewed, configured, enabled, local_origin, local_grants=None, local_view=None):
        if not self._lock.acquire(blocking=False):
            return 'busy', None
        try:
            if not self._begin_choice():
                return 'busy', None
            if local_origin is not None and self._tagged is None:
                return 'invalid', None
            cancelled, generation_probe = self._selection_owner()
            if self._tagged is not None and local_grants is None:
                # Snapshot callers supply the original mutable grants here.
                # Discovery already captured them before detaching its rows.
                try:
                    local_grants = SourceGrants(identity, self._generation)
                except ValueError:
                    return 'invalid', None
                rows, stop, owner = local, cancelled, generation_probe
                local = local_grants.wrap('local', lambda _: rows)(identity)

                def cancelled():
                    return _observe_grants(local_grants, stop)

                def generation_probe():
                    return _observe_grants(local_grants, owner)

            self._landing = self._previous_local = None
            status = 'unavailable'
            ticket = None

            def selected(title, generation, origin, route, fixture):
                nonlocal status, ticket
                if _title(identity) != title:
                    status = 'changed'
                    return
                self._dispatch_guard.choice = identity, title
                if origin == route == 'local' and self._has_local:
                    # The validated menu supplied exactly the viewer's choice.
                    candidates = [dict(identity=title, fixture=fixture, authorized=True)]
                    index = 0
                    if local_grants is not None:
                        # Keep alternatives tied to this episode. A later
                        # Next choice must not replay any of these files.
                        candidates = local_grants.local_candidates()
                        if not candidates:
                            status = 'cancelled'
                            return
                        index = [item['fixture'] for item in candidates].index(fixture)
                    # Retain just the immediate predecessor for its weak
                    # bookmark link, independent of old callback handles.
                    if self._resume_account is not None and self._last_local:
                        self._previous_local = self._local.current
                    self._dispatch_guard.local_grants = local_grants
                    self._dispatch_guard.local_view = local_view
                    if local_grants is None:
                        self._dispatch_guard.watch_recording(self._local, local_view)
                    status = self._local.choose(title, candidates, lambda _: index, origin=local_origin).value
                    current = self._local.current
                    if self._resume_account is not None and current is not None and self._previous_local is None:
                        # A different route supersedes the last local dispatch,
                        # even when an old dialog still holds its callbacks.
                        with current._lock:
                            current._resume_source = None
                    self._last_local = status in ('accepted', 'start_uncertain')
                    if self._tagged is not None:
                        self._tagged._active = self._last_local
                elif origin == 'supplied' and route == 'direct' and self._media:
                    self._dispatch_guard.watch_recording(self._media, local_view)
                    status = play_supplied(self._media, title, fixture)
                elif (origin in ('supplied', 'cloud') and route == 'cloud' and self._cloud_fixture
                      and self._provider is not None and callable(confirm_cloud)):
                    status, prepared = prepare_cloud(self._cloud_fixture, self._provider, identity, title,
                                                     generation, fixture, self._dispatch_guard, self._current,
                                                     confirm_cloud)
                    if prepared is not None:
                        self._cloud, candidate = prepared
                        status = self._cloud.choose(title, [candidate], lambda _: 0).value
                elif origin == 'supplied' and route == 'host' and self._host and callable(confirm):
                    status, choice, owner = self._host.prepare(title, fixture, confirm)
                    if _title(identity) != title:
                        status = 'changed'
                        return
                    if status == 'ready':
                        if owner != generation:
                            status = 'changed'
                            return
                        ticket = object()
                        self._pending = (ticket, choice)
                if origin != 'local' and status in ('accepted', 'start_uncertain'):
                    self._last_local = False

            state = choose_source(
                identity, self._generation, local=local, supplied=supplied, cloud=cloud,
                picker=picker, selected=selected, cancelled=cancelled,
                current_generation=generation_probe, search=search, reviewed=reviewed,
                configured=configured, enabled=enabled)
            return (status, ticket) if state == 'selected' else (state, None)
        finally:
            self._dispatch_guard.finish_choice()
            self._lock.release()

    def play_host(self, ticket, identity):
        """A separate explicit action spends this menu's ticket, with no fallback."""
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if self._pending is None or self._pending[0] is not ticket:
                return 'unavailable'
            _, choice = self._pending
            self._pending = None
            self._dispatch_guard.choice = identity, _title(identity)
            status = self._host.play(choice, identity, self._generation).value
            if status in ('accepted', 'start_uncertain'):
                self._last_local = False
            return status
        finally:
            self._dispatch_guard.choice = None
            self._lock.release()
