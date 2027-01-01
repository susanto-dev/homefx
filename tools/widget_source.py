"""Offline personal discovery from a selected Video widget or directory."""
from dataclasses import replace
from inspect import getattr_static
from threading import Lock
from time import monotonic_ns
from types import MethodType
from weakref import ref

from tools.cloud_handoff import CloudFixture
from tools.direct_readiness import recheck
from tools.direct_restart import DirectRestart
from tools.direct_selection import _title
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_playback import _blocked_owner, _playback_interruption
from tools.source_discovery import SourceDiscovery, _FINISH
from tools.source_grants import FixtureRecorder, SourceGrants
from tools.source_handoff import _RecorderCheckedView
from tools.widget_source_picker import _compact_choice
from tools.widget_subtitles import TrackRecorder
from resources.lib.playback_events import _integer


_READ_FILE = FixtureRecorder.getPlayingFile


class WidgetSource:
    """One recorder per synthetic profile. Owner and cancellation are pure flag reads.

    The caller supplies trusted guarded library results and fabricated source
    readers. Only a separate host action may resolve a supplied fixture through
    the memory-backed provider. External results are display-only fixtures.
    No Kodi calls, live searches or real URLs.
    """

    def __init__(self, generation, cancelled, current_generation, *, clock=monotonic_ns, account=None, tracks=None,
                 provider=None, cloud_fixture=None, media_tracks=None, cloud_tracks=None):
        if not _integer(generation, 1) or not all(map(callable, (cancelled, current_generation, clock))):
            raise ValueError('invalid_widget_session')
        self._sink = None
        if provider is not None or cloud_fixture is not None or cloud_tracks is not None:
            if (type(provider) is not DirectRestart or type(cloud_fixture) is not CloudFixture
                    or type(cloud_fixture.player) is not FixtureRecorder):
                raise ValueError('invalid_widget_cloud')
            # Own the veto privately. A fixture callback must not replace it
            # by mutating the supplied recorder during the second traversal.
            self._sink = FixtureRecorder() if cloud_tracks is None else TrackRecorder(cloud_tracks)
            self._sink.items = cloud_fixture.player.items
            cloud_fixture = replace(cloud_fixture, player=self._sink)
        self._provider, self._cloud = provider, cloud_fixture
        self._preparing = self._pending_host = None
        self._host_titles = []
        self._generation, self._cancelled, self._current = generation, cancelled, current_generation
        self._account = self._initial_account = account
        self._lock = Lock()
        self._return = self._grants = None
        self._landing_check = None
        self._last_episode = None
        self._lost = False
        self._local = FixtureRecorder() if tracks is None else TrackRecorder(tracks)
        self._visibility = self._local.visibility
        self._media = FixtureRecorder() if media_tracks is None else TrackRecorder(media_tracks)
        self._menu = SourceDiscovery(generation, self._stopped, current_generation, clock=clock,
                                     local_player=self._local, media_player=self._media,
                                     resume_account=account, cloud_fixture=cloud_fixture,
                                     provider=provider.for_host(lambda: not self._owned()) if provider else None,
                                     host_player=self._record_host if provider else None)

        self._local.current_handle = lambda: self.local_callbacks
        self._media.current_handle = lambda: self.media_callbacks
        if self._sink is not None:
            self._sink.current_handle = lambda: self.cloud_callbacks

    def __reduce__(self):
        raise TypeError('noncopyable_widget_source')

    @property
    def recorded(self):
        return tuple(self._local.items)

    @property
    def visibility_requests(self):
        """Ordered explicit requests across local recordings, without assuming a rendered state."""
        return tuple(self._visibility)

    @property
    def media_recorded(self):
        return tuple(self._media.items)

    @property
    def timing(self):
        return self._menu.timing

    @property
    def waits_ns(self):
        """Snapshot of reader waits for the current or most recent discovery."""
        return self._menu.waits_ns.copy()

    @property
    def local_callbacks(self):
        return self._menu.local_callbacks

    @property
    def media_callbacks(self):
        return self._menu.media_callbacks

    @property
    def cloud_callbacks(self):
        return self._menu.cloud_callbacks

    @property
    def cloud_recorded(self):
        return tuple(self._sink.items) if self._sink else ()

    @property
    def host_callbacks(self):
        return self._menu.host_callbacks

    @property
    def host_recorded(self):
        return tuple(title.copy() for title in self._host_titles)

    @property
    def host_ticket(self):
        return self._pending_host[0] if self._pending_host else None

    def _same_account(self):
        # A different profile can have the same generation. A menu opened
        # anonymously must remain anonymous, including a deferred host action.
        original = self._initial_account
        return ((original is None or type(original) is str)
                and type(self._account) is type(self._menu._resume_account) is type(original)
                and self._account == self._menu._resume_account == original)

    def _generation_current(self, menu):
        # Read the original menu's pure profile flag after the final view
        # poll. A fresh view poll here could switch profiles again.
        generation = menu._current()
        return self._menu is menu and type(generation) is int and generation == self._generation

    def _view_current(self, origin, menu):
        # Recheck the live probes as well as the original menu. Either
        # side may be replaced while the saved view processes callbacks.
        def owned():
            return self._owned() and self._generation_current(menu)

        return origin.valid(final_check=owned)

    def _cloud_owned(self):
        return self._cloud.current_owner() is self._cloud.owner and self._same_account()

    def _host_ready(self):
        if not (self._owned() and self._cloud_owned()
                and recheck(self._provider, self._stopped, self._generation) == 'ready'
                and _blocked_owner(self._stopped, self._provider.current_generation, self._generation) is None
                and self._owned() and self._cloud_owned()):
            return False
        return self._grant_current()

    def _grant_current(self):
        # The final saved-view probe can disconnect a grant even though
        # the Video profile is unchanged. No further clock or view callback.
        try:
            self._provider._session._ready_generation(self._generation)
        except Exception:
            return False
        return True

    def _record_host(self, _url, title, resume):
        # Never retain the resolved fixture URL. The original source grants
        # and Video guard remain live through this final readiness check.
        handle = self.host_callbacks
        if (self._preparing is None or title != self._preparing.identity or resume != 0
                or handle is None or not self._host_ready() or self.host_callbacks is not handle):
            return False
        if not handle._record_fixture(self._host_titles, title.copy()):
            return False
        self._preparing = None
        return True

    def play_host(self, ticket, origin, *, requested):
        """Spend one explicit action against the exact view which opened the dialog."""
        if requested is not True:
            return 'ignored'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            pending = self._pending_host
            if pending is None or ticket is not pending[0]:
                return 'unavailable'
            self._pending_host = None
            if origin is not pending[1]:
                return 'unavailable'
            self._preparing, self._grants = origin, pending[2]
            if not self._host_ready():
                return 'unavailable'
            status = self._menu.play_host(ticket, origin.identity)
            if status == 'accepted':
                self._return = self.host_callbacks, origin
            return status
        except Exception:
            return 'unavailable'
        finally:
            self._preparing = self._grants = None
            if self._pending_host is None:
                # Retire the link as well as the view on every spent or
                # superseded choice, including a veto before menu dispatch.
                self._menu._pending = None
            self._lost = False
            self._lock.release()

    def _stopped(self):
        # During preparation CloudReads polls cancellation between pages.
        # Keep profile probes out of the later player callback path.
        if self._preparing is not None and (not self._same_account() or not self._preparing.valid()
                                            or self._cloud.current_owner() is not self._cloud.owner):
            self._lost = True
        if self._lost or self._cancelled() is not False:
            return True
        if self._grants is not None and (not self._same_account() or not self._grants.current()):
            self._lost = True
        return self._lost

    def _owned(self):
        # Controls outlive discovery grants. Even matching replacement
        # account fields cannot transfer the original callback to a new user.
        return (self._same_account() and _blocked_owner(self._stopped, self._current, self._generation) is None
                and self._same_account())

    def active(self, callbacks):
        """Check one local attempt under the caller's dialog reservation.

        Local controls verify the actual recorded file separately. A captured
        stop vetoes an interaction even before its delivery releases focus.
        """
        binding = self._return
        if (callbacks is None or binding is None or callbacks is not binding[0]
                or callbacks is not self.local_callbacks or callbacks.terminal_captured):
            return False
        try:
            current = self._menu._local.current
            return (current.snapshot().state in ('playing', 'paused')
                    and binding[1].valid() and self._owned()
                    and FixtureRecorder.getPlayingFile(self._local) == current._selected._fixture
                    and binding is self._return and callbacks is self.local_callbacks
                    and not callbacks.terminal_captured)
        except Exception:
            return False

    def _recording_guard(self, menu, callbacks, selection, player):
        """Pin both ends of one local, direct or Cloud recording through a dialog."""
        provider = callbacks is not menu.local_callbacks
        direct = callbacks is menu.media_callbacks
        session = menu._resume_session(callbacks, provider)
        cloud = self._cloud
        # Pin the dispatch itself. A recorder and its reader can be
        # replaced together before the first control, even on the same file.
        dispatched, adapter, probe, owner = callbacks._timer_binding
        reader = getattr_static(adapter, '_read_file', None) if provider else probe

        def attached():
            # The last saved-row probe can replace only the menu side of
            # the binding. Matching filenames alone cannot transfer a sample.
            if (session is None or self._menu is not menu or callbacks._selection is not selection
                    or selection is not dispatched or selection._session is not owner
                    or owner is None or owner() is not session
                    or getattr_static(player, 'getPlayingFile', None) is not _READ_FILE
                    or menu._resume_session(callbacks, provider) is not session
                    or session.current is not selection or selection._player is not adapter
                    or session._player is not adapter or selection._playing_file is not probe
                    or session._playing_file is not probe or type(probe) is not MethodType
                    or probe.__self__ is not adapter):
                return False
            if type(reader) is not MethodType or reader.__self__ is not player or reader.__func__ is not _READ_FILE:
                return False
            if not provider:
                return session._player is player is self._local
            if (getattr_static(adapter, '_player', None) is not player
                    or getattr_static(adapter, '_receiver', None) is not player
                    or getattr_static(adapter, '_read_file', None) is not reader):
                return False
            if direct:
                return menu._media_player is player is self._media
            return (cloud is not None and menu._cloud_fixture is self._cloud is cloud
                    and cloud.player is player is self._sink)

        return attached

    def track_player(self, callbacks):
        """Return the current embedded-track recorder under the dialog reservation.

        Native file adapters bind each route to its original opaque fixture.
        Cloud ownership and authorization use the session's local probes only.
        """
        binding = self._return
        if (callbacks is None or binding is None or callbacks is not binding[0]
                or callbacks.terminal_captured):
            return None
        if callbacks is self.local_callbacks:
            player = self._local
            if (type(player) is TrackRecorder and self.active(callbacks)
                    and player is self._local is self._menu._local._player):
                return player
            return None
        active = self._provider_recording(callbacks)
        return active[1] if active and type(active[1]) is TrackRecorder else None

    def provider_active(self, callbacks):
        """Require a tagged start and the original file, even without embedded tracks."""
        active = self._provider_recording(callbacks)
        return active[0] if active else None

    def _provider_recording(self, callbacks):
        binding = self._return
        if (callbacks is None or binding is None or callbacks is not binding[0]
                or callbacks.terminal_captured):
            return None
        if callbacks is self.media_callbacks:
            session, player = self._menu._media, self._media

            def attached():
                return player is self._media is self._menu._media_player
        elif callbacks is self.cloud_callbacks:
            session, player = self._menu._cloud, self._sink

            def attached():
                return player is self._sink is self._menu._cloud_fixture.player
        else:
            return None

        def bound():
            return attached() and getattr_static(player, 'getPlayingFile') is _READ_FILE

        if type(player) not in (FixtureRecorder, TrackRecorder):
            return None
        try:
            current = session.current
            if (bound() and current._subtitle_active() and binding[1].valid()
                    and bound() and current._subtitle_active() and self._owned()
                    and session.current is current and callbacks is session.callbacks
                    and binding is self._return and not callbacks.terminal_captured and bound()):
                return current, player
        except Exception:
            return None
        return None

    def discover(self, origin, *, requested, local, supplied, cloud, picker, scope=None,
                 confirm_cloud=None, confirm_host=None, search=None, reviewed=False,
                 configured=False, enabled=False, before_group=None, when_ready=None, compact=False,
                 finish_on_page=False, retry_failed=False):
        """Rehearse one saved-row menu with optional, fabricated alternatives.

        Only a combined search with all three gates can call the injected
        fixture reader, on confirmed absence or an explicit picker request.
        External labels cannot dispatch or prepare a provider ticket.
        Optional before_group receives only a group name before each
        read. Return True to continue or Back to abandon this pass.

        For a combined personal pass without search, when_ready(remaining)
        gets the readers still pending after a local or supplied direct
        match. Return 0 to open the picker now, 1 to keep reading or -1
        for Back. The early picker's unknown groups include remaining.
        Reply 'finish' there to check just those groups and choose again.

        With compact=True and external search disabled, picker(menu)
        receives up to ten numbered choices. Reply with a zero-based
        visible index, -1 or None for Back, or 'finish' when offered.
        On the first detail page, ('range', index) opens one alternative
        from menu.other_ranges. A fresh final reply is always required.
        With when_ready and finish_on_page=True, numbered pages also
        offer Finish checking while personal groups remain pending.
        With compact=True and retry_failed=True, ('retry', index) from
        menu.retries discards this pass and rereads only one timed-out
        personal group. The fresh menu requires a separate choice.
        """
        if requested is not True:
            return 'ignored'
        if type(origin) not in (ListOrigin, EpisodeOrigin) or not callable(picker):
            return 'invalid'
        if type(compact) is not bool or compact and (search is not None or reviewed is not False
                                                      or configured is not False or enabled is not False):
            return 'invalid'
        if type(retry_failed) is not bool or retry_failed and not compact:
            return 'invalid'
        if type(finish_on_page) is not bool or finish_on_page and (not compact or when_ready is None):
            return 'invalid'
        if when_ready is not None and (not callable(when_ready) or search is not None or scope is not None):
            return 'invalid'
        if before_group is not None and not callable(before_group):
            return 'invalid'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            return self._discover(origin, requested=requested, local=local, supplied=supplied, cloud=cloud,
                                  picker=picker, scope=scope, confirm_cloud=confirm_cloud, confirm_host=confirm_host,
                                  search=search, reviewed=reviewed, configured=configured, enabled=enabled,
                                  before_group=before_group, when_ready=when_ready, compact=compact,
                                  finish_on_page=finish_on_page, retry_failed=retry_failed)
        finally:
            self._lock.release()

    def _discover(self, origin, *, requested, local, supplied, cloud, picker, scope=None,
                  confirm_cloud=None, confirm_host=None, next_guard=None, next_finish=None,
                  search=None, reviewed=False, configured=False, enabled=False, before_group=None,
                  when_ready=None, compact=False, finish_on_page=False, retry_failed=False):
        """Run under the existing dialog reservation, including a separate Next choice."""
        if requested is not True:
            return 'ignored'
        if type(origin) not in (ListOrigin, EpisodeOrigin) or not callable(picker):
            return 'invalid'
        menu, recorder, media, sink = self._menu, self._local, self._media, self._sink
        try:
            if any(h is not None and not h.terminal_accepted
                   for h in (self.local_callbacks, self.media_callbacks, self.cloud_callbacks, self.host_callbacks)):
                return 'busy'
            # Even Back on a newer choice supersedes a prior return target.
            self._return = self._pending_host = self._landing_check = None
            title = origin.identity
            grants = self._grants = SourceGrants(title, self._generation)

            def confirmed():
                # Keep profile access at the interaction boundaries, outside
                # the high-frequency native player and callback polls.
                def retained():
                    return (self._owned() and (next_guard is None or next_guard() is True and self._owned())
                            and self._generation_current(menu))

                if (not self._owned() or not origin.valid(final_check=retained)
                        or self._menu is not menu or self._local is not recorder or self._media is not media
                        or self._sink is not sink or menu._local._player is not recorder
                        or menu._media_player is not media or menu._media._player._player is not media):
                    self._lost = True
                    return False
                return True

            @_RecorderCheckedView
            def view_current():
                # A saved-view check can cancel discovery or revoke an earlier
                # grant. Do not expose the title or count a choice in that case.
                return (self._view_current(origin, menu) and _playback_interruption(self._stopped) is None
                        and self._same_account())

            def may_disclose():
                # The last library check can outlast shutdown or a grant.
                # A dialog must not revive a pass a reader would reject.
                if (not confirmed() or _playback_interruption(self._stopped) is not None
                        or not self._same_account()):
                    self._lost = True
                    return False
                return True

            def progress(group):
                # A progress dialog can withdraw the saved row before a
                # slow read starts. Keep both checks outside the read time.
                return may_disclose() and before_group(group) is True and confirmed()

            timeouts = set()
            retry = previous_timing = None

            def reader(group, callback):
                def attempt(identity):
                    try:
                        return callback(identity)
                    except TimeoutError as exc:
                        if type(exc) is TimeoutError:
                            timeouts.add(group)
                        raise

                read = self._grants.wrap(group, attempt if retry_failed and retry is None else callback)

                def guarded(identity):
                    # The last owner or Next probe may withdraw this saved
                    # view. Finish locally before handing a title to a reader.
                    if not may_disclose():
                        raise ValueError('stale')
                    return read(identity)
                return guarded

            early = ()

            def ready(remaining):
                nonlocal early
                if not may_disclose():
                    return -1
                # Missing readers stay unavailable, never "skipped". If
                # nothing can still be read, open the ordinary picker.
                readers = {'supplied': supplied, 'cloud': cloud}
                pending = tuple(name for name in remaining if callable(readers[name]))
                if not pending:
                    return 1
                answer = when_ready(pending)
                if type(answer) is not int or answer not in (0, 1) or not confirmed():
                    return -1
                early = pending if answer == 0 else ()
                return answer

            def current_menu():
                # Additional prompts share the original reservation. Recheck
                # both saved membership and all grants between replies.
                return (self._grants is grants and grants.current() and confirmed() and view_current()
                        and self._grants is grants and grants.current())

            def pick(labels, unknown, can_search):
                nonlocal early, retry
                if compact:
                    groups = tuple(group for group in unknown if retry is None and group in timeouts
                                   and menu.waits_ns.get(group) is not None)
                    answer = _compact_choice(picker, labels, unknown, early, current_menu, menu.timing,
                                             finish_on_page=finish_on_page, retry_groups=groups,
                                             previous=previous_timing)
                else:
                    answer = picker(labels, unknown, can_search)
                if not (current_menu() if compact else confirmed()):
                    return -1
                if compact and type(answer) is tuple:
                    retry = answer[1]
                    return -1
                if early and type(answer) is str and answer == 'finish':
                    early = ()
                    return _FINISH
                if (self._sink is not None and type(answer) is int and 0 <= answer < len(labels)
                        and labels[answer][0] != 'external' and labels[answer][1] in ('cloud', 'host')):
                    self._preparing = origin
                return answer

            def approve_host(metadata):
                if not self._host_ready():
                    return None
                answer = confirm_host(metadata)
                return answer if _title(metadata) == title and self._host_ready() else None

            def approve(metadata, reference, size):
                if not self._owned() or not self._cloud_owned():
                    return None
                answer = confirm_cloud(metadata, reference, size)
                if not self._owned() or not self._cloud_owned():
                    return None

                def record():
                    self._preparing = None
                    handle = menu.cloud_callbacks
                    if handle is None:
                        return False
                    attached = self._recording_guard(menu, handle, handle._selection, sink)
                    return (attached() and confirmed()
                            and recheck(self._provider, self._stopped, self._generation) == 'ready'
                            and confirmed()
                            and _blocked_owner(self._stopped, self._provider.current_generation, self._generation) is None
                            # The provider clock can withdraw the view, and
                            # checking the Video owner can change membership.
                            # Bracket that probe with saved-row checks before
                            # the non-pumping grant and rights snapshots.
                            and view_current() and self._owned() and view_current()
                            and self._grant_current()
                            and self._cloud_owned()
                            and self._cloud.authorized(title.copy(), reference) is True
                            and self._same_account() and attached())

                sink.confirm = record
                return answer

            def finish_local():
                # The fresh series read belongs after a valid choice and
                # setup. Revalidate both views before the recorder appends.
                selection, handle = self._menu._local.current, self.local_callbacks
                return (confirmed() and next_finish() is True and confirmed()
                        and selection.snapshot().state == 'waiting' and confirmed()
                        and selection is self._menu._local.current and handle is self.local_callbacks
                        and selection._selected._still_observed('waiting') and not handle.terminal_captured)

            recorder.confirm = confirmed if next_finish is None else finish_local
            media.confirm = confirmed
            previous = self.media_callbacks
            previous_cloud = self.cloud_callbacks

            def choose():
                return menu.choose(
                    title, local=reader('local', local), supplied=reader('supplied', supplied),
                    cloud=reader('cloud', cloud), picker=pick, scope=scope, before_picker=confirmed,
                    view_current=view_current, before_group=progress if before_group is not None else None,
                    when_ready=ready if when_ready is not None and retry is None else None,
                    # SourceDiscovery checks the saved view and shutdown immediately
                    # before counting an external read. Retain its mutable grants too.
                    search=self._grants.wrap('external', search) if callable(search) else None,
                    reviewed=reviewed, configured=configured, enabled=enabled,
                    confirm=approve_host if callable(confirm_host) else None,
                    confirm_cloud=approve if callable(confirm_cloud) else None)

            status, ticket = choose()
            if status == 'cancelled' and retry is not None:
                # Retain the reservation and title, never the previous grants.
                if menu._interruption is not None or not current_menu():
                    return 'cancelled'
                previous_timing, scope, early = menu.timing, retry, ()
                grants = self._grants = SourceGrants(title, self._generation)
                status, ticket = choose()
            if status == 'ready' and ticket is not None:
                if not self._host_ready():
                    return 'unavailable'
                self._pending_host = ticket, origin, self._grants
            if status == 'accepted':
                if self.cloud_callbacks is not previous_cloud:
                    handle, player = self.cloud_callbacks, sink
                elif self.media_callbacks is not previous:
                    handle, player = self.media_callbacks, media
                else:
                    handle, player = self.local_callbacks, recorder
                    # Personal discovery keeps the saved origin outside the
                    # native session. Link a local pause only to the same
                    # exact episode, even on a same-file replay after Back.
                    current = menu._local.current
                    if type(origin) is EpisodeOrigin:
                        episode = origin._item[-1]
                        last = self._last_episode
                        if last is None or last[0]() is not menu._previous_local or last[1] != episode:
                            menu._previous_local = None
                            with current._lock:
                                current._resume_source = None
                        self._last_episode = ref(current), episode
                    else:
                        self._last_episode = None
                if type(player) is TrackRecorder:
                    player._bind_widget_tracks(origin, handle)
                self._return = handle, origin
            return status
        except Exception:
            return 'unavailable'
        finally:
            self._preparing = None
            if sink is not None:
                sink.confirm = None
            recorder.confirm = media.confirm = self._grants = None
            if self._pending_host is None:
                # Retire the link as well as the view on every spent or
                # superseded choice, including a veto before menu dispatch.
                self._menu._pending = None
            self._lost = False

    def take_focus(self, callbacks, source_ref, result):
        """Consume one matching stop and locate the same title in fresh rows."""
        if callbacks is None or not self._lock.acquire(blocking=False):
            return None
        try:
            if (self._return is None or callbacks is not self._return[0]
                    or not callbacks.terminal_accepted):
                return None
            _, origin = self._return
            self._return = None

            def owned():
                if not self._same_account():
                    return False
                if callbacks is self.cloud_callbacks or callbacks is self.host_callbacks:
                    try:
                        if (self._cloud.current_owner() is not self._cloud.owner
                                or _blocked_owner(self._stopped, self._provider.current_generation,
                                                  self._generation) is not None):
                            return False
                    except Exception:
                        return False
                return self._owned()

            if owned():
                return origin.locate(source_ref, result, final_check=owned)
        finally:
            self._lock.release()
        return None
