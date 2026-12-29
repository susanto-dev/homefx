"""Offline direct-link rehearsal with a fabricated session and recording player."""
import re
import time

from tools.direct_selection import DirectSelection
from tools.native_playback import _blocked_owner, _playback_interruption
from resources.lib.debrid_auth import AuthError
from resources.lib.debrid_client import DebridError, Download
from resources.lib.playback import PlaybackAttempt, PlaybackResult, _seconds


class _AttemptClock:
    """Track one resolution budget across setup without retaining the session."""

    def __init__(self, clock, maximum=float("inf")):
        self._clock, self._maximum = clock, maximum
        self._started = self._last = None

    def __call__(self):
        now = self._clock()
        if not _seconds(now, self._maximum) or (self._last is not None and now < self._last):
            raise ValueError('invalid_clock')
        if self._started is None:
            self._started = now
        self._last = now
        return now

    def expired(self):
        return self._last - self._started >= 60


def _playback_owner(session):
    """Translate a lost grant into a mismatch for the generic playback guards."""
    def read():
        try:
            return session.current_generation()
        except AuthError as error:
            if error.args != ('session_changed',):
                raise
            # DirectSelection requires a positive generation. Zero can never
            # authorize playback and carries no identity for a replacement.
            return 0

    return read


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
    blocked = None

    def resolution_blocked():
        nonlocal blocked
        blocked = _playback_interruption(cancelled)
        return blocked is not None

    def resolve(link):
        nonlocal reason
        # Check after the attempt clock and again inside the provider session
        # after grant validation, without inventing a provider error.
        if resolution_blocked():
            raise ValueError('resolution_blocked')
        try:
            download = session.unrestrict(link, expected_generation=generation, cancelled=resolution_blocked)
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

    def standalone_dispatch(url, metadata, resume):
        nonlocal blocked
        blocked = _blocked_owner(cancelled, owner, generation)
        if blocked is None:
            # A slow ownership check can exhaust the attempt. The clock read
            # itself can pump a cancellation or account switch.
            try:
                clock()
                blocked = (PlaybackResult.EXPIRED if clock.expired()
                           else _blocked_owner(cancelled, owner, generation))
            except Exception:
                blocked = PlaybackResult.STATE_UNAVAILABLE
        if blocked is not None:
            return False
        return player(url, metadata, resume)

    # Session dispatch checks after observer setup. Leave invalid callbacks
    # unwrapped so PlaybackAttempt rejects them before any resolution.
    dispatch = standalone_dispatch if _owner is None and callable(player) else player
    if _owner is None and callable(clock):
        clock = _AttemptClock(clock)
    try:
        owner = _playback_owner(session)
        attempt = PlaybackAttempt(resolve, dispatch, cancelled, owner, generation, clock=clock)
    except Exception:  # noqa: BLE001 - keep adapter details private
        return PlaybackResult.STATE_UNAVAILABLE, None
    result = attempt.run(title, source)
    if blocked is not None:
        return blocked, None
    # PlaybackAttempt samples its last clock after checking the account.
    # A switch in that callback cannot undo an already issued dispatch.
    if result == PlaybackResult.ACCEPTED and _blocked_owner(cancelled, owner, generation) is not None:
        return PlaybackResult.START_UNCERTAIN, None
    return result, reason if result == PlaybackResult.RESOLVE_FAILED else None
