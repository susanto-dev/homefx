"""Offline direct-link rehearsal with a fabricated session and recording player."""
import re
import time

from tools.direct_selection import DirectSelection
from resources.lib.debrid_client import Download
from resources.lib.playback import PlaybackAttempt, PlaybackResult


def play_selected(selection, identity, generation, session, player, cancelled, *, clock=time.monotonic, _owner=None):
    """Spend one confirmed selection before calling any injected dependency.

    Supply a session backed by memory responses only. The recorder receives
    (fixture_url, title, 0) and must acknowledge explicitly. Acceptance says
    nothing about AV start. There is no retry, fallback or implicit refresh.
    """
    if type(selection) is not DirectSelection:
        return PlaybackResult.INVALID_INPUT

    # Validate and dispatch the same snapshot even if a callback changes the UI.
    title = identity.copy() if type(identity) is dict else None
    source = selection.consume(title, generation, _owner=_owner)
    if source is None:
        return PlaybackResult.SOURCE_MISSING

    def resolve(link):
        download = session.unrestrict(link, expected_generation=generation)
        if (type(download) is not Download or type(download.url) is not str
                or not re.fullmatch(r'https://cdn\.example/[A-Za-z0-9_-]{1,64}(?:\.mp4|\.mkv)?',
                                    download.url)):
            raise ValueError('invalid_fixture')
        return download

    try:
        attempt = PlaybackAttempt(resolve, player, cancelled, session.current_generation,
                                  generation, clock=clock)
    except Exception:  # noqa: BLE001 - keep adapter details private
        return PlaybackResult.STATE_UNAVAILABLE
    return attempt.run(title, source)
