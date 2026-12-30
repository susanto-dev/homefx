"""Manual subtitle dialog rehearsal for the Home skin's local recorder."""
from dataclasses import dataclass

from tools.skin_source import SkinSource
from tools.source_grants import FixtureRecorder


@dataclass(frozen=True, slots=True)
class SubtitleView:
    state: str
    message: str = ''


# Leave the search, credentials, track selection and timing with Kodi.
# No message for Back or lost focus, especially over a different title.
_MESSAGES = {
    'selected': 'Check subtitle language and timing in Kodi.',
    'no_match': 'No matching subtitles found.',
    'login_required': 'Sign in through the Kodi subtitle service.',
    'quota': 'The subtitle service has reached its daily download limit.',
    'throttled': 'The subtitle service is limiting requests. Try again later.',
    'unavailable': 'Subtitle search is unavailable. Check the subtitle service in Kodi.',
}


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
        if not source.active(callbacks):
            return SubtitleView('stale')
        menu, binding = source._menu, source._return
        session = menu._local
        # Pin the dispatch-time reader even when another reports the same file.
        selection, recorder, reader, owner = callbacks._timer_binding
        fixture = selection._selected._fixture

        def current():
            # Rebuilding the card can pump a file change or shutdown after
            # the native checks. Only local observations follow cancellation.
            card = binding[1]
            try:
                if not source.active(callbacks) or source._cancelled() is not False:
                    return False
                if source._rows.revision is not card._revision or not source._rows._snapshot()._retains(card._row_id):
                    return False
            except Exception:
                return False
            return (source._return is binding and source._menu is menu and menu._local is session
                    and callbacks is source.local_callbacks and not callbacks.terminal_captured
                    and callbacks._selection is session.current is selection
                    and selection._session is owner and owner is not None and owner() is session
                    and source._recorder is session._player is selection._player is recorder
                    and type(recorder) is FixtureRecorder and selection._playing_file is session._playing_file is reader
                    and FixtureRecorder.getPlayingFile(recorder) == fixture)

        if not current():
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
