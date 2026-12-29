"""Embedded subtitle choice and local-only search for synthetic Video widget recordings."""
from inspect import getattr_static

from tools.native_tracks import _snapshot
from tools.source_grants import FixtureRecorder


class TrackRecorder(FixtureRecorder):
    """A mutable stream fixture. Only an armed, still-authorized choice can append."""

    def __init__(self, tracks):
        super().__init__()
        _snapshot(tracks)
        self.tracks = tracks
        self.selected = []
        self._accept = None

    def getAvailableSubtitleStreams(self):
        return self.tracks

    def setSubtitleStream(self, index):
        accept, self._accept = self._accept, None
        if accept is None or not accept(index):
            raise ValueError('stale_subtitle_choice')


_GETTER = TrackRecorder.getAvailableSubtitleStreams
_SETTER = TrackRecorder.setSubtitleStream


def _bound(player):
    return (getattr_static(player, 'getAvailableSubtitleStreams') is _GETTER
            and getattr_static(player, 'setSubtitleStream') is _SETTER)


def select_subtitle(source, callbacks, picker, *, requested, preferred=None):
    """Rehearse one embedded track choice. No automatic search or second attempt."""
    return _manual(source, callbacks, picker, requested, track=True, preferred=preferred)


def search_subtitles(source, callbacks, open_dialog, *, requested):
    """A simulated Kodi dialog receives no arguments. Return only a fixed status."""
    return _manual(source, callbacks, open_dialog, requested, track=False)


def _manual(source, callbacks, dialog, requested, *, track, preferred=None):
    from tools.widget_source import WidgetSource

    if requested is not True:
        return 'ignored'
    if type(source) is not WidgetSource:
        return 'stale'
    if not source._lock.acquire(blocking=False):
        return 'busy'

    def resolve():
        if track:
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
            if track and type(source._local) is FixtureRecorder and source.active(callbacks) and attached():
                return 'unavailable'
            return 'stale'
        if not callable(dialog):
            return 'unavailable'
        original = FixtureRecorder.getPlayingFile(player)
        streams = _snapshot(player.tracks) if track else None

        if callbacks is source.local_callbacks:
            def connected():
                return callbacks is source.local_callbacks and player is source._local is menu._local._player
        elif callbacks is source.media_callbacks:
            def connected():
                return callbacks is source.media_callbacks and player is source._media is menu._media_player
        else:
            def connected():
                return (callbacks is source.cloud_callbacks
                        and player is source._sink is menu._cloud_fixture.player is source._cloud.player)

        def unchanged():
            try:
                return (attached() and not callbacks.terminal_captured
                        and FixtureRecorder.getPlayingFile(player) == original
                        and (not track or _bound(player) and _snapshot(player.tracks) == streams)
                        and attached() and connected() and not callbacks.terminal_captured)
            except ValueError:
                return False

        def current():
            # The last generation probe in resolve can withdraw a saved
            # row. A second view check can itself pump a stop or reorder
            # the streams again. Reject changes on either side of it.
            return (attached() and resolve() is player and unchanged()
                    and binding[1].valid() and not source._stopped() and unchanged())

        def show(*args):
            nonlocal vetoed
            if not current():
                vetoed = True
                return None
            answer = dialog(*args)
            if track and type(answer) is int and 0 <= answer < len(streams):
                def accept(index):
                    nonlocal dispatched, vetoed
                    # Keep view and stream probes outside the capture lock.
                    # A terminal capture can still win after current() returns.
                    dispatched = (type(index) is int and index == answer and current()
                                  and callbacks._record_track(player.selected, index))
                    vetoed = not dispatched
                    return dispatched
                player._accept = accept
            return answer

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
