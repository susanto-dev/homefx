"""Embedded subtitle choice and local-only search for synthetic Video widget recordings."""
from inspect import getattr_static

from tools.native_tracks import _compact_track, _snapshot, _valid_track_filter
from tools.source_grants import FixtureRecorder


class TrackRecorder(FixtureRecorder):
    """A mutable stream fixture. Only an armed, still-authorized choice can append."""

    def __init__(self, tracks):
        super().__init__()
        _snapshot(tracks)
        self.tracks = tracks
        self.selected = []
        self._accept = None
        self._first_widget_target = None
        self._tracks_available = True

    def _bind_widget_tracks(self, origin, handle):
        # Each saved Video recorder has one stream fixture. Bind on the
        # first accepted recording, even when the viewer never opens it.
        # The recorder's translated file key avoids retaining a provider URL.
        title = origin.identity
        episode = origin._item[-1] if title['kind'] == 'episode' else None
        target = title, episode, handle._selection._selected._fixture
        if self._first_widget_target is None:
            self._first_widget_target = target
        self._tracks_available = self._first_widget_target == target

    def getAvailableSubtitleStreams(self):
        return self.tracks if self._tracks_available else ()

    def setSubtitleStream(self, index):
        accept, self._accept = self._accept, None
        if accept is None or not accept(index):
            raise ValueError('stale_subtitle_choice')


_GETTER = TrackRecorder.getAvailableSubtitleStreams
_SETTER = TrackRecorder.setSubtitleStream


def _bound(player):
    return (getattr_static(player, 'getAvailableSubtitleStreams') is _GETTER
            and getattr_static(player, 'setSubtitleStream') is _SETTER)


def select_subtitle(source, callbacks, picker, *, requested, preferred=None, compact=False, language=None):
    """Rehearse one embedded track choice. No automatic search or second attempt.

    Compact pickers receive (labels, focus) and reply within the visible menu.
    A language filter narrows that menu without changing the recorded index.
    """
    if requested is not True:
        return 'ignored'
    if not _valid_track_filter(compact, language):
        return 'invalid'
    if language is not None:
        language = language.lower()
    return _manual(source, callbacks, picker, requested, track=True, preferred=preferred,
                   compact=compact, language=language)


def search_subtitles(source, callbacks, open_dialog, *, requested):
    """A simulated Kodi dialog receives no arguments. Return only a fixed status."""
    return _manual(source, callbacks, open_dialog, requested, track=False)


def set_subtitle_visibility(source, callbacks, visible, *, requested):
    """Record an explicit local show/hide request without opening a subtitle dialog."""
    if requested is not True:
        return 'ignored'
    if type(visible) is not bool:
        return 'invalid'
    return _manual(source, callbacks, None, requested, track=False, visible=visible)


def _manual(source, callbacks, dialog, requested, *, track, preferred=None, visible=None,
            compact=False, language=None):
    from tools.widget_source import WidgetSource

    if requested is not True:
        return 'ignored'
    if type(source) is not WidgetSource:
        return 'stale'
    if not source._lock.acquire(blocking=False):
        return 'busy'

    def resolve():
        if track and not (callbacks is source.local_callbacks and type(source._local) is FixtureRecorder):
            return source.track_player(callbacks)
        return source._local if source.active(callbacks) else None

    player = None
    dispatched = vetoed = False
    try:
        menu, binding = source._menu, source._return

        def attached():
            return source._menu is menu and source._return is binding and source._same_account()

        if not attached():
            return 'stale'
        player = resolve()
        if not attached():
            return 'stale'
        if player is None:
            return 'stale'
        original = FixtureRecorder.getPlayingFile(player)
        streams = None
        if track and type(player) is TrackRecorder and player._tracks_available:
            try:
                streams = _snapshot(player.tracks)
            except ValueError:
                # A malformed refresh still counts as a manual request.
                # Use the reserved unavailable path to close startup.
                streams = None

        connected = source._recording_guard(menu, callbacks, callbacks._selection, player)
        if not connected():
            return 'stale'

        cloud = source._cloud if callbacks is menu.cloud_callbacks else None
        if cloud is not None:
            title = callbacks._selection._identity.copy()
            reference = 'cloud:' + callbacks._selection._player._ident

        def cloud_authorized():
            # CloudFixture supplies strictly local ownership and rights
            # snapshots. A saved row can lose either while being checked.
            try:
                return (source._cloud is cloud and source._cloud_owned()
                        and binding[1].identity == title
                        and cloud.authorized(title.copy(), reference) is True)
            except Exception:
                return False

        def same_tracks():
            if streams is None:
                return True
            # Only the exact validated tuple can skip a rescan. Lists and
            # replacements still need every raw name checked, even off page.
            values = player.tracks
            return _bound(player) and (values is streams or _snapshot(values) == streams)

        def unchanged():
            try:
                return (attached() and not callbacks.terminal_captured
                        and FixtureRecorder.getPlayingFile(player) == original
                        and same_tracks()
                        and attached() and connected() and not callbacks.terminal_captured)
            except ValueError:
                return False

        def current():
            # A generation probe can withdraw the saved row. Its guard can
            # switch profiles in turn, so sample the original menu's pure
            # generation flag after that guard and before shutdown.
            return (attached() and connected() and resolve() is player and unchanged()
                    and source._view_current(binding[1], menu)
                    and not source._stopped() and unchanged()
                    and (cloud is None or cloud_authorized() and unchanged())
                    and binding[1]._guard is not None)

        def show(*args):
            nonlocal vetoed
            if not current():
                vetoed = True
                return None
            if compact:
                # Keep both menus under the same handoff reservation. Recheck
                # the saved row, rights and all streams before the final menu.
                answer = _compact_track(dialog, args[0], streams, preferred, current, language=language)
            else:
                answer = dialog(*args)
            if track and type(answer) is int and 0 <= answer < len(streams):
                def accept(index):
                    nonlocal dispatched, vetoed
                    # Keep view and stream probes outside the capture lock.
                    # A terminal capture can still win after current() returns.
                    dispatched = (type(index) is int and index == answer and current()
                                  and callbacks._record_subtitle(player.selected, index))
                    vetoed = not dispatched
                    return dispatched
                player._accept = accept
            return answer

        if visible is not None:
            requests = source._visibility

            def bound_visibility():
                return current() and player.visibility is source._visibility is requests

            return menu._record_visibility(callbacks, visible, requests, bound_visibility)
        if not callable(dialog) or track and streams is None:
            # Spend a manual action under the same reservations even if
            # there is no stream fixture or local search service. Never
            # enumerate a different recording or open a fallback dialog.
            if not menu._lock.acquire(blocking=False):
                return 'busy'
            try:
                if not current():
                    return 'stale'
                selection = callbacks._selection
                result = selection._manual_subtitles(True, selection._attempt_id, selection._generation,
                                                      lambda: 'unavailable')
                return result if current() else 'stale'
            finally:
                menu._lock.release()
        if track:
            if not _bound(player):
                return 'stale'
            result = source._menu.select_subtitle(callbacks, show, requested=True, preferred=preferred)
        else:
            result = source._menu.search_local_subtitles(callbacks, show, requested=True)
        if vetoed or not current():
            return 'uncertain' if dispatched else 'stale'
        return result
    except Exception:
        return 'uncertain' if dispatched else 'unavailable'
    finally:
        if type(player) is TrackRecorder:
            player._accept = None
        source._lock.release()
