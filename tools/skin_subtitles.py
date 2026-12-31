"""Manual subtitle choices for the Home and Search local recorder."""
from dataclasses import dataclass

from tools.direct_selection import _title
from tools.native_tracks import _language, _snapshot
from tools.skin_source import SkinSource
from tools.widget_subtitles import TrackRecorder, _bound


@dataclass(frozen=True, slots=True)
class SubtitleView:
    state: str
    message: str = ''


# Leave external search, credentials and timing with Kodi.
# No message for Back or lost focus, especially over a different title.
_MESSAGES = {
    'selected': 'Check subtitle language and timing in Kodi.',
    'no_match': 'No matching subtitles found.',
    'login_required': 'Sign in through the Kodi subtitle service.',
    'quota': 'The subtitle service has reached its daily download limit.',
    'throttled': 'The subtitle service is limiting requests. Try again later.',
    'unavailable': 'Subtitle search is unavailable. Check the subtitle service in Kodi.',
}


def _compact_track(picker, labels, streams, preferred, attached):
    """Navigate a single guarded snapshot. Only the final reply names a stream."""
    codes = tuple(_language(value) or 'Unknown' for value in streams)
    hint = preferred.lower() if preferred else None

    def ask(options, focus):
        index = picker(options, focus)
        if index is None or type(index) is int and index == -1:
            return -1
        # An invalid visible index might be a valid index in the full menu.
        return index if type(index) is int and 0 <= index < len(options) else None

    start = 0
    if len(labels) > 10:
        ranges = []
        for offset in range(0, len(labels), 10):
            group = codes[offset:offset + 10]
            end = offset + len(group)
            span = f'Tracks {offset + 1}–{end}' if len(group) > 1 else f'Track {end}'
            ranges.append(f'{span} · {", ".join(dict.fromkeys(group))}')
        choice = ask(tuple(ranges), codes.index(hint) // 10 if hint in codes else 0)
        if choice is None or choice == -1:
            return choice
        if not attached():
            return -1
        start = choice * 10
    group = codes[start:start + 10]
    index = ask(labels[start:start + 10], group.index(hint) if hint in group else 0)
    return index if index is None or index == -1 else start + index


def select_subtitle(source, callbacks, picker, *, requested, preferred=None, compact=False):
    """Offer numbered embedded tracks on the original local recording only.

    The picker returns a zero-based index or -1 for Back. A recorded request
    cannot prove which track is visible. Never open external search here.
    """
    if requested is not True:
        return SubtitleView('ignored')
    if type(compact) is not bool:
        return SubtitleView('invalid')
    if type(source) is not SkinSource:
        return SubtitleView('stale')
    if not source._lock.acquire(blocking=False):
        return SubtitleView('busy')
    try:
        current = source._recording_guard(callbacks)
        if current is None or not current():
            return SubtitleView('stale')
        if type(source._recorder) is not TrackRecorder or not callable(picker):
            return SubtitleView('unavailable')
        # Use the handoff reservation while supplying the native control's
        # extra card guard and one-use recording hook.
        menu = source._menu
        if not menu._lock.acquire(blocking=False):
            return SubtitleView('busy')
        try:
            return _choose_track(source, callbacks, current, picker, preferred, compact)
        finally:
            menu._lock.release()
    except Exception:
        return SubtitleView('unavailable')
    finally:
        source._lock.release()


def _choose_track(source, callbacks, current, picker, preferred, compact):
    selection = callbacks._selection
    target = _title(selection._identity), selection._selected._fixture
    catalogue = source._track_catalogue
    if source._track_target != target:
        return SubtitleView('unavailable')
    player = source._recorder
    controls = source._menu._local.controls
    streams = _snapshot(player.tracks)
    requests = player.selected
    recorded = False

    def attached():
        # The final profile or cancellation probe may withdraw a stream.
        return (current() and source._menu._local.controls is controls
                and controls._selection is selection and source._track_target == target
                and (_title(selection._identity), selection._selected._fixture) == target and _bound(player)
                and source._track_catalogue is catalogue
                and (catalogue is None or catalogue.current(*target, player.tracks))
                and player.selected is requests and _snapshot(player.tracks) == streams)

    def prepare(choice):
        if player._accept is not None:
            return False

        def accept(index):
            nonlocal recorded
            # Only the append shares a lock with terminal capture.
            recorded = type(index) is int and index == choice and callbacks._record_subtitle(requests, index)
            return recorded

        player._accept = accept
        return True

    def choose(labels):
        if compact:
            return _compact_track(picker, labels, streams, preferred, attached)
        return picker(labels)

    try:
        if not attached():
            return SubtitleView('stale')
        result = controls.select_subtitle(choose, requested=True, preferred=preferred,
                                          guard=attached, prepare=prepare)
        if not attached() or result == 'uncertain':
            return SubtitleView('uncertain' if recorded else 'stale')
        return SubtitleView(result)
    except Exception:
        return SubtitleView('uncertain' if recorded else 'stale')
    finally:
        player._accept = None


def set_subtitle_visibility(source, callbacks, visible, *, requested):
    """Record a viewer's show or hide request without requiring an embedded track."""
    if requested is not True:
        return SubtitleView('ignored')
    if type(visible) is not bool:
        return SubtitleView('invalid')
    if type(source) is not SkinSource:
        return SubtitleView('stale')
    if not source._lock.acquire(blocking=False):
        return SubtitleView('busy')
    try:
        menu = source._menu
        current = source._recording_guard(callbacks)
        requests = source._visibility
        if current is None:
            return SubtitleView('stale')

        def attached():
            return current() and source._recorder.visibility is source._visibility is requests

        return SubtitleView(menu._record_visibility(callbacks, visible, requests, attached))
    finally:
        source._lock.release()


def search_subtitles(source, callbacks, open_dialog, *, requested):
    """Present a fixed result for one explicit request on the original recording.

    The synthetic dialog takes no arguments. Hold the Home reservation as well
    as the native dialog reservation so a stop can be delivered, but Back to
    Home cannot consume the return target until the dialog has closed.
    """
    if requested is not True:
        return SubtitleView('ignored')
    if type(source) is not SkinSource:
        return SubtitleView('stale')
    if not source._lock.acquire(blocking=False):
        return SubtitleView('busy')
    try:
        current = source._recording_guard(callbacks)
        if current is None or not current():
            return SubtitleView('stale')
        if not callable(open_dialog):
            return SubtitleView('unavailable', _MESSAGES['unavailable'])

        vetoed = False

        def show():
            nonlocal vetoed
            # The native file and ownership probes can pump a view change.
            vetoed = not current()
            return None if vetoed else open_dialog()

        result = source._menu.search_local_subtitles(callbacks, show, requested=True)
        if vetoed or not current():
            return SubtitleView('stale')
        return SubtitleView(result, _MESSAGES.get(result, ''))
    except Exception:  # Never display private recorder or fixture errors.
        return SubtitleView('unavailable', _MESSAGES['unavailable'])
    finally:
        source._lock.release()
