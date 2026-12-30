"""Check a memory-backed provider session before asking for a synthetic source."""
import sys
from pathlib import Path

from tools.direct_restart import DirectRestart

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.debrid_auth import AuthError, RefreshDeferred
from resources.lib.debrid_client import Account, DebridError
from resources.lib.debrid_session import Session
from resources.lib.playback_events import _integer


def _interruption(cancelled):
    try:
        stop = cancelled()
    except Exception:  # noqa: BLE001 - cancellation failures are not provider responses
        return 'unavailable'
    if stop is False:
        return None
    return 'cancelled' if stop is True else 'unavailable'


def _status(session, cancelled, *, failed_generation=None):
    blocked = _interruption(cancelled)
    if blocked:
        return blocked, None
    status = session.status()
    # A local probe can pump cancellation even before a refresh is needed.
    blocked = _interruption(cancelled)
    if blocked:
        return blocked, None
    if type(status) is not dict or type(status.get('login')) is not str or status['login'] != 'idle':
        return 'unavailable', None
    state, generation = status.get('state'), status.get('generation')
    if type(state) is str:
        if failed_generation is not None and state in ('reauth', 'ready', 'refresh_required'):
            if not _integer(generation, 1):
                return 'unavailable', None
            if generation != failed_generation:
                return 'changed', None
        if state in ('disconnected', 'reauth'):
            return state, None
        if state in ('ready', 'refresh_required') and _integer(generation, 1):
            return state, generation
    return 'unavailable', None


def recheck(session, cancelled, generation):
    """Local guard only. Never refresh or resolve from a confirmation dialog."""
    try:
        blocked = _interruption(cancelled)
        if blocked:
            return blocked
        try:
            owner = session.current_generation()
        except AuthError as error:
            if error.args != ('session_changed',):
                raise
            owner = None  # Let status distinguish disconnect from replacement.

        # A slow ownership check may cross the refresh margin before expiry.
        state, current = _status(session, cancelled)
        if current is None:
            return state
        if (state != 'ready' or not _integer(generation, 1) or current != generation
                or not _integer(owner, 1) or owner != generation):
            return 'changed'

        # The post-status shutdown poll may have switched accounts. This
        # snapshot cannot reserve the grant. Resolution checks it again.
        latest = session.current_generation()
        blocked = _interruption(cancelled)
        if blocked:
            return blocked
        if not _integer(latest, 1) or latest != generation:
            return 'changed'
        # Another recording may have lost its acknowledgement during the
        # account read or confirmation without changing the grant. Do not
        # offer a blocked choice. The eventual submission checks again.
        if isinstance(session, DirectRestart):
            state = session.recovery(expected_generation=generation, cancelled=cancelled)
            if state != 'idle':
                return state if state in ('changed', 'cancelled') else 'unavailable'
        elif isinstance(session, Session):
            # current_generation permits an unexpired grant inside the
            # refresh margin. Confirmation requires readiness without refresh.
            state, current = _status(session, cancelled)
            if current is None:
                return state
            if state != 'ready' or current != generation:
                return 'changed'
            # The last poll can dispatch a disconnect. Match the restart
            # journal guard without invoking another clock or provider.
            session._ready_generation(generation)
        return 'ready'
    except AuthError as error:
        return 'changed' if error.args == ('session_changed',) else 'unavailable'
    except Exception:  # noqa: BLE001 - keep local state failures private
        return 'unavailable'


def check_account(session, cancelled):
    """Read once. A successful check permits confirmation, never establishes source rights.

    The account read can refresh a grant. Its result carries no generation, so
    discard it on any transition and let the viewer request another check.
    """
    try:
        state, generation = _status(session, cancelled)
        if generation is None:
            return state, None
        if state == 'ready':
            guard = recheck(session, cancelled, generation)
            if guard != 'ready':
                return guard, None
        else:
            # A grant can already be expired, so current_generation() cannot
            # establish its ownership. Recheck locally before allowing refresh.
            latest, current = _status(session, cancelled)
            if current is None:
                return latest, None
            if latest != state or current != generation:
                return 'changed', None
        try:
            if isinstance(session, DirectRestart):
                account = session.account(expected_generation=generation, cancelled=cancelled)
            else:
                account = session.account(expected_generation=generation)
        except AuthError as error:
            if error.args == ('cancelled',):
                return 'cancelled', None
            if (isinstance(error, RefreshDeferred)
                    or error.args in (('session_changed',), ('reauthentication_required',))):
                raise
            # A failed refresh can consume the grant even on a provider 429.
            # Consult durable local state once without replaying the exchange.
            recovery, current = _status(session, cancelled, failed_generation=generation)
            if current is None:
                return recovery, None
            raise
        if type(account) is not Account:
            return 'unavailable', None
        guard = recheck(session, cancelled, generation)
        if guard != 'ready':
            return guard, None
        return ('ready', generation) if state == 'ready' else ('changed', None)
    except DebridError as error:
        # The session has already applied any cooldown or disconnect.
        # Do not surface recovery advice to a viewer who left during GET.
        blocked = _interruption(cancelled)
        if blocked:
            return blocked, None
        if error.kind == 'rate_limit':
            return 'throttled', None
        if error.kind == 'reauthenticate':
            return 'reauth', None
    except AuthError as error:
        blocked = _interruption(cancelled)
        if blocked:
            return blocked, None
        if error.args == ('rate_limited',):
            return 'throttled', None
        if error.args == ('reauthentication_required',):
            return 'reauth', None
        if error.args == ('session_changed',):
            return 'changed', None
    except Exception:  # noqa: BLE001 - do not return private provider details
        return 'unavailable', None
    return 'unavailable', None
