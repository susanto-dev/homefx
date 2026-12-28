"""Inactive, injected account interaction; no Kodi UI or network construction.

The UI adapter implements confirm_replace(), show_code(code, url), close(), and
confirm_disconnect(). An optional confirm_reconnect() handles lost grants.
A False display result signals cancellation.
Disconnect prompts must describe provider-specific local cleanup.
Trakt also removes local list choices; Real-Debrid removes its local grant. Neither
promises remote revocation. wait(seconds) must advance the
injected monotonic clock and return a boolean cancellation signal. Requests themselves
must have transport timeouts: this controller cannot interrupt blocking I/O.
"""
from enum import Enum
from math import isfinite

from .trakt_auth import AuthError
from .debrid_auth import AuthError as DebridAuthError


class FlowResult(str, Enum):
    AUTHORIZED = "authorized"
    DISCONNECTED = "disconnected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    DENIED = "denied"
    USED = "used"
    INVALID = "invalid"
    FAILED = "failed"
    TIMEOUT = "timeout"
    SESSION_CHANGED = "session_changed"


class _Stopped(Exception):
    def __init__(self, result):
        self.result = result


def _signal(value):
    if type(value) is not bool:
        raise _Stopped(FlowResult.FAILED)
    return value


def _reading(clock):
    value = clock()
    # Use the provider sessions' monotonic range before starting a replacement.
    if type(value) not in (int, float) or not 0 <= value <= 10 ** 12:
        raise _Stopped(FlowResult.FAILED)
    return value


class AccountFlow:
    """An explicit interaction, with bounded waits and safe fixed outcomes.

    disconnect_callback must accept expected_generation and return False when
    that generation no longer matches. Library.disconnect provides this contract.
    Authorization means credentials were stored, not account/library verification
    or provider entitlement. The same generation/timing protocol supports Trakt
    and Real-Debrid; unknown provider refusal responses are never guessed pending.
    """
    def __init__(self, session, ui, wait, cancelled, clock, disconnect_callback,
                 max_seconds=600):
        if (isinstance(max_seconds, bool) or not isinstance(max_seconds, (int, float))
                or not isfinite(max_seconds) or not 1 <= max_seconds <= 1800):
            raise ValueError("invalid_flow_duration")
        self.session, self.ui = session, ui
        self.wait, self.cancelled, self.clock = wait, cancelled, clock
        self.disconnect_callback = disconnect_callback
        self.max_seconds = max_seconds

    def __repr__(self):
        return "AccountFlow(<private interaction>)"

    def connect(self):
        result = FlowResult.FAILED
        attempt = None
        opened = False
        try:
            previous = _reading(self.clock)
            deadline = previous + self.max_seconds

            def checkpoint():
                nonlocal previous
                if _signal(self.cancelled()):
                    raise _Stopped(FlowResult.CANCELLED)
                now = _reading(self.clock)
                if now < previous:
                    raise _Stopped(FlowResult.FAILED)
                previous = now
                if now >= deadline:
                    raise _Stopped(FlowResult.TIMEOUT)
                # Shutdown may have arrived while sampling the clock. Stop
                # before replacing a grant, displaying a code or polling.
                if _signal(self.cancelled()):
                    raise _Stopped(FlowResult.CANCELLED)
                return now

            status = self.session.status()
            generation = status["generation"]
            checkpoint()
            if status["state"] != "disconnected":
                confirm = self.ui.confirm_replace
                if status["state"] == "reauth":
                    confirm = getattr(self.ui, "confirm_reconnect", confirm)
                if not _signal(confirm()):
                    return FlowResult.CANCELLED
                checkpoint()
            if self.session.status()["generation"] != generation:
                return FlowResult.SESSION_CHANGED
            # begin_login removes the old grant. Include the confirmation and
            # final generation read in the budget before crossing that boundary.
            checkpoint()
            try:
                prompt = self.session.begin_login(expected_generation=generation)
            except (AuthError, DebridAuthError) as error:
                if error.args not in (("device_code_expired",), ("device_code_failed",)):
                    raise
                # A cancelled transport can surface as a failed issuance.
                checkpoint()
                if self.session.status()["generation"] != generation + 1:
                    raise _Stopped(FlowResult.SESSION_CHANGED) from None
                if error.args == ("device_code_failed",):
                    raise
                raise _Stopped(FlowResult.EXPIRED) from None
            if prompt is None:
                raise _Stopped(FlowResult.SESSION_CHANGED)
            # Ownership is acquired only after issuance succeeds for this generation.
            attempt = generation + 1

            def pending():
                timing = self.session.login_timing(expected_generation=attempt)
                now = checkpoint()
                if timing["state"] != "pending":
                    raise _Stopped(self._terminal(timing["state"]))
                if now >= timing["expires_at"]:
                    raise _Stopped(FlowResult.EXPIRED)
                return now, timing

            checkpoint()
            pending()
            opened = True
            if self.ui.show_code(prompt.user_code, prompt.verification_url) is False:
                raise _Stopped(FlowResult.CANCELLED)
            # A second limit protects against a broken/non-advancing scheduler.
            for _ in range(4000):
                now, timing = pending()
                if now >= timing["next_poll"]:
                    # Both sessions expect a boolean callback. Preserve the
                    # reason for stopping without sampling a broken clock again.
                    reason = None
                    def abort(expires_at=timing["expires_at"]):
                        nonlocal reason
                        try:
                            # The final install probe may run after the provider's
                            # last device-code expiry check.
                            if checkpoint() >= expires_at:
                                reason = FlowResult.EXPIRED
                        except _Stopped as stop:
                            reason = stop.result
                        return reason is not None
                    state = self.session.poll_login(cancelled=abort, expected_generation=attempt)
                    if state != "pending":
                        result = reason if state == "cancelled" and reason else self._terminal(state)
                        break
                else:
                    delay = min(1.0, timing["next_poll"] - now,
                                timing["expires_at"] - now, deadline - now)
                    if _signal(self.wait(delay)):
                        result = FlowResult.CANCELLED
                        break
                    if checkpoint() <= now:
                        break
        except _Stopped as stopped:
            result = stopped.result
        except (AuthError, DebridAuthError) as error:
            result = (FlowResult.SESSION_CHANGED if error.args == ("session_changed",)
                      else FlowResult.FAILED)
        except Exception:
            result = FlowResult.FAILED
        finally:
            if attempt is not None and result != FlowResult.AUTHORIZED:
                try:
                    self.session.cancel_login(expected_generation=attempt)
                except Exception:
                    result = FlowResult.FAILED
            if opened:
                try:
                    self.ui.close()
                except Exception:
                    # A UI cleanup failure must never undo committed credentials.
                    if result != FlowResult.AUTHORIZED:
                        result = FlowResult.FAILED
        return result

    @staticmethod
    def _terminal(state):
        try:
            return FlowResult(state) if state != "idle" else FlowResult.CANCELLED
        except ValueError:
            return FlowResult.FAILED

    def disconnect(self):
        try:
            generation = self.session.status()["generation"]
            if _signal(self.cancelled()) or not _signal(self.ui.confirm_disconnect()) or _signal(self.cancelled()):
                return FlowResult.CANCELLED
            if not _signal(self.disconnect_callback(expected_generation=generation)):
                return FlowResult.SESSION_CHANGED
            return FlowResult.DISCONNECTED
        except (AuthError, DebridAuthError) as error:
            return FlowResult.SESSION_CHANGED if error.args == ("session_changed",) else FlowResult.FAILED
        except Exception:
            return FlowResult.FAILED
