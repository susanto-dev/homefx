"""Explicit local subtitle controls for synthetic Video widget recordings."""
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
        self.selected.append(index)


_SETTER = TrackRecorder.setSubtitleStream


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
    player = source._local
    dispatched = vetoed = False
    try:
        if not source.active(callbacks):
            return 'stale'
        if not callable(dialog) or (track and type(player) is not TrackRecorder):
            return 'unavailable'
        original = player.getPlayingFile()
        streams = _snapshot(player.tracks) if track else None

        def current():
            # Origin validation may pump a stop, file change or stream refresh.
            return (source.active(callbacks) and player is source._local
                    and FixtureRecorder.getPlayingFile(player) == original
                    and (not track or (getattr_static(player, 'setSubtitleStream') is _SETTER
                                       and _snapshot(player.tracks) == streams)))

        def show(*args):
            nonlocal vetoed
            if not current():
                vetoed = True
                return None
            answer = dialog(*args)
            if track and type(answer) is int and 0 <= answer < len(streams):
                def accept(index):
                    nonlocal dispatched, vetoed
                    dispatched = type(index) is int and index == answer and current()
                    vetoed = not dispatched
                    return dispatched
                player._accept = accept
            return answer

        if track:
            if getattr_static(player, 'setSubtitleStream') is not _SETTER:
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
