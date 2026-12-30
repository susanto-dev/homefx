"""Manual subtitle dialog rehearsal for the Home skin's local recorder."""
from dataclasses import dataclass

from tools.skin_source import SkinSource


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
