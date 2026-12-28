"""Offline direct-link rehearsal with a fabricated session and recording player."""
import re
import time

from tools.direct_selection import DirectSelection
from resources.lib.debrid_auth import AuthError
from resources.lib.debrid_client import DebridError, Download
from resources.lib.playback import PlaybackAttempt, PlaybackResult


def play_selected(selection, identity, generation, session, player, cancelled, *, clock=time.monotonic, _owner=None):
    """Keep the original result-only interface for standalone recording fixtures."""
    result, _ = play_selected_with_recovery(selection, identity, generation, session, player, cancelled,
                                            clock=clock, _owner=_owner)
    return result


def play_selected_with_recovery(selection, identity, generation, session, player, cancelled, *,
                                clock=time.monotonic, _owner=None):
    """Spend one confirmed selection before calling any injected dependency.

    Supply a session backed by memory responses only. The recorder receives
    (fixture_url, title, 0) and must acknowledge explicitly. Acceptance says
    nothing about AV start. There is no retry, fallback or implicit refresh.
    """
    if type(selection) is not DirectSelection:
        return PlaybackResult.INVALID_INPUT, None

    # Validate and dispatch the same snapshot even if a callback changes the UI.
    title = identity.copy() if type(identity) is dict else None
    source = selection.consume(title, generation, _owner=_owner)
    if source is None:
        return PlaybackResult.SOURCE_MISSING, None

    # Keep only a fixed classification for this call. A player exception
    # after resolution must never be mistaken for an uncertain provider POST.
    reason = 'failed'

    def resolve(link):
        nonlocal reason
        try:
            download = session.unrestrict(link, expected_generation=generation)
        except DebridError as error:
            reason = {'uncertain': 'uncertain', 'rate_limit': 'throttled',
                      'permission': 'permission', 'reauthenticate': 'reauth'}.get(error.kind, 'failed')
            raise
        except AuthError as error:
            reason = {('refresh_required',): 'refresh_required',
                      ('session_changed',): 'changed'}.get(error.args, 'failed')
            raise
        if (type(download) is not Download or type(download.url) is not str
                or not re.fullmatch(r'https://cdn\.example/[A-Za-z0-9_-]{1,64}(?:\.mp4|\.mkv)?',
                                    download.url)):
            raise ValueError('invalid_fixture')
        return download

    try:
        attempt = PlaybackAttempt(resolve, player, cancelled, session.current_generation,
                                  generation, clock=clock)
    except Exception:  # noqa: BLE001 - keep adapter details private
        return PlaybackResult.STATE_UNAVAILABLE, None
    result = attempt.run(title, source)
    return result, reason if result == PlaybackResult.RESOLVE_FAILED else None
