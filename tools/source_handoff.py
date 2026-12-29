"""Route one synthetic menu choice to a profile's offline recording sessions."""
from threading import Lock

from tools.cloud_handoff import CloudFixture, prepare_cloud
from tools.direct_media import media_session, play_supplied
from tools.direct_session import DirectRecordingSession
from tools.native_playback import _blocked_owner
from tools.native_session import RecordingSession
from tools.native_tracks import pick_track
from tools.personal_sources import choose_source


class SourceHandoff:
    """Use one coordinator per rehearsal profile, with fabricated account responses.

    Local and direct media recorders receive play(item=...). Direct media
    also requires getPlayingFile() to check identity. The host recorder receives
    (url, title, resume). Capture each route's callback handle during dispatch.
    All routes use the same generation in this fixture. The profile guard
    must work offline, including when there is no provider.
    """

    def __init__(self, generation, cancelled, current_generation, *, local_player=None,
                 provider=None, host_player=None, media_player=None, cloud_fixture=None):
        self._generation = generation
        self._cancelled = cancelled
        self._current = current_generation
        self._lock = Lock()
        self._pending = None
        read_file = getattr(local_player, 'getPlayingFile', None)
        self._local = RecordingSession(local_player, generation, cancelled, current_generation,
                                       playing_file=read_file if callable(read_file) else None)
        self._media_player = media_player
        self._has_local = callable(getattr(local_player, 'play', None))
        self._media = media_session(media_player, generation, cancelled, current_generation)
        self._cloud = None
        self._cloud_fixture = cloud_fixture if type(cloud_fixture) is CloudFixture else None
        self._provider = provider
        self._host = None
        if provider is not None and callable(host_player):
            def stop_host():
                # Keep a late account change from authorizing a different grant.
                return (_blocked_owner(cancelled, current_generation, generation) is not None
                        or _blocked_owner(cancelled, provider.current_generation, generation) is not None)

            self._host = DirectRecordingSession(provider, host_player, stop_host, track_player=host_player)

    def __reduce__(self):
        raise TypeError('noncopyable_handoff')

    @property
    def local_callbacks(self):
        return self._local.callbacks

    @property
    def media_callbacks(self):
        return self._media.callbacks if self._media else None

    @property
    def host_callbacks(self):
        return self._host.callbacks if self._host else None

    @property
    def cloud_callbacks(self):
        return self._cloud.callbacks if self._cloud else None

    def select_subtitle(self, callbacks, picker, *, requested, preferred=None):
        """Use the original event handle, even when replaying the same item.

        Hold the menu reservation until the dialog and setter finish. A stop
        delivered inside either must not allow another route to take over.
        """
        if requested is not True:
            return 'ignored'
        if not self._lock.acquire(blocking=False):
            return 'busy'
        try:
            if callbacks is None:
                return 'stale'
            if callbacks is self.host_callbacks:
                return self._host.tracks.select_subtitle(picker, requested=True, preferred=preferred)
            if callbacks is self.local_callbacks:
                return self._local.controls.select_subtitle(picker, requested=True, preferred=preferred)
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
                lambda: pick_track(player, picker, selection._subtitle_active, preferred), track=True)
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

    def choose(self, identity, *, local, supplied, cloud, picker, confirm=None, confirm_cloud=None,
               search=None, reviewed=False, configured=False, enabled=False):
        """A fresh menu supersedes a prior host confirmation, even on Back.

        Return (status, opaque ticket). Only a supplied supported host can
        produce a ticket. A cloud reference requires a separate opt-in
        recording fixture and fresh confirmation. External sources stay
        unavailable. An explicitly supplied playable fixture bypasses RD.
        """
        if not self._lock.acquire(blocking=False):
            return 'busy', None
        try:
            self._pending = None
            for handle in (self.local_callbacks, self.media_callbacks, self.host_callbacks, self.cloud_callbacks):
                if handle is not None and not handle.terminal_accepted:
                    return 'busy', None

            status = 'unavailable'
            ticket = None

            def selected(title, generation, origin, route, fixture):
                nonlocal status, ticket
                if origin == route == 'local' and self._has_local:
                    # The validated menu supplied exactly the viewer's choice.
                    candidate = dict(identity=title, fixture=fixture, authorized=True)
                    status = self._local.choose(title, [candidate], lambda _: 0).value
                elif origin == 'supplied' and route == 'direct' and self._media:
                    status = play_supplied(self._media, title, fixture)
                elif (origin in ('supplied', 'cloud') and route == 'cloud' and self._cloud_fixture
                      and self._provider is not None and callable(confirm_cloud)):
                    status, prepared = prepare_cloud(self._cloud_fixture, self._provider, identity, title,
                                                     generation, fixture, self._cancelled, self._current,
                                                     confirm_cloud)
                    if prepared is not None:
                        self._cloud, candidate = prepared
                        status = self._cloud.choose(title, [candidate], lambda _: 0).value
                elif origin == 'supplied' and route == 'host' and self._host and callable(confirm):
                    status, choice, owner = self._host.prepare(title, fixture, confirm)
                    if status == 'ready':
                        if owner != generation:
                            status = 'changed'
                            return
                        ticket = object()
                        self._pending = (ticket, choice)

            state = choose_source(
                identity, self._generation, local=local, supplied=supplied, cloud=cloud,
                picker=picker, selected=selected, cancelled=self._cancelled,
                current_generation=self._current, search=search, reviewed=reviewed,
                configured=configured, enabled=enabled)
            return (status, ticket) if state == 'selected' else (state, None)
        finally:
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
            return self._host.play(choice, identity, self._generation).value
        finally:
            self._lock.release()
