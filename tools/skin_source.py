"""One offline Home and Search personal source rehearsal per synthetic profile."""
from collections.abc import Callable
from dataclasses import dataclass
from inspect import getattr_static
from time import monotonic_ns
from weakref import ref

from tools.direct_selection import _title
from tools.native_playback import EventResult
from tools.native_sampling import PositionSampler
from tools.source_grants import FixtureRecorder, SourceGrants
from tools.skin_details import CardDetails
from tools.skin_episodes import EpisodeChoice
from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError
from tools.skin_tracks import TrackCatalogue
from tools.skin_unified_search import SearchDetails, _Origin
from tools.source_discovery import SourceDiscovery, _FINISH
from tools.widget_subtitles import TrackRecorder


_READ_FILE = FixtureRecorder.getPlayingFile


@dataclass(frozen=True, slots=True, repr=False)
class _PreparedLocal:
    """Already supplied in memory. No title is disclosed to a reader."""
    rows: object

    def __call__(self, _title):
        return self.rows


@dataclass(frozen=True, slots=True, repr=False)
class _GroupPrompt:
    """Defer the group dialog until the originating remote and rows are locked."""
    prompt: Callable[[tuple[str, ...]], int | None]
    current: Callable[[], bool]


@dataclass(frozen=True, slots=True, repr=False)
class _LoadingPicker:
    """Keep the optional progress view with this request across a scoped retry."""
    picker: Callable
    update: Callable[[str, bool], bool] | None
    ready: Callable | None = None


@dataclass(frozen=True, slots=True, repr=False)
class _SourceRange:
    """A range is not a source. Defer its dialog until grants are rechecked."""
    choose: Callable[[], "int | _SourceRange"]


@dataclass(frozen=True, slots=True, repr=False)
class _RetryGroup:
    """A new scoped read with its own picker, never a source selection."""
    origin: str
    picker: Callable


def _retained(rows, selection):
    """Final local veto after cancellation probes, without another profile callback."""
    if type(selection) is SearchDetails:
        return selection._retained(rows)
    return rows.revision is selection._revision and rows._snapshot()._retains(selection._row_id)


def _standalone_local(selection):
    return (type(selection) is SearchDetails and type(selection._origin) is _Origin
            and selection._origin.session is None and not selection._origin.trakt_page)


def _poll_card(rows, selection):
    """Recheck an already resolved card between source and player callbacks."""
    if not _standalone_local(selection):
        return selection.card(rows)
    # Even a standalone local result is fixed after the initial full lookup:
    # the same catalogue can only lose lists. Check both profile probes and
    # the active page again, rejecting any withdrawal that could move aliases.
    selection._origin.check(rows, selection)
    remaining = rows._read(lambda source: source._checked_remaining())
    selection._origin.check(rows, selection)
    if remaining != selection._remaining:
        raise PlaylistError('selection_lost')
    return selection._kind, selection._title_id, selection._label


