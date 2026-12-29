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
        menu, binding, account = source._menu, source._return, source._account

        def attached():
            # A new profile can share the generation and even the same file.
            # Keep anonymous recordings anonymous through the entire dialog.
            return (source._menu is menu and source._return is binding
                    and (account is None or type(account) is str)
                    and type(source._account) is type(menu._resume_account) is type(account)
                    and source._account == menu._resume_account == account)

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

        def current():
            # Origin validation may pump a stop, file change or stream refresh.
            if not attached() or resolve() is not player or FixtureRecorder.getPlayingFile(player) != original:
                return False
            try:
                return (not track or _bound(player) and _snapshot(player.tracks) == streams) and attached()
            except ValueError:
                return False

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
