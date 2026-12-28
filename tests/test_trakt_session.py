"""Session tests use temporary profiles and synthetic responses only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addons/plugin.video.homefx"))
from resources.lib.trakt_auth import AuthError, LocalRefreshLimit, TokenSet
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_session import Session
from resources.lib.trakt_tokens import TokenStore


def token_response(suffix="new", created=1000):
    return Response(200, body={"access_token": "synthetic-access-" + suffix,
        "refresh_token": "synthetic-refresh-" + suffix, "token_type": "bearer",
        "created_at": created, "expires_in": 3600})


class SessionFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = TokenStore(self.temp.name)
        self.now, self.tick = [1000], [0]
        self.oauth_calls, self.api_calls = [], []
        self.oauth_reply = None
        self.api_reply = None

        def oauth(method, path, body):
            self.oauth_calls.append((method, path, body))
            if self.oauth_reply is not None:
                return self.oauth_reply(method, path, body)
            if path == "/oauth/device/code":
                return Response(200, body={"device_code": "synthetic-device",
                    "user_code": "DEMO", "verification_url": "https://trakt.tv/activate",
                    "interval": 5, "expires_in": 600})
            return token_response()

        def api(method, path, headers, body=None):
            self.api_calls.append((method, path, headers, body))
            return self.api_reply() if self.api_reply else Response(200, body={"limits": {}})

        self.session = Session(self.store, oauth, api, "synthetic-client",
                               "https://example.invalid/callback", clock=lambda: self.now[0],
                               monotonic=lambda: self.tick[0])

    def install(self, expires=5000):
        self.store.install(TokenSet("synthetic-access-old", "synthetic-refresh-old", expires))

    def replace_account_on_clock_read(self, stage):
        ticks = 0

        def clock():
            nonlocal ticks
            ticks += 1
            if ticks == stage:
                self.install()
            return 1000

        self.session._clock = clock


class DeviceLoginTests(SessionFixture):
    def begin_login_and_advance_to_poll(self):
        self.session.begin_login()
        self.tick[0] += 5

    def assert_login_interrupted(self, interrupt):
        self.begin_login_and_advance_to_poll()

        def reply(*args):
            interrupt()
            return token_response()

        self.oauth_reply = reply
        self.assertEqual(self.session.poll_login(), "cancelled")
        self.assertIsNone(self.store.snapshot().tokens)

    def test_login_poll_and_disconnect(self):
        self.install()
        prompt = self.session.begin_login()
        self.assertEqual(prompt.user_code, "DEMO")
        self.assertEqual(self.store.snapshot().state, "disconnected")
        self.assertEqual(self.session.poll_login(), "pending")
        self.tick[0] = 5
        self.assertEqual(self.session.poll_login(), "authorized")
        self.assertEqual(self.session.status()["state"], "ready")
        self.session.disconnect()
        self.assertIsNone(self.store.snapshot().tokens)

    def test_confirmed_login_and_disconnect_reject_stale_generation(self):
        self.install()
        stale = self.store.snapshot().generation
        self.install()
        self.session.begin_login()
        current = self.session.login_timing()
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.begin_login(expected_generation=stale)
        self.assertFalse(self.session.disconnect(expected_generation=stale))
        self.assertEqual(self.session.login_timing(), current)
        self.assertEqual(len(self.oauth_calls), 1)

    def test_failed_code_issuance_releases_only_its_own_attempt(self):
        def failed(*args):
            raise OSError("synthetic-private-error")
        self.oauth_reply = failed
        with self.assertRaises(AuthError):
            self.session.begin_login(expected_generation=0)
        self.assertEqual(self.session.login_timing()["state"], "idle")

    def test_expired_login_response_not_installed_and_config_is_required(self):
        self.begin_login_and_advance_to_poll()
        self.oauth_reply = lambda *args: token_response(created=1)
        self.now[0] = 5000
        with self.assertRaisesRegex(AuthError, "invalid_token_response"):
            self.session.poll_login()
        self.assertIsNone(self.store.snapshot().tokens)
        with self.assertRaisesRegex(AuthError, "invalid_client_identity"):
            Session(self.store, None, None, "synthetic-client", "")

    def test_login_timing_excludes_codes_and_cancellation_during_poll_blocks_install(self):
        self.session.begin_login()
        timing = self.session.login_timing()
        self.assertEqual(timing, {"state": "pending", "next_poll": 5, "expires_at": 600})
        self.tick[0] = 5
        cancelled = [False]
        def reply(*args):
            cancelled[0] = True
            return token_response()
        self.oauth_reply = reply
        self.assertEqual(self.session.poll_login(cancelled=lambda: cancelled[0]), "cancelled")
        self.assertEqual(self.store.snapshot().state, "disconnected")
        self.assertEqual(self.session.login_timing()["state"], "idle")

    def test_only_explicit_false_allows_poll_or_install(self):
        for signal in (None, 0, '', []):
            for after in (False, True):
                with self.subTest(signal=signal, after=after):
                    self.oauth_calls.clear()
                    self.begin_login_and_advance_to_poll()
                    def abort(after=after, signal=signal):
                        return False if after and len(self.oauth_calls) == 1 else signal
                    state = self.session.poll_login(cancelled=abort)
                    self.assertEqual(state, 'cancelled')
                    self.assertEqual(len(self.oauth_calls), 2 if after else 1)
                    self.assertEqual(self.store.snapshot().state, 'disconnected')
                    self.assertEqual(self.session.login_timing()['state'], 'idle')

    def test_cancel_during_login_callback_does_not_install_result(self):
        self.assert_login_interrupted(self.session.cancel_login)

    def test_reentrant_device_poll_cannot_exchange_the_same_code_twice(self):
        self.begin_login_and_advance_to_poll()
        attempt = self.store.snapshot().generation
        nested = []

        def reply(*args):
            self.oauth_reply = None
            try:
                nested.append(self.session.poll_login(expected_generation=attempt))
            except AuthError as error:
                nested.append(str(error))
            return token_response("outer")

        self.oauth_reply = reply
        outcome = self.session.poll_login()
        self.assertEqual([call[1] for call in self.oauth_calls], ["/oauth/device/code", "/oauth/device/token"])
        self.assertEqual(nested, ["login_in_progress"])
        self.assertEqual(outcome, "authorized")
        self.assertEqual(self.store.snapshot().tokens.access_token, "synthetic-access-outer")

    def test_overlapping_poll_is_busy_but_cancellation_and_replacement_remain_available(self):
        self.begin_login_and_advance_to_poll()
        entered, release = Event(), Event()

        def pending(*args):
            self.oauth_reply = None
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test deadline")
            return token_response("obsolete")

        self.oauth_reply = pending
        with ThreadPoolExecutor(max_workers=1) as pool:
            active = pool.submit(self.session.poll_login)
            try:
                self.assertTrue(entered.wait(3))
                with self.assertRaisesRegex(AuthError, "^login_in_progress$"):
                    self.session.poll_login()
                self.session.cancel_login()
                self.assertIsNotNone(self.session.begin_login())
            finally:
                release.set()
            self.assertEqual(active.result(timeout=3), "cancelled")
        self.assertIsNone(self.store.snapshot().tokens)
        self.assertEqual(self.session.login_timing()["state"], "pending")
        self.tick[0] += 5
        self.assertEqual(self.session.poll_login(), "authorized")
        self.assertEqual([call[1] for call in self.oauth_calls], ["/oauth/device/code", "/oauth/device/token"] * 2)

    def test_external_disconnect_during_login_callback_rejects_result(self):
        self.assert_login_interrupted(lambda: TokenStore(self.temp.name).disconnect())

    def test_new_login_replaces_old_attempt_without_old_result_winning(self):
        self.begin_login_and_advance_to_poll()
        def replace(method, path, body):
            self.oauth_reply = None
            self.session.begin_login()
            return token_response("old-attempt")
        self.oauth_reply = replace
        self.assertEqual(self.session.poll_login(), "cancelled")
        self.tick[0] = 10
        self.assertEqual(self.session.poll_login(), "authorized")
        self.assertEqual(self.store.snapshot().tokens.access_token, "synthetic-access-new")

    def test_unpinned_poll_cannot_cancel_a_replacement_during_ownership_check(self):
        self.begin_login_and_advance_to_poll()
        snapshot = self.store.snapshot

        def replace():
            self.store.snapshot = snapshot
            self.session.begin_login()
            return snapshot()

        self.store.snapshot = replace
        self.assertEqual(self.session.poll_login(), "cancelled")
        self.assertEqual(self.session.login_timing()["state"], "pending")
        self.assertEqual([call[1] for call in self.oauth_calls], ["/oauth/device/code"] * 2)

    def test_pinned_poll_rechecks_after_cancellation_callback(self):
        self.session.begin_login()
        attempt = self.store.snapshot().generation
        self.tick[0] = 5
        def replaced():
            self.session.begin_login()
            return False
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.poll_login(cancelled=replaced, expected_generation=attempt)
        self.assertEqual(self.session.login_timing()["state"], "pending")
        self.assertEqual([call[1] for call in self.oauth_calls],
                         ["/oauth/device/code", "/oauth/device/code"])
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.login_timing(expected_generation=attempt)


class LoginCommitTests(SessionFixture):
    def race_install(self, *, committed):
        self.session.begin_login()
        generation = self.store.snapshot().generation
        self.tick[0] = 5
        entered, release = Event(), Event()
        install = self.store.install

        def pause(tokens, expected_generation):
            if committed:
                result = install(tokens, expected_generation=expected_generation)
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test deadline")
            return result if committed else install(tokens, expected_generation=expected_generation)

        self.store.install = pause
        with ThreadPoolExecutor(max_workers=1) as pool:
            poll = pool.submit(self.session.poll_login, expected_generation=generation)
            try:
                self.assertTrue(entered.wait(3))
                accepted = self.session.cancel_login(expected_generation=generation)
            finally:
                release.set()
            outcome = poll.result(timeout=3)
        snapshot = TokenStore(self.temp.name).snapshot()
        self.assertEqual(snapshot.generation, generation + 1)
        self.assertEqual(self.session.login_timing()["state"], "idle")
        self.assertEqual([call[1] for call in self.oauth_calls], ["/oauth/device/code", "/oauth/device/token"])
        return accepted, outcome, snapshot

    def test_accepted_cancel_blocks_install_waiting_for_the_store(self):
        accepted, outcome, snapshot = self.race_install(committed=False)
        self.assertIs(accepted, True)
        self.assertEqual(outcome, "cancelled")
        self.assertEqual(snapshot.state, "disconnected")
        self.assertIsNone(snapshot.tokens)

    def test_cancel_after_commit_preserves_installed_grant(self):
        accepted, outcome, snapshot = self.race_install(committed=True)
        self.assertIs(accepted, False)
        self.assertEqual(outcome, "authorized")
        self.assertEqual(snapshot.state, "ready")
        self.assertEqual(snapshot.tokens.access_token, "synthetic-access-new")

    def test_only_matching_cancellation_can_end_a_replacement(self):
        self.session.begin_login()
        first = self.store.snapshot().generation
        self.assertIs(self.session.cancel_login(expected_generation=True), False)
        self.session.begin_login(expected_generation=first)
        second = first + 1
        for stale in (first, float(second)):
            self.assertIs(self.session.cancel_login(expected_generation=stale), False)
        self.assertEqual(self.session.login_timing(expected_generation=second)["state"], "pending")
        self.assertIs(self.session.cancel_login(expected_generation=second), True)
        self.assertIs(self.session.cancel_login(expected_generation=second), False)
        self.assertEqual(self.store.snapshot().generation, second + 1)

    def test_cancellation_cleanup_cannot_drop_a_login_started_after_commit(self):
        self.session.begin_login()
        disconnect = self.store.disconnect

        def replace(expected_generation):
            self.store.disconnect = disconnect
            accepted = disconnect(expected_generation=expected_generation)
            self.session.begin_login(expected_generation=expected_generation + 1)
            return accepted

        self.store.disconnect = replace
        self.assertIs(self.session.cancel_login(expected_generation=1), True)
        self.assertEqual(self.session.login_timing(expected_generation=3)["state"], "pending")

    def test_failed_cancellation_write_stops_polling_without_claiming_success(self):
        self.session.begin_login()

        def unavailable(**kwargs):
            raise AuthError("token_store_unavailable")

        self.store.disconnect = unavailable
        with self.assertRaisesRegex(AuthError, "^token_store_unavailable$"):
            self.session.cancel_login()
        self.assertEqual(self.session.login_timing()["state"], "idle")
        self.assertEqual(self.store.snapshot().generation, 1)


class SessionClockTests(SessionFixture):
    def check_clock_cancellation(self, pinned, stage):
        self.oauth_calls.clear()
        self.tick[0] = 0
        aborted = installing = False

        def tick():
            nonlocal aborted
            if (self.tick[0] and stage == "scheduler") or (installing and stage == "expiry"):
                aborted = True
            return self.tick[0]

        def wall():
            nonlocal installing, aborted
            installing = True
            if stage == "wall":
                aborted = True
            return 1000

        self.session._monotonic, self.session._clock = tick, wall
        self.session.begin_login()
        self.tick[0] = 5
        expected = self.store.snapshot().generation if pinned else None
        result = self.session.poll_login(cancelled=lambda: aborted, expected_generation=expected)
        self.assertEqual(result, "cancelled")
        self.assertEqual(len(self.oauth_calls), 1 if stage == "scheduler" else 2)
        self.assertIsNone(self.store.snapshot().tokens)
        self.assertEqual(self.session.login_timing()["state"], "idle")

    def test_abort_during_poll_scheduling_or_install_clock_blocks_next_step(self):
        for pinned in (False, True):
            for stage in ("scheduler", "wall", "expiry"):
                with self.subTest(pinned=pinned, stage=stage):
                    self.check_clock_cancellation(pinned, stage)

    def test_generation_change_inside_poll_clock_stops_device_token_request(self):
        def tick():
            if self.tick[0]:
                self.install()
            return self.tick[0]
        self.session._monotonic = tick
        self.session.begin_login()
        attempt = self.store.snapshot().generation
        self.tick[0] = 5
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.poll_login(expected_generation=attempt)
        self.assertEqual([call[1] for call in self.oauth_calls], ['/oauth/device/code'])
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-old')

    def test_device_deadline_includes_final_cancellation_check(self):
        self.session.begin_login()
        self.tick[0] = 5
        def abort():
            if len(self.oauth_calls) == 2:
                self.tick[0] = 600
            return False
        self.assertEqual(self.session.poll_login(cancelled=abort), 'expired')
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertEqual(self.session.login_timing()['state'], 'idle')

    def test_wall_clock_cannot_install_cancelled_token_or_erase_new_attempt(self):
        for replace in (False, True):
            with self.subTest(replace=replace):
                self.session.begin_login()
                self.tick[0] += 5
                def cancel(replace=replace):
                    if replace:
                        self.session.begin_login()
                    else:
                        self.session.cancel_login()
                    return 1000
                self.session._clock = cancel
                self.assertEqual(self.session.poll_login(), 'cancelled')
                self.assertEqual(self.store.snapshot().state, 'disconnected')
                self.assertEqual(self.session.login_timing()['state'], 'pending' if replace else 'idle')

    def test_bad_wall_clock_blocks_status_read_and_login_without_leaking_errors(self):
        def broken():
            raise RuntimeError('private clock detail')
        for clock in (lambda: float('nan'), lambda: False, broken):
            self.session._clock = clock
            self.install(expires=900)
            for check in (self.session.status, self.session.cache_key, lambda: self.session.read('settings')):
                with self.assertRaisesRegex(AuthError, '^invalid_session_clock$'):
                    check()
            self.assertEqual(self.api_calls + self.oauth_calls, [])
            self.session.begin_login()
            self.tick[0] += 5
            with self.assertRaisesRegex(AuthError, '^invalid_session_clock$'):
                self.session.poll_login()
            self.assertEqual(self.store.snapshot().state, 'disconnected')
            self.assertEqual(self.session.login_timing()['state'], 'idle')
            self.oauth_calls.clear()

    def test_clock_replacement_cannot_return_stale_generation_dispatch_or_read_result(self):
        for stage, action in ((1, self.session.status), (1, self.session.cache_key),
                              (2, lambda: self.session.read('settings')), (4, lambda: self.session.read('settings'))):
            with self.subTest(stage=stage, action=action):
                self.install()
                self.api_calls.clear()
                self.replace_account_on_clock_read(stage)
                with self.assertRaisesRegex(AuthError, '^session_changed$'):
                    action()
                self.assertEqual(len(self.api_calls), int(stage == 4))


class GuardedReadTests(SessionFixture):
    def test_pinned_read_neither_refreshes_nor_adopts_a_new_grant(self):
        self.install()
        generation = self.session.cache_key()
        self.now[0] = 4990
        with self.assertRaisesRegex(AuthError, "refresh_required"):
            self.session.read_for_view(generation, 0, "settings")
        self.install(expires=9000)
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.read_for_view(generation, 0, "list_items", "synthetic-owner", 7)
        self.assertEqual(self.oauth_calls, [])
        self.assertEqual(self.api_calls, [])

    def test_revision_change_during_first_page_blocks_remaining_pages(self):
        self.install()
        generation = self.session.cache_key()

        def first_page():
            self.session.data_revision += 1
            return Response(200, {"X-Pagination-Page-Count": "2"}, [{"rank": 1}])

        self.api_reply = first_page
        with self.assertRaisesRegex(ApiError, "data_changed"):
            self.session.read_for_view(generation, 0, "list_items", "me", 7)
        self.assertEqual(len(self.api_calls), 1)
        self.assertEqual(self.oauth_calls, [])

    def assert_invalid_reads_before_refresh(self, *requests):
        self.install(expires=1001)
        for operation, args in requests:
            with self.subTest(operation=operation, args=args), self.assertRaises(ApiError):
                self.session.read(operation, *args)
        self.assertEqual(self.oauth_calls, [])
        self.assertEqual(self.api_calls, [])

    def assert_stale_read_rejected(self, operation, args, body):
        def replace_account():
            self.install()
            return Response(200, body=body)

        self.api_reply = replace_account
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.read(operation, *args)

    def test_details_and_calendar_validate_before_refresh_and_guard_stale_results(self):
        self.assert_invalid_reads_before_refresh(
            ("movie_details", (True,)), ("episode_details", (7, 1, 0)),
            ("calendar_shows", ("2026-02-30",)), ("calendar_shows", ("2026-11-13", 32)))
        self.install()
        self.api_reply = lambda: Response(200, body=[])
        self.assertEqual(self.session.read("calendar_shows", "2026-11-13")["entries"], [])
        self.assert_stale_read_rejected("movie_details", (9,), {"ids": {"trakt": 9}, "title": "Movie"})

    def test_series_validation_precedes_refresh_and_reads_reject_account_change(self):
        self.assert_invalid_reads_before_refresh(
            ("show_seasons", (True,)), ("show_progress", (7, "true")),
            ("season_episodes", (7, True)), ("season_episodes", (2 ** 63, 1)))
        self.install()
        self.api_reply = lambda: Response(200, body=[])
        self.assertEqual(self.session.read("show_seasons", 7), {"show_id": 7, "seasons": []})
        self.assert_stale_read_rejected("show_seasons", (7,), [])

    def test_metadata_operations_are_guarded_reads(self):
        self.install()
        self.api_reply = lambda: Response(200, body=[])
        self.assertEqual(self.session.read("search_titles", "Synthetic", "show"), [])
        self.assertEqual(self.session.read("related_movies", 10), [])
        self.assertEqual(len(self.api_calls), 2)
        self.assert_stale_read_rejected("related_movies", (10,), [])

    def test_bad_metadata_query_never_refreshes_expired_session(self):
        self.assert_invalid_reads_before_refresh(("search_titles", ("\n",)), ("related_movies", (True,)))

    def test_watched_snapshot_read_is_guarded_by_account_generation(self):
        self.install()
        self.api_reply = lambda: Response(200, body=[
            {"plays": 1, "movie": {"ids": {"trakt": 10}}}])
        self.assertEqual(self.session.read("watched_movies"), (10,))
        self.assertEqual(self.api_calls[-1][1], "/users/me/watched/movies")
        def changed():
            self.store.install(TokenSet("synthetic-other", "synthetic-other-refresh", 5000))
            return Response(200, body=[])
        self.api_reply = changed
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.read("watched_movies")

    def test_read_result_discarded_if_other_invocation_disconnects(self):
        self.install()
        def disconnect():
            TokenStore(self.temp.name).disconnect()
            return Response(200, body={"private": "synthetic account data"})
        self.api_reply = disconnect
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.read("settings")
        self.assertEqual(len(self.api_calls), 1)


class SessionRefreshTests(SessionFixture):
    def test_status_never_refreshes_and_session_construction_has_no_io(self):
        class NoStore:
            def __getattr__(self, name):
                raise AssertionError("constructor must not access store")
        Session(NoStore(), None, None, "synthetic-client", "https://example.invalid/callback")
        self.install(expires=1001)
        self.assertEqual(self.session.status()["state"], "refresh_required")
        self.assertEqual(self.oauth_calls, [])
        self.assertEqual(self.api_calls, [])
        self.assertNotIn("synthetic", repr(self.session))

    def test_fresh_read_does_not_refresh(self):
        self.install()
        self.assertEqual(self.session.read("settings"), {"limits": {}})
        self.assertEqual(len(self.oauth_calls), 0)
        self.assertEqual(self.api_calls[0][2]["Authorization"], "Bearer synthetic-access-old")

    def test_expired_token_rotates_once_before_read(self):
        self.install(expires=900)
        self.session.read("settings")
        self.session.read("settings")
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual(self.oauth_calls[0][1], "/oauth/token")
        self.assertEqual(self.api_calls[0][2]["Authorization"], "Bearer synthetic-access-new")
        self.assertEqual(self.store.snapshot().generation, 2)

    def test_busy_refresh_and_ambiguous_refresh_do_not_read_or_retry(self):
        self.install(expires=900)
        self.store.claim_refresh(1)
        with self.assertRaisesRegex(AuthError, "refresh_busy"):
            self.session.read("settings")
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.install(expires=900)
        def timeout(*args):
            raise OSError("synthetic-secret-transport-detail")
        self.oauth_reply = timeout
        for _ in range(2):
            with self.assertRaisesRegex(AuthError, "reauthentication_required"):
                self.session.read("settings")
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual(self.api_calls, [])

    def test_replacement_during_refresh_does_not_prompt_for_another_login(self):
        replacement = TokenSet("synthetic-other-access", "synthetic-other-refresh", 9000)
        for outcome, reply in (("success", token_response()), ("throttled", Response(429)),
                               ("local cooldown", LocalRefreshLimit(7))):
            with self.subTest(outcome=outcome):
                self.install(expires=900)
                self.oauth_calls.clear()
                self.api_calls.clear()

                def replace(*args):
                    TokenStore(self.temp.name).install(replacement)
                    return reply

                self.oauth_reply = replace
                with self.assertRaisesRegex(AuthError, "^session_changed$"):
                    self.session.read("settings")
                self.assertEqual(self.store.snapshot().tokens, replacement)
                self.assertEqual(self.api_calls, [])

                # Only a new explicit read may use the winning login.
                self.assertEqual(self.session.read("settings"), {"limits": {}})
                self.assertEqual(len(self.oauth_calls), 1)
                self.assertEqual(len(self.api_calls), 1)
                self.assertEqual(self.api_calls[0][2]["Authorization"], "Bearer synthetic-other-access")

    def replace_during_cleanup(self):
        disconnect = self.store.disconnect

        def race(expected_generation):
            other = TokenStore(self.temp.name)
            other.install(TokenSet("synthetic-other-access", "synthetic-other-refresh", 9000))
            return disconnect(expected_generation=expected_generation)

        self.store.disconnect = race

    def test_replacement_during_read_401_cleanup_invalidates_only_the_read(self):
        self.install()
        self.api_reply = lambda: Response(401)
        self.replace_during_cleanup()
        with self.assertRaisesRegex(AuthError, "^session_changed$"):
            self.session.read("settings")
        self.assertEqual(self.store.snapshot().tokens.access_token, "synthetic-other-access")
        self.assertEqual(len(self.api_calls), 1)
        self.assertEqual(self.oauth_calls, [])

    def test_replacement_during_expired_refresh_cleanup_prevents_read_and_retry(self):
        self.install(expires=900)
        self.now[0] = 4600  # The synthetic refresh grant expires at 1000 + 3600.
        self.replace_during_cleanup()
        with self.assertRaisesRegex(AuthError, "^session_changed$"):
            self.session.read("settings")
        self.assertEqual(self.store.snapshot().tokens.access_token, "synthetic-other-access")
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual(self.api_calls, [])

    def test_401_disconnects_without_retry_and_old_401_preserves_new_login(self):
        self.install()
        self.api_reply = lambda: Response(401)
        with self.assertRaisesRegex(ApiError, "reauthenticate"):
            self.session.read("settings")
        self.assertEqual(len(self.api_calls), 1)
        self.assertEqual(self.store.snapshot().state, "disconnected")
        self.install()
        def switch_account():
            self.store.install(TokenSet("synthetic-other-access", "synthetic-other-refresh", 5000))
            return Response(401)
        self.api_reply = switch_account
        with self.assertRaisesRegex(AuthError, "session_changed"):
            self.session.read("settings")
        self.assertEqual(self.store.snapshot().tokens.access_token, "synthetic-other-access")


class SessionMutationTests(SessionFixture):
    def setUp(self):
        super().setUp()
        self.writes = []
        self.write_reply = None
        def mutation(*args):
            self.writes.append(args)
            return self.write_reply() if self.write_reply else Response(200, body={
                'added': {'movies': 1, 'episodes': 0},
                'updated': {'movies': 0, 'episodes': 0}, 'not_found': {}})
        self.session._mutation = mutation

    def mark(self):
        from datetime import datetime, timezone
        return self.session.mutate('mark_watched', 'movie', 11,
                                   datetime(2026, 11, 12, tzinfo=timezone.utc),
                                   expected_generation=self.store.snapshot().generation)

    def test_account_change_in_pre_dispatch_clock_prevents_offline_write(self):
        self.install()
        self.replace_account_on_clock_read(2)
        result = self.mark()
        self.assertEqual((result.outcome, result.reason), ('failed', 'session_changed'))
        self.assertEqual(self.writes, [])
        self.assertEqual(self.session.data_revision, 0)

    def test_disabled_and_invalid_actions_do_not_refresh_or_write(self):
        from resources.lib.trakt_client import ListRef
        self.install(expires=900)
        with self.assertRaisesRegex(ApiError, 'invalid_action'):
            self.session.mutate('add_movie_to_list', ListRef(7, 'other', 'Liked', False), 11, expected_generation=1)
        self.session._mutation = None
        self.assertEqual(self.mark().reason, 'writes_disabled')
        self.assertEqual(self.writes + self.oauth_calls, [])
        self.assertEqual(self.session.data_revision, 0)

    def test_owned_list_confirmation_cannot_move_to_a_replacement_account(self):
        from resources.lib.trakt_client import ListRef
        self.install()
        generation = self.session.cache_key()
        args = ('add_movie_to_list', ListRef(7, 'me', 'Synthetic', True), 11)
        with self.assertRaises(TypeError):
            self.session.mutate(*args)
        for invalid in (True, 1.0, '1', None, -1, 2 ** 63):
            with self.assertRaisesRegex(AuthError, '^session_changed$'):
                self.session.mutate(*args, expected_generation=invalid)
        self.store.install(TokenSet('synthetic-replacement', 'synthetic-new-refresh', 5000))
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.mutate(*args, expected_generation=generation)
        self.assertEqual(self.writes + self.oauth_calls, [])
        self.assertEqual(self.session.data_revision, 0)
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-replacement')

    def test_refresh_requires_a_new_confirmation_before_write(self):
        self.install(expires=1060)
        with self.assertRaisesRegex(AuthError, '^refresh_required$'):
            self.mark()
        self.assertEqual(self.writes + self.oauth_calls, [])
        self.session.read('settings')
        self.assertEqual(self.mark().outcome, 'confirmed')
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.writes[0][2]['Authorization'], 'Bearer synthetic-access-new')
        self.assertEqual(self.session.data_revision, 2)

    def test_uncertain_write_is_not_retried_or_installed_as_watched(self):
        self.install()
        before = self.store.snapshot()
        def timeout():
            raise OSError('synthetic-private-response')
        self.write_reply = timeout
        self.assertEqual(self.mark().outcome, 'uncertain')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.session.data_revision, 2)
        self.assertEqual(self.store.snapshot(), before)

    def test_stale_success_or_401_does_not_claim_or_disconnect_new_account(self):
        for status in (200, 401):
            self.install()
            def switch():
                self.store.install(TokenSet('synthetic-replacement', 'synthetic-new-refresh', 5000))
                return Response(status)
            self.write_reply = switch
            result = self.mark()
            self.assertEqual((result.outcome, result.reason), ('uncertain', 'session_changed'))
            self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-replacement')
        self.assertEqual(len(self.writes), 2)
        self.assertEqual(self.session.data_revision, 4)

    def test_current_401_disconnects_once_and_does_not_retry(self):
        self.install()
        self.write_reply = lambda: Response(401)
        result = self.mark()
        self.assertEqual(result.reason, 'reauthenticate')
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.session.data_revision, 2)

    def test_pending_action_rejects_reads_and_nested_mutation_then_clears(self):
        self.install()
        for uncertain in (False, True):
            def pending():
                for action in (lambda: self.session.read('settings'), self.session.cache_key, self.mark):
                    with self.assertRaisesRegex(AuthError, '^action_in_progress$'):
                        action()
                self.assertEqual(self.api_calls, [])
                if uncertain:
                    raise OSError('synthetic lost response')
                return Response(200, body={
                    'added': {'movies': 1, 'episodes': 0},
                    'updated': {'movies': 0, 'episodes': 0}, 'not_found': {}})
            self.write_reply = pending
            prior_revision = self.session.data_revision
            result = self.mark()
            self.assertEqual(result.outcome, 'uncertain' if uncertain else 'confirmed')
            self.assertEqual(self.session.data_revision, prior_revision + 2)
            self.assertFalse(self.session._mutation_pending)
            self.session.read('settings')
            self.assertEqual(len(self.api_calls), 1)
            self.api_calls.clear()
        self.assertEqual(len(self.writes), 2)

    def test_overlapping_reader_is_rejected_without_waiting_for_callback(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        self.install()
        entered, finish = Event(), Event()
        def pending():
            entered.set()
            if not finish.wait(3):
                raise AssertionError('Test did not release callback')
            raise OSError('synthetic lost response')
        self.write_reply = pending
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.mark)
            try:
                self.assertTrue(entered.wait(3))
                with self.assertRaisesRegex(AuthError, '^action_in_progress$'):
                    self.session.read('settings')
                with self.assertRaisesRegex(AuthError, '^action_in_progress$'):
                    self.mark()
            finally:
                finish.set()
            self.assertEqual(future.result(timeout=3).outcome, 'uncertain')
        self.session.read('settings')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(len(self.api_calls), 1)
        self.assertEqual(self.session.data_revision, 2)