class SkinSource:
    """Share the same handoff across selections. Retain the callback at dispatch.

    Use tracks for the first accepted local title and file, including replays.
    Alternatively, pass a tuple of LocalTracks as track_fixtures for exact pairs.
    """

    def __init__(self, rows, cancelled, *, clock=monotonic_ns, tracks=None, track_fixtures=None):
        if type(rows) is not HomeRows or not callable(cancelled):
            raise PlaylistError('invalid_source')
        self._rows = rows
        self._cancelled = cancelled
        self._scope = rows._snapshot()._scope
        self._lock = rows._dialog_lock
        self._return = None
        self._episode = self._episode_dispatch = None
        self._saved_guard = None
        self._landing_episode_guard = None
        self._timer = None
        self._resume_media = None
        self._landed = self._saved_stop = False
        self._track_catalogue = None
        if track_fixtures is not None:
            if tracks is not None:
                raise PlaylistError('conflicting_track_fixtures')
            self._track_catalogue = TrackCatalogue(track_fixtures)
            tracks = ()
        self._recorder = FixtureRecorder() if tracks is None else TrackRecorder(tracks)
        self._visibility = self._recorder.visibility
        self._track_target = self._first_track = None
        self._media = FixtureRecorder()
        self._check = None
        self._menu = SourceDiscovery(self._scope[1], self._stopped, self._generation, clock=clock,
                                     local_player=self._recorder, media_player=self._media,
                                     resume_account=self._scope[0])
        # Serialize the final append with terminal capture, including a
        # notification pumped inside the last card or shutdown probe.
        self._recorder.current_handle = lambda: self.local_callbacks
        self._media.current_handle = lambda: self.media_callbacks

    @property
    def timing(self):
        return self._menu.timing

    @property
    def media_recorded(self):
        return tuple(self._media.items)

    @property
    def media_callbacks(self):
        return self._menu.media_callbacks

    def __reduce__(self):
        raise TypeError('noncopyable_source')

    @property
    def recorded(self):
        return tuple(self._recorder.items)

    @property
    def selected_tracks(self):
        """Zero-based embedded subtitle requests recorded across local attempts."""
        return tuple(self._recorder.selected) if type(self._recorder) is TrackRecorder else ()

    @property
    def visibility_requests(self):
        """Explicit local show and hide requests, independent of embedded tracks."""
        return tuple(self._visibility)

    @property
    def local_callbacks(self):
        return self._menu.local_callbacks

    def active(self, callbacks):
        """Revalidate one dispatched card for a synchronous player control.

        Native controls additionally check the playing file and their own
        attempt state. A queued terminal event already closes the UI.
        """
        binding = self._return
        if (callbacks is None or binding is None or callbacks is not binding[0]
                or callbacks is not self.local_callbacks or callbacks.terminal_captured):
            return False
        try:
            if self._cancelled() is not False:
                return False
            current = self._menu._local.current
            if current.snapshot().state not in ('playing', 'paused'):
                return False
            _poll_card(self._rows, binding[1])
            return (binding is self._return and callbacks is self.local_callbacks
                    and not callbacks.terminal_captured)
        except Exception:
            return False

    def _recording_guard(self, callbacks, *, stopped=False):
        """Pin the original card, dispatch and local file across a manual control."""
        menu, binding, rows = self._menu, self._return, self._rows
        if (callbacks is None or binding is None or callbacks is not binding[0]
                or callbacks is not self.local_callbacks):
            return None
        session = menu._local
        card = binding[1]
        scope = self._scope
        # A replacement reader can report the same file. Use the binding
        # captured when the recorder first received this dispatch.
        selection, recorder, reader, owner = callbacks._timer_binding
        fixture = selection._selected._fixture

        def current():
            # Card and shutdown probes can pump callbacks. Finish with
            # local observations only, including any late list withdrawal.
            try:
                if not stopped and (not self.active(callbacks) or self._cancelled() is not False):
                    return False
                if self._rows is not rows or not _retained(rows, card):
                    return False
            except Exception:
                return False
            return (self._return is binding and self._menu is menu and menu._local is session
                    and self._scope is scope and type(menu._resume_account) is str and menu._resume_account == scope[0]
                    and callbacks is self.local_callbacks
                    and (callbacks.terminal_accepted if stopped else not callbacks.terminal_captured)
                    and callbacks._selection is session.current is selection
                    and selection._session is owner and owner is not None and owner() is session
                    and self._recorder is session._player is selection._player is recorder
                    and type(recorder) in (FixtureRecorder, TrackRecorder)
                    and getattr_static(recorder, 'getPlayingFile', None) is _READ_FILE
                    and selection._playing_file is session._playing_file is reader
                    and _READ_FILE(recorder) == fixture)

        return current

    def _bind_timer(self, handle, position, duration):
        """Bind two fabricated readers once, before returning the local handle."""
        recorder = self._recorder
        current = self._recording_guard(handle)

        def guarded(reader):
            def read():
                sequence, marker = handle.sequence, handle._selection._pending_seek
                if (not current() or handle.sequence != sequence
                        or handle._selection._pending_seek is not marker):
                    raise ValueError('stale_timer')
                return reader()
            return read

        handle._selection._pending_timer = 0
        recorder.getTime, recorder.getTotalTime = guarded(position), guarded(duration)
        self._timer = handle, PositionSampler(handle), recorder, recorder.getTime, recorder.getTotalTime, current

    def _sample(self, handle):
        """A timer reads seconds independently of the manual seek notification."""
        if not self._lock.acquire(blocking=False):
            return EventResult.BUSY
        try:
            if self._timer is None or self._timer[0] is not handle:
                return EventResult.STALE
            _, sampler, recorder, position, duration, current = self._timer
            selection = handle._selection
            marker = selection._pending_seek
            sequence = handle.sequence

            def bound():
                return (current() and getattr_static(recorder, 'getTime', None) is position
                        and getattr_static(recorder, 'getTotalTime', None) is duration
                        and selection._pending_seek is marker)

            if marker is not None and not marker.delivered or not bound() or sequence != handle.sequence:
                return EventResult.STALE
            result = sampler.sample()
            if result != EventResult.ACCEPTED:
                return result
            if not bound() or not handle._accept_timer(marker, sequence=sequence + 1):
                return EventResult.STALE
            return EventResult.ACCEPTED
        except Exception:
            return EventResult.INVALID
        finally:
            self._lock.release()

    def _generation(self):
        if self._rows._read(lambda source: source.belongs_to(*self._scope)):
            return self._scope[1]
        return None

    def _stopped(self):
        if self._cancelled() is not False:
            return True
        return self._check is not None and not self._check()

    def _identity(self, selection, identity, card, *, final_check=None):
        kind, key, _ = card
        if kind == 'movie':
            title = _title(identity)
            if title == {'kind': 'movie', 'trakt_id': key} and (final_check is None or final_check()):
                return title
        elif kind == 'show' and type(identity) is EpisodeChoice:
            title = _title(identity.identity(self._rows, selection, final_check=final_check))
            if title and title.get('show_trakt_id') == key:
                return title
        return None

    def choose(self, selection, identity, *, requested, local, picker):
        """Require an explicit action and one exact local choice. Never search elsewhere.

        For movies supply a movie identity. For shows supply the original
        EpisodeChoice. Local entries are the fabricated SourceHandoff fixtures.
        """
        def local_picker(labels, unknown, can_search):
            if not labels:
                # A rejected local fixture has no selectable rows.
                raise PlaylistError('unavailable')
            return picker(labels, unknown, can_search)

        return self.discover(selection, identity, requested=requested, local=_PreparedLocal(local),
                             supplied=None, cloud=None, picker=local_picker if callable(picker) else None,
                             scope='local')

    def discover(self, selection, identity, *, requested, local, supplied, cloud, picker, scope=None):
        """Read the selected scope or all personal groups. Never initiate external search.

        Only fabricated local paths and already playable media.example links
        have recording sinks. Other choices cannot start a different route.
        """
        if requested is not True:
            return 'ignored'
        loading = picker if type(picker) is _LoadingPicker else None
        if loading is not None:
            picker = loading.picker
        if type(selection) not in (CardDetails, SearchDetails) or not callable(picker):
            return 'invalid'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        menu, recorder, media = self._menu, self._recorder, self._media
        try:
            if self._cancelled() is not False:
                return 'cancelled'
            card = selection.card(self._rows)
            if (_standalone_local(selection)
                    and (type(selection._remaining) is not int or not selection._retained(self._rows))):
                return 'cancelled'
            title = self._identity(selection, identity, card)
            if title is None:
                return 'invalid'
            grants = SourceGrants(title, self._scope[1])

            def granted():
                # No callback after the final cancellation probe.
                return (self._menu is menu and self._recorder is recorder is menu._local._player
                        and self._media is media is menu._media_player is menu._media._player._player
                        and _retained(self._rows, selection)
                        and (type(identity) is EpisodeChoice or _title(identity) == title)
                        and grants.current())

            def current():
                # Frequent native polls need not reload a full episode list.
                _poll_card(self._rows, selection)
                return granted()

            def finish():
                return current() and self._cancelled() is False and granted()

            def confirmed():
                # Keep the final card and cancellation polls inside the
                # episode check so a late series correction can veto dispatch.
                if self._stopped():
                    return False
                card = _poll_card(self._rows, selection)
                return self._identity(selection, identity, card, final_check=finish) == title

            retry = None

            def pick(labels, unknown, can_search):
                nonlocal retry
                if not confirmed():
                    return -1
                answer = picker(labels, unknown, can_search)
                if answer is _FINISH:
                    return _FINISH if confirmed() else -1
                if type(answer) is _RetryGroup:
                    if type(answer.origin) is str and answer.origin in unknown and callable(answer.picker):
                        retry = answer
                    return -1
                # Initial range and at most one correction. Revalidate
                # the entire original pass before either page is visible.
                for _ in range(2):
                    if type(answer) is not _SourceRange:
                        break
                    if not confirmed() or group is not None and not group.current():
                        return -1
                    answer = answer.choose()
                # Back can arrive with a corrected episode. Recheck the
                # choice before restoring its name and Resume label.
                if (type(identity) is EpisodeChoice or type(answer) is int and answer >= 0) and not confirmed():
                    return -1
                return answer

            group = scope if type(scope) is _GroupPrompt else None
            if group is not None:
                # A group choice narrows the read only. Recheck even a
                # selected episode before sharing its identity with a reader.
                if not confirmed() or not group.current():
                    return 'cancelled'
                groups = (('local', 'Local media'), ('supplied', 'Supplied links'), ('cloud', 'RD Cloud'))
                answer = group.prompt(tuple(label for _, label in groups))
                if answer is None or type(answer) is int and answer == -1:
                    return 'cancelled'
                if type(answer) is not int or not 0 <= answer < len(groups):
                    return 'invalid'
                if not confirmed() or not group.current():
                    return 'cancelled'
                scope = groups[answer][0]

            # Discovery polls cancellation and time after the dialog. Those
            # callbacks can withdraw an episode while its show is still visible.
            withdrawn = False

            def guarded(origin, reader):
                def read(item):
                    nonlocal withdrawn
                    try:
                        if group is None and retry is None and type(identity) is not EpisodeChoice:
                            # The last movie card probe in _stopped can pump
                            # Back. Finish with cancellation and local checks
                            # only, without another interactive profile read.
                            valid = self._cancelled() is False and granted()
                        else:
                            valid = confirmed() and (group is None or group.current())
                    except Exception:
                        valid = False
                    if not valid:
                        withdrawn = True
                        return None
                    return reader(item)

                check = read
                if group is None and retry is None and type(reader) is _PreparedLocal:
                    check = reader
                if origin == 'local' and type(identity) is EpisodeChoice:
                    from tools.skin_saved_next import _SavedNext
                    if type(identity._read) is _SavedNext:
                        return grants.wrap(origin, lambda item: identity._read.local(check(item)))
                return grants.wrap(origin, check)

            self._check = lambda: not withdrawn and current()
            recorder.confirm = media.confirm = confirmed
            previous = self.media_callbacks

            def before_group(origin):
                return loading.update(origin, retry is not None)

            def ready(remaining):
                if not confirmed():
                    return None
                answer = loading.ready(remaining)
                if type(answer) is int and answer in (0, 1) and confirmed():
                    return answer
                return None

            def choose():
                status, _ = menu.choose(
                    title, scope=scope, local=guarded('local', local),
                    supplied=guarded('supplied', supplied), cloud=guarded('cloud', cloud), picker=pick,
                    before_group=before_group if loading is not None and loading.update is not None else None,
                    when_ready=ready if loading is not None and loading.ready is not None else None)
                return status

            status = choose()
            if status == 'cancelled' and retry is not None:
                # Keep both locks and the original title. Drop all previous
                # candidates before checking just the explicitly chosen group.
                if not confirmed() or group is not None and not group.current():
                    return 'cancelled'
                grants = SourceGrants(title, self._scope[1])
                scope, picker = retry.origin, retry.picker
                status = choose()
            if status == 'accepted':
                handle = self.media_callbacks if self.media_callbacks is not previous else self.local_callbacks
                if handle is self.local_callbacks and type(recorder) is TrackRecorder:
                    target = title.copy(), handle._selection._selected._fixture
                    episode_id = identity._episode[2] if type(identity) is EpisodeChoice else None
                    if self._track_catalogue is not None:
                        # Replace even on a miss, keeping the same recorder and request history.
                        recorder.tracks = self._track_catalogue.streams(*target, episode_id=episode_id)
                        self._track_target = target if recorder.tracks else None
                    else:
                        if self._first_track is None:
                            self._first_track = target, episode_id
                        self._track_target = target if self._first_track == (target, episode_id) else None
                self._resume_media = None
                self._landed = self._saved_stop = False
                self._saved_guard = None
                self._episode = identity if type(identity) is EpisodeChoice else None
                self._bind_episode_resume(handle)
                self._return = handle, selection
            return status
        except Exception:
            # Fixture failures cannot leak private labels or paths.
            return 'unavailable'
        finally:
            recorder.confirm = media.confirm = None
            self._check = None
            self._lock.release()

    def _bind_episode_resume(self, handle):
        """A corrected episode can reuse both the old number and the file."""
        prior, self._episode_dispatch = self._episode_dispatch, None
        if self._episode is None or handle is not self.local_callbacks:
            return
        episode_id = self._episode._episode[2]
        current = handle._selection
        previous = self._menu._previous_local
        if previous is not None and (prior is None or prior[0]() is not previous or prior[1] != episode_id):
            # Retire both the progress reader's reference and the native
            # one-shot link, even when a caller retained the old callbacks.
            with current._lock:
                current._resume_source = None
                self._menu._previous_local = None
        self._episode_dispatch = ref(current), episode_id

    def take_focus(self, callbacks):
        """Consume one return after delivery, never merely on capture of a stop."""
        if callbacks is None or not self._lock.acquire(blocking=False):
            return None
        try:
            if (self._return is None or callbacks is not self._return[0]
                    or (callbacks is not self.local_callbacks and callbacks is not self.media_callbacks)
                    or not callbacks.terminal_accepted):
                return None
            _, selected = self._return
            if self._timer is not None:
                recorder = self._timer[2]
                recorder.getTime = recorder.getTotalTime = None
                self._timer = None
            self._return = None
            self._episode = None
            self._saved_guard = None
            if self._cancelled() is False:
                return selected.return_focus(self._rows)
        except Exception:
            # The profile or visible row may have gone away during playback.
            return None
        finally:
            self._lock.release()
        return None
