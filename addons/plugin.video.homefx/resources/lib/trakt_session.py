"""Inactive account coordinator; construction performs no network or storage I/O.

Callers supply a private token store and request callbacks. This module neither
constructs a transport nor enables an account screen. A new login disconnects the
previous local account; server-side revocation remains a separate user action.
"""
import time
from threading import Lock

from .trakt_auth import AuthError, DeviceLogin, _number, _text, refresh_tokens
from .trakt_client import search_arguments, metadata_id, progress_arguments, season_arguments, episode_arguments, calendar_arguments, ApiError, Client
from .trakt_actions import ActionResult, MutationClient, prepare


class Session:
    """Coordinate one invocation while checking the shared store generation.

    No request is automatically repeated after an authentication error. Read
    results from a generation changed during the request are discarded. Callers
    must still cancel outstanding network I/O through their transport callback.
    """
    READS = frozenset(("lists", "list_items", "paused", "show_progress",
                       "season_episodes", "show_seasons", "settings", "watched_movies", "search_titles", "related_movies", "movie_details", "episode_details", "calendar_shows"))

    def __init__(self, store, oauth_request, api_request, client_id, redirect_uri,
                 clock=time.time, monotonic=time.monotonic, refresh_margin=60,
                 mutation_request=None):
        if not _text(client_id, 256) or not _text(redirect_uri, 2048):
            raise AuthError("invalid_client_identity")
        if not _number(refresh_margin, 0, 300):
            raise AuthError("invalid_session_configuration")
        self._store = store
        self._oauth = oauth_request
        self._api = api_request
        self._mutation = mutation_request
        self.data_revision = 0
        self._mutation_pending = False
        self._mutation_lock = Lock()
        self._client_id = client_id
        self._redirect_uri = redirect_uri
        self._clock, self._monotonic = clock, monotonic
        self._margin = refresh_margin
        self._poll_lock = Lock()
        self._attempt_lock = Lock()
        self._login = None
        self._login_generation = None

    def __repr__(self):
        return "Session(<private account>)"

    def _now(self):
        try:
            now = self._clock()
            if not _number(now, 0, 10 ** 12):
                raise ValueError()
            return now
        except Exception:
            raise AuthError("invalid_session_clock") from None

    def _attempt(self):
        # Keep the login and its generation paired. Never hold this lock over
        # a store transaction, clock sample or provider callback.
        with self._attempt_lock:
            return self._login, self._login_generation

    def _drop_login(self, login):
        """Discard only this local attempt when durable ownership has ended."""
        if login is None:
            return
        with self._attempt_lock:
            if self._login is login:
                self._login, self._login_generation = None, None
        login.cancel()

    def status(self):
        """Read local status only; never refresh or expose tokens/device codes."""
        login, generation = self._attempt()
        snapshot = self._store.snapshot()
        if login is not None and snapshot.generation != generation:
            self._drop_login(login)
            login = None
        state = snapshot.state
        if state == "ready":
            now = self._now()
            self._current(snapshot.generation)
            if snapshot.tokens.expires_at <= now + self._margin:
                state = "refresh_required"
        return {"state": state, "generation": snapshot.generation,
                "login": login.state if login is not None else "idle"}

    def begin_login(self, expected_generation=None):
        """Start an explicit account replacement and return a redacted prompt."""
        prior = self._store.snapshot()
        if expected_generation is not None and (
                type(expected_generation) is not int or prior.generation != expected_generation):
            raise AuthError("session_changed")
        if not self._store.disconnect(expected_generation=prior.generation):
            raise AuthError("session_changed")
        expected = prior.generation + 1

        def guarded_oauth(method, path, body):
            # A scheduling callback can replace this attempt before token dispatch.
            self._assert_login_generation(expected)
            return self._oauth(method, path, body)

        login = DeviceLogin(guarded_oauth, self._client_id, self._monotonic)
        with self._attempt_lock:
            if self._login_generation is not None and self._login_generation > expected:
                raise AuthError("session_changed")
            previous = self._login
            self._login, self._login_generation = login, expected
        if previous is not None:
            previous.cancel()
        try:
            prompt = login.begin()
        except Exception:
            self._drop_login(login)
            if self._store.snapshot().generation != expected:
                raise AuthError("session_changed") from None
            raise
        if self._login is not login or self._store.snapshot().generation != expected:
            self._drop_login(login)
            return None
        if login.state == "expired":
            self._drop_login(login)
            raise AuthError("device_code_expired")
        return prompt

    def _assert_login_generation(self, expected_generation):
        login, generation = self._attempt()
        if expected_generation is not None and (
                type(expected_generation) is not int or generation != expected_generation
                or self._store.snapshot().generation != expected_generation):
            raise AuthError("session_changed")
        return login, generation

    def poll_login(self, cancelled=None, expected_generation=None):
        """Allow one poll per session, without blocking cancellation or replacement."""
        if not self._poll_lock.acquire(blocking=False):
            raise AuthError("login_in_progress")
        try:
            return self._poll_login(cancelled, expected_generation)
        finally:
            self._poll_lock.release()

    def _poll_login(self, cancelled, expected_generation):
        login, expected = self._assert_login_generation(expected_generation)
        if login is None:
            raise AuthError("login_not_started")
        if self._store.snapshot().generation != expected:
            self._drop_login(login)
            return "cancelled"
        def aborted():
            try:
                return cancelled is not None and cancelled() is not False
            except Exception:
                return True

        cancelled_before = aborted()
        self._assert_login_generation(expected_generation)
        if cancelled_before:
            self.cancel_login(expected_generation=expected)
            return "cancelled"
        state = login.poll(cancelled=aborted if cancelled is not None else None)
        self._assert_login_generation(expected_generation)
        cancelled_after = state == "cancelled" or aborted()
        self._assert_login_generation(expected_generation)
        if cancelled_after:
            self.cancel_login(expected_generation=expected)
            return "cancelled"
        if self._login is not login or self._store.snapshot().generation != expected:
            self._drop_login(login)
            return "cancelled"
        if state == "authorized":
            try:
                now = self._now()
                expired = login.expired()
                cancelled_at_install = aborted()
                # The final UI cancellation probe can itself consume the
                # remaining code lifetime. Keep the ownership veto last.
                if cancelled is not None and not cancelled_at_install and not expired:
                    expired = login.expired()
                self._assert_login_generation(expected_generation)
                if self._login is not login or cancelled_at_install:
                    return "cancelled"
                if expired:
                    return "expired"
                if login.tokens.expires_at <= now + self._margin:
                    raise AuthError("invalid_token_response")
                if not self._store.install(login.tokens, expected_generation=expected):
                    return "cancelled"
            finally:
                # No store write after a successful install. A failed one has
                # already returned and the poll lock excludes another installer.
                self._drop_login(login)
        return state

    def login_timing(self, expected_generation=None):
        """Public monotonic scheduling data; contains no codes or credentials."""
        self._assert_login_generation(expected_generation)
        self.status()
        login, _ = self._assert_login_generation(expected_generation)
        if login is None:
            return {"state": "idle", "next_poll": None, "expires_at": None}
        prompt = login.prompt
        return {"state": login.state, "next_poll": login.next_poll,
                "expires_at": prompt.expires_at if prompt else None}

    def cancel_login(self, expected_generation=None):
        """Return True only if cancellation wins the race with token install."""
        login, generation = self._attempt()
        if login is None or (expected_generation is not None and (
                type(expected_generation) is not int or generation != expected_generation)):
            return False
        # Both install and disconnect advance the same durable generation.
        try:
            return self._store.disconnect(expected_generation=generation)
        finally:
            self._drop_login(login)

    def disconnect(self, expected_generation=None):
        login, _ = self._attempt()
        if not self._store.disconnect(expected_generation=expected_generation):
            return False
        self._drop_login(login)
        return True

    def _current(self, generation):
        snapshot = self._store.snapshot()
        if snapshot.generation != generation or snapshot.state != "ready":
            raise AuthError("session_changed")
        return snapshot

    def _clear_failed_grant(self, generation):
        if not self._store.disconnect(expected_generation=generation):
            raise AuthError("session_changed")

    def _ready(self):
        if self._mutation_pending:
            raise AuthError("action_in_progress")
        snapshot = self._store.snapshot()
        if snapshot.state == "refreshing":
            raise AuthError("refresh_busy")
        if snapshot.state != "ready":
            raise AuthError("reauthentication_required")
        if snapshot.tokens.expires_at <= self._now() + self._margin:
            try:
                refreshed = refresh_tokens(self._store, self._oauth, self._client_id,
                                           self._redirect_uri, snapshot.generation)
            except AuthError as error:
                # A failed refresh claim describes only its original grant.
                # Do not request another login for a replacement account.
                if (error.args == ("reauthentication_required",)
                        and self._store.snapshot().generation != snapshot.generation):
                    raise AuthError("session_changed") from None
                raise
            if refreshed is None:
                current = self._store.snapshot()
                if current.state == "refreshing":
                    raise AuthError("refresh_busy")
                raise AuthError("session_changed")
            snapshot = self._current(snapshot.generation + 1)
            if snapshot.tokens.expires_at <= self._now() + self._margin:
                self._clear_failed_grant(snapshot.generation)
                raise AuthError("reauthentication_required")
        return snapshot

    def cache_key(self):
        """Usable account generation; may refresh once, never returns a token."""
        generation = self._ready().generation
        self._current(generation)
        return generation

    def assert_current(self, generation):
        """Validate a cached/read result immediately before returning it."""
        now = self._now()
        snapshot = self._current(generation)
        if snapshot.tokens.expires_at <= now:
            raise AuthError("session_changed")

    def read_for_view(self, generation, revision, operation, *args):
        """Read only under the prepared view, without refreshing or replacing its grant."""
        return self._read(operation, args, (generation, revision))

    def read(self, operation, *args):
        return self._read(operation, args, None)

    def _read(self, operation, args, expected_view):
        if not isinstance(operation, str) or operation not in self.READS:
            raise ApiError("unsupported_operation")
        if operation == "search_titles":
            search_arguments(*args)
        elif operation in {"related_movies", "show_seasons", "movie_details"}:
            metadata_id(*args)
        elif operation == "show_progress":
            progress_arguments(*args)
        elif operation == "season_episodes":
            season_arguments(*args)
        if operation == "episode_details":
            episode_arguments(*args)
        elif operation == "calendar_shows":
            calendar_arguments(*args)

        def check_revision():
            if expected_view is not None:
                revision = expected_view[1]
                if type(revision) is not int or revision != self.data_revision:
                    raise ApiError("data_changed") from None

        if expected_view is None:
            snapshot = self._ready()
        else:
            snapshot = self._pinned_snapshot(expected_view[0])
            check_revision()
        generation = snapshot.generation

        def check():
            self.assert_current(generation)
            check_revision()

        def guarded_request(method, path, headers, body=None):
            check()
            response = self._api(method, path, headers, body)
            check()
            return response

        client = Client(guarded_request, self._client_id, snapshot.tokens.access_token)
        try:
            result = getattr(client, operation)(*args)
            check()
            return result
        except ApiError as error:
            # A late 401 must not disconnect an account installed in the meantime.
            if error.kind == "reauthenticate":
                self._clear_failed_grant(generation)
            else:
                self._current(generation)
                # Client wraps exceptions raised inside its transport callback.
                check_revision()
            raise

    def _pinned_snapshot(self, generation):
        if self._mutation_pending:
            raise AuthError("action_in_progress")
        if type(generation) is not int or not 0 <= generation < 2 ** 63:
            raise AuthError("session_changed")
        now = self._now()
        snapshot = self._current(generation)
        if snapshot.tokens.expires_at <= now + self._margin:
            raise AuthError("refresh_required")
        return snapshot

    def mutate(self, operation, *args, expected_generation):
        """An explicit single write; failures/uncertainty are never replayed.

        Pin the generation of the view confirmed by the user. Refresh through
        reads before confirmation. Never refresh or switch accounts for a write.
        No callback is configured by default. History writes are not idempotent;
        callers must reconcile an uncertain outcome before attempting another.
        data_revision changes at both attempt and completion, even when the result
        is lost. Reads and nested writes are refused while a callback is pending.
        """
        request = prepare(operation, *args)
        if self._mutation is None:
            return ActionResult('failed', 'writes_disabled')
        snapshot = self._pinned_snapshot(expected_generation)
        generation = snapshot.generation
        attempted = [False]
        blocked = [False]

        def guarded_request(method, path, headers, body=None):
            if not self._mutation_lock.acquire(blocking=False):
                blocked[0] = True
                raise AuthError('action_in_progress')
            try:
                self._pinned_snapshot(generation)
                attempted[0] = True
                self._mutation_pending = True
                self.data_revision += 1
                try:
                    return self._mutation(method, path, headers, body)
                finally:
                    self.data_revision += 1
                    self._mutation_pending = False
            finally:
                self._mutation_lock.release()

        client = MutationClient(guarded_request, self._client_id, snapshot.tokens.access_token)
        result = client.execute(request)
        if not attempted[0]:
            return ActionResult('failed', 'action_in_progress' if blocked[0] else 'session_changed')
        try:
            self.assert_current(generation)
        except AuthError:
            return ActionResult('uncertain', 'session_changed')
        if result.reason == 'reauthenticate':
            self._store.disconnect(expected_generation=generation)
        return result
