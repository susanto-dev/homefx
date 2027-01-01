"""Manual subtitle choices for the Home and Search local recorder."""
from dataclasses import dataclass

from tools.direct_selection import _title
from tools.native_tracks import _compact_track, _snapshot, _valid_track_filter
from tools.skin_source import SkinSource
from tools.skin_tracks import _same_streams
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


def select_subtitle(source, callbacks, picker, *, requested, preferred=None, compact=False, language=None):
    """Offer numbered embedded tracks on the original local recording only.

    The picker returns a zero-based index or -1 for Back. A recorded request
    cannot prove which track is visible. Never open external search here.
    """
    if requested is not True:
        return SubtitleView('ignored')
    if not _valid_track_filter(compact, language):
        return SubtitleView('invalid')
    if language is not None:
        language = language.lower()
    if type(source) is not SkinSource:
        return SubtitleView('stale')
    if not source._lock.acquire(blocking=False):
        return SubtitleView('busy')
    try:
        current = source._recording_guard(callbacks)
        if current is None or not current():
            return SubtitleView('stale')
        # Use the handoff reservation while supplying the native control's
        # extra card guard and one-use recording hook.
        menu = source._menu
        if not menu._lock.acquire(blocking=False):
            return SubtitleView('busy')
        try:
            return _choose_track(source, callbacks, current, picker, preferred, compact, language)
        finally:
            menu._lock.release()
    except Exception:
        return SubtitleView('unavailable')
    finally:
        source._lock.release()


def _choose_track(source, callbacks, current, picker, preferred, compact, language):
    selection = callbacks._selection
    target = _title(selection._identity), selection._selected._fixture
    catalogue = source._track_catalogue
    player = source._recorder
    if type(player) is not TrackRecorder or source._track_target != target or not callable(picker):
        streams = None
    else:
        try:
            streams = _snapshot(player.tracks)
        except ValueError:
            # A mutable fixture can become invalid after dispatch.
            streams = None
    if streams is None:
        # A manual action closes startup even if this file has no stream
        # fixture. Never enumerate a preceding recording's tracks.
        result = selection._manual_subtitles(True, selection._attempt_id, selection._generation,
                                              lambda: 'unavailable')
        return SubtitleView(result if current() else 'stale')
    controls = source._menu._local.controls
    requests = player.selected
    recorded = False

    def attached():
        # The final profile or cancellation probe may withdraw a stream.
        return (current() and source._menu._local.controls is controls
                and controls._selection is selection and source._track_target == target
                and (_title(selection._identity), selection._selected._fixture) == target and _bound(player)
                and source._track_catalogue is catalogue
                and (catalogue is None or catalogue.current(*target, player.tracks))
                and player.selected is requests and _same_streams(player.tracks, streams))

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
            return _compact_track(picker, labels, streams, preferred, attached, language=language)
        return picker(labels)

    try:
        if not attached():
            # A changed catalogue can invalidate the menu while the original
            # recording is still current. Manual intent still ends startup.
            if current():
                selection._manual_subtitles(True, selection._attempt_id, selection._generation,
                                            lambda: 'stale')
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

        vetoed = False

        def show():
            nonlocal vetoed
            # The native file and ownership probes can pump a view change.
            vetoed = not current()
            return None if vetoed or not callable(open_dialog) else open_dialog()

        result = source._menu.search_local_subtitles(callbacks, show, requested=True)
        if vetoed or not current():
            return SubtitleView('stale')
        return SubtitleView(result, _MESSAGES.get(result, ''))
    except Exception:  # Never display private recorder or fixture errors.
        return SubtitleView('unavailable', _MESSAGES['unavailable'])
    finally:
        source._lock.release()
