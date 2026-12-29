"""Inactive provider session with durable refresh and account-generation guards.

Callers inject an already constructed store and request callbacks. Import and
construction create no profile, transport, account screen or player. Local
credential deletion is not service-side revocation or backup erasure.
"""
from threading import Lock
import time

from .debrid_auth import AuthError, DeviceLogin, RefreshDeferred, _cancelled, _number, _text, _wall, refresh
from .debrid_client import Client, DebridError, validate_url


class Session:
    """One invocation, sharing durable account state with other invocations.

    Read/resolution operations serialize within this object and fail on reentry.
    There is no cross-process resolution lock or rate limiter. Refresh ownership
    is durable in the injected store; a failed/abandoned exchange is never replayed.
    All callbacks must enforce transport timeouts and cancellation themselves.
    """
    def __init__(self, store, oauth_request, api_request, public_client_id,
                 clock=time.time, monotonic=time.monotonic, refresh_margin=60,
                 pending_response=None):
        if (not _text(public_client_id, 256) or not _number(refresh_margin, 0, 300)
                or not all(callable(value) for value in
                           (oauth_request, api_request, clock, monotonic))
                or (pending_response is not None and not callable(pending_response))):
            raise AuthError("invalid_session_configuration")
        self._store, self._oauth, self._api = store, oauth_request, api_request
        self._client_id, self._clock, self._monotonic = public_client_id, clock, monotonic
        self._margin, self._pending_response = refresh_margin, pending_response
        self._login = self._login_generation = None
        self._login_lock, self._operation_lock = Lock(), Lock()
        self._attempt_lock = Lock()
        self.data_revision = 0

    def __repr__(self):
        return "Session(<private provider account>)"

    def _attempt(self):
        # Pair the attempt with its generation without holding this lock
        # across a store transaction, clock or provider callback.
        with self._attempt_lock:
            return self._login, self._login_generation

    def status(self):
        """Local state only, with no credentials, codes, refresh or network."""
        login, generation = self._attempt()
        snapshot = self._store.snapshot()
        if login is not None and snapshot.generation != generation:
            self._drop_login(login)
            login = None
        state = snapshot.state
        if state == "ready":
            now = _wall(self._clock)
            # A refresh claim can remove the grant without changing generation.
            snapshot = self._ready_generation(snapshot.generation)
            if snapshot.tokens.expires_at <= now + self._margin:
                state = "refresh_required"
        if self._attempt()[0] is not login:
            raise AuthError("session_changed")
        return {"state": state, "generation": snapshot.generation,
                "login": login.state if login is not None else "idle"}

    def _owns_login(self, login, generation):
        # The store read may finish after local cancellation has committed.
        return (self._store.snapshot().generation == generation
                and self._attempt() == (login, generation))

    def _assert_login(self, expected_generation):
        login, generation = self._attempt()
        if expected_generation is not None and (
                type(expected_generation) is not int or expected_generation < 0
                or generation != expected_generation
                or not self._owns_login(login, generation)):
            raise AuthError("session_changed")
        return login, generation

    def begin_login(self, expected_generation=None):
        """Explicit replacement; stale confirmation cannot clear a newer account."""
        if not self._login_lock.acquire(blocking=False):
            raise AuthError("login_in_progress")
        try:
            previous = self._store.snapshot()
            if expected_generation is not None and (
                    type(expected_generation) is not int or expected_generation < 0
                    or previous.generation != expected_generation):
                raise AuthError("session_changed")
            if not self._store.disconnect(expected_generation=previous.generation):
                raise AuthError("session_changed")
            self._drop_login(self._attempt()[0])
            generation = previous.generation + 1

            def guarded_oauth(method, path, body):
                # The expiry clock may have pumped another session's disconnect.
                self._assert_login(generation)
                return self._oauth(method, path, body)

            login = DeviceLogin(guarded_oauth, self._client_id, self._monotonic,
                                self._clock, self._pending_response)
            with self._attempt_lock:
                self._login, self._login_generation = login, generation
            try:
                prompt = login.begin(cancelled=lambda: not self._owns_login(login, generation))
                if not self._owns_login(login, generation):
                    login.cancel()
                    return None
                # Issuance time counts against the device code lifetime.
                # Discard a terminal attempt even though no prompt was shown.
                if login.state == "expired":
                    raise AuthError("device_code_expired")
                return prompt
            except Exception as error:
                if isinstance(error, AuthError) and self._attempt()[0] is not login:
                    login.cancel()
                    return None
                self._drop_login(login)
                if isinstance(error, AuthError) and error.args == ("transport_error",):
                    # Another process can replace the account during issuance.
                    # Otherwise let the controller check shutdown and timeout.
                    if self._store.snapshot().generation != generation:
                        raise AuthError("session_changed") from None
                    raise AuthError("device_code_failed") from None
                raise
        finally:
            self._login_lock.release()

    def poll_login(self, cancelled=None, expected_generation=None):
        if not self._login_lock.acquire(blocking=False):
            raise AuthError("login_in_progress")
        login = generation = None
        try:
            login, generation = self._assert_login(expected_generation)
            if login is None:
                raise AuthError("login_not_started")

            def aborted():
                try:
                    requested = cancelled is not None and cancelled() is not False
                    return requested or not self._owns_login(login, generation)
                except Exception:
                    return True

            state = login.poll(cancelled=aborted)
            if not self._owns_login(login, generation):
                login.cancel()
                return "cancelled"
            if state == "authorized":
                credentials, tokens = login.credentials, login.tokens
                if not self._owns_login(login, generation):
                    login.cancel()
                    return "cancelled"
                if tokens.expires_at <= _wall(self._clock) + self._margin:
                    self.cancel_login(expected_generation=generation)
                    raise AuthError("invalid_token_response")
                if aborted():
                    self.cancel_login(expected_generation=generation)
                    return "cancelled"
                # The last shutdown probe can consume the remaining code lifetime.
                if login.expired():
                    if not self.cancel_login(expected_generation=generation):
                        return "cancelled"
                    return "expired"
                if not self._store.install(credentials, tokens,
                                           expected_generation=generation):
                    self.cancel_login(expected_generation=generation)
                    return "cancelled"
                # Installation advanced the durable generation. Do not attempt
                # another store write merely to erase in-memory grant material.
                self._drop_login(login)
            elif state != "pending":
                self.cancel_login(expected_generation=generation)
            return state
        except AuthError:
            if login is not None and self._attempt()[0] is login:
                if not self.cancel_login(expected_generation=generation):
                    # Ownership was already lost. Match the normal poll cancellation path.
                    return "cancelled"
            raise
        finally:
            self._login_lock.release()

    def login_timing(self, expected_generation=None):
        self._assert_login(expected_generation)
        self.status()
        login, _ = self._assert_login(expected_generation)
        if login is None:
            return {"state": "idle", "next_poll": None, "expires_at": None}
        prompt = login.prompt
        return {"state": login.state, "next_poll": login.next_poll,
                "expires_at": prompt.expires_at if prompt else None}

    def _drop_login(self, login):
        if login is None:
            return
        with self._attempt_lock:
            if self._login is login:
                self._login = self._login_generation = None
        login.cancel()

    def cancel_login(self, expected_generation=None):
        """Invalidate pending durable ownership before accepting cancellation.

        True means a concurrent installation using this attempt's generation can
        no longer commit. False means no matching pending ownership remained;
        an installation that already committed is not undone by this method.
        """
        login, generation = self._attempt()
        if (login is None or (expected_generation is not None and (
                type(expected_generation) is not int or expected_generation < 0
                or generation != expected_generation))):
            return False
        try:
            return self._store.disconnect(expected_generation=generation)
        finally:
            # Storage failure must not leave a completed grant for a later poll.
            self._drop_login(login)

    def disconnect(self, expected_generation=None):
        login, _ = self._attempt()
        if not self._store.disconnect(expected_generation=expected_generation):
            return False
        self._drop_login(login)
        self.data_revision += 1
        return True

    def _ready_generation(self, generation):
        snapshot = self._store.snapshot()
        if snapshot.state != "ready" or snapshot.generation != generation:
            raise AuthError("session_changed")
        return snapshot

    def _current(self, generation):
        now = _wall(self._clock)
        snapshot = self._ready_generation(generation)
        if snapshot.tokens.expires_at <= now:
            raise AuthError("session_changed")
        return snapshot

    def current_generation(self):
        """Local-only player guard; never refresh or contact a service.

        Call account() explicitly to prepare/refresh before capturing this value.
        A refresh changes generation, so an old playback attempt must be discarded.
        The eventual player adapter must enforce identity atomically at dispatch.
        """
        snapshot = self._store.snapshot()
        return self._current(snapshot.generation).generation

    def cache_key(self):
        """Alias of the local-only generation guard, not an implicit refresh."""
        return self.current_generation()

    def assert_current(self, generation):
        self._current(generation)

    def _ready(self, expected_generation):
        snapshot = self._store.snapshot()
        if expected_generation is not None and (
                type(expected_generation) is not int or snapshot.generation != expected_generation):
            raise AuthError("session_changed")
        if snapshot.state == "refreshing":
            raise AuthError("refresh_busy")
        if snapshot.state != "ready":
            raise AuthError("reauthentication_required")
        if snapshot.tokens.expires_at > _wall(self._clock) + self._margin:
            return snapshot
        claim = self._store.claim_refresh(snapshot.generation)
        if claim is None:
            current = self._store.snapshot()
            if current.generation == snapshot.generation and current.state == "refreshing":
                raise AuthError("refresh_busy")
            raise AuthError("session_changed")

        def stopped():
            current = self._store.snapshot()
            return current.generation != claim.generation or current.state != "refreshing"

        try:
            tokens = refresh(self._oauth, claim.credentials, claim.tokens.refresh_token,
                             clock=self._clock, cancelled=stopped)
            if tokens.expires_at <= _wall(self._clock) + self._margin:
                raise AuthError("invalid_token_response")
            if not self._store.complete_refresh(claim, tokens):
                raise AuthError("session_changed")
        except RefreshDeferred:
            # No socket opened. Consume this claim and invalidate old confirmations.
            # Only the unexpired owner may restore its original grant.
            if not self._store.complete_refresh(claim, claim.tokens):
                raise AuthError("session_changed") from None
            raise
        except Exception:
            # Claim expiry alone keeps its generation. A different generation
            # supersedes the old response, even if the transport failed.
            if (not self._store.fail_refresh(claim)
                    and self._store.snapshot().generation != claim.generation):
                raise AuthError("session_changed") from None
            raise
        return self._current(claim.generation + 1)

    def _resolution_snapshot(self, generation):
        if type(generation) is not int or not 0 <= generation < 2 ** 63:
            raise AuthError("session_changed")
        snapshot = self._current(generation)
        if snapshot.tokens.expires_at <= _wall(self._clock) + self._margin:
            # A margin check can run a replacement callback. Never recommend
            # refreshing the old grant when this choice no longer belongs to it.
            self._ready_generation(generation)
            raise AuthError("refresh_required")
        return snapshot

    def _execute(self, operation, link=None, *, expected_generation=None, cancelled=lambda: False):
        if not self._operation_lock.acquire(blocking=False):
            raise AuthError("action_in_progress")
        attempted = False
        local_refusal = None
        generation = None
        try:
            snapshot = (self._resolution_snapshot(expected_generation)
                        if operation == "unrestrict" else self._ready(expected_generation))
            generation = snapshot.generation

            def guarded_request(method, path, headers, body=None):
                nonlocal attempted, local_refusal
                if method == "POST":
                    try:
                        self._resolution_snapshot(generation)
                        if _cancelled(cancelled):
                            raise AuthError("cancelled")
                        # The margin clock and shutdown probe can both pump a
                        # replacement. Check durable ownership last.
                        self._ready_generation(generation)
                    except AuthError as error:
                        # Client treats callback failures as uncertain POSTs.
                        # Only these local checks prove dispatch never started.
                        local_refusal = error.args
                        raise
                    attempted = True
                    self.data_revision += 1
                else:
                    self._current(generation)
                response = self._api(method, path, headers, body)
                self._current(generation)
                return response

            client = Client(guarded_request, snapshot.tokens.access_token)
            try:
                if operation == "account":
                    result = client.account()
                elif operation == "downloads":
                    result = client.downloads()
                else:
                    result = client.unrestrict(link)
                self._current(generation)
                return result
            except DebridError as error:
                try:
                    self._current(generation)
                    if local_refusal is not None:
                        raise AuthError(*local_refusal) from None
                    if (error.kind == "reauthenticate"
                            and not self._store.disconnect(expected_generation=generation)):
                        raise AuthError("session_changed")
                except AuthError:
                    if attempted:
                        raise DebridError("uncertain") from None
                    raise
                raise
            except AuthError:
                if attempted:
                    raise DebridError("uncertain") from None
                raise
        finally:
            if attempted:
                self.data_revision += 1
            self._operation_lock.release()

    def account(self, *, expected_generation=None):
        """Optionally pin the starting grant before reading or claiming a refresh.

        A successful refresh rotates that grant. Recheck ownership before
        using the result for any previously prepared choice.
        """
        return self._execute("account", expected_generation=expected_generation)

    def downloads(self):
        return self._execute("downloads")

    def unrestrict(self, link, *, expected_generation, cancelled=lambda: False):
        """Resolve once under the confirmed generation, without implicit refresh.

        Prepare with account() before capturing the generation for playback.
        A stale or near-expiry session needs a new explicit attempt.
        Check cancellation before transport handoff, never to infer whether
        an issued request was processed.
        """
        return self._execute("unrestrict", validate_url(link),
                             expected_generation=expected_generation, cancelled=cancelled)
