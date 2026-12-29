"""Provider sessions use real temporary stores and fabricated network responses."""
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx'))
from resources.lib.account_flow import AccountFlow, FlowResult
from resources.lib.debrid_auth import AuthError, Credentials, Tokens, VERIFY_URL
from resources.lib.debrid_client import DebridError, Response
from resources.lib.debrid_session import Session
from resources.lib.debrid_store import CredentialStore


class SessionFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = temporary.name
        self.now, self.tick = [1000], [0]
        self.store = CredentialStore(self.directory, clock=lambda: self.now[0], claim_ttl=30)
        self.oauth_calls, self.api_calls = [], []
        self.oauth_hook = self.api_hook = None
        self.bound = Credentials('synthetic-bound', 'synthetic-user-secret')
        self.session = self.make_session(self.store)

    def make_session(self, store):
        return Session(store, self.oauth, self.api, 'synthetic-public',
                       clock=lambda: self.now[0], monotonic=lambda: self.tick[0])

    def token_response(self, expires_in=3600):
        return Response(200, body=dict(access_token='synthetic-new-access',
            refresh_token='synthetic-new-refresh', token_type='Bearer', expires_in=expires_in))

    def oauth(self, method, path, body):
        self.oauth_calls.append((method, path, body))
        if self.oauth_hook:
            return self.oauth_hook(method, path, body)
        if path.endswith('/device/code'):
            return Response(200, body=dict(device_code='synthetic-device', user_code='DEMO',
                interval=5, expires_in=60, verification_url=VERIFY_URL))
        if path.endswith('/device/credentials'):
            return Response(200, body=dict(client_id=self.bound.client_id,
                                           client_secret=self.bound.client_secret))
        return self.token_response()

    def api(self, method, path, headers, body):
        self.api_calls.append((method, path, headers, body))
        if self.api_hook:
            return self.api_hook(method, path, headers, body)
        if path == '/rest/1.0/user':
            return Response(200, body=dict(type='premium', premium=3600,
                                           expiration='2030-01-01T00:00:00Z'))
        if path.startswith('/rest/1.0/downloads'):
            return Response(200, {'X-Total-Count': '0'}, [])
        return Response(200, body=dict(id='demo', filename='invented.mp4', filesize=100,
                                      download='https://cdn.example/private-demo'))

    def install(self, expires=5000, suffix='old'):
        self.store.install(self.bound, Tokens('synthetic-access-' + suffix,
                                             'synthetic-refresh-' + suffix, expires))

    def reopen_store(self):
        return CredentialStore(self.directory, clock=lambda: self.now[0])

    def begin_poll(self):
        self.session.begin_login()
        self.tick[0] = 5


class DeviceLoginTests(SessionFixture):
    def test_login_commits_user_bound_credentials_and_clears_memory(self):
        self.session.begin_login(expected_generation=0)
        self.assertEqual(self.session.login_timing(expected_generation=1),
                         dict(state='pending', next_poll=5, expires_at=60))
        self.assertEqual(self.session.poll_login(expected_generation=1), 'pending')
        self.tick[0] = 5
        self.assertEqual(self.session.poll_login(expected_generation=1), 'authorized')
        snapshot = self.reopen_store().snapshot()
        self.assertEqual(snapshot.credentials, self.bound)
        self.assertEqual(snapshot.tokens.access_token, 'synthetic-new-access')
        self.assertEqual(snapshot.generation, 2)
        self.assertEqual(self.session.login_timing()['state'], 'idle')
        self.assertEqual(len(self.oauth_calls), 3)

    def test_stale_confirmation_preserves_new_account_and_pending_login(self):
        self.install()
        stale = self.store.snapshot().generation
        self.session.begin_login()
        timing = self.session.login_timing()
        with self.assertRaisesRegex(AuthError, 'session_changed'):
            self.session.begin_login(expected_generation=stale)
        self.assertFalse(self.session.disconnect(expected_generation=stale))
        self.assertEqual(self.session.login_timing(), timing)
        self.assertEqual(len(self.oauth_calls), 1)

    def assert_pending_login_survives(self, generation):
        self.assertEqual(self.reopen_store().snapshot().generation, generation)
        self.assertEqual(self.session.login_timing(expected_generation=generation)['state'], 'pending')
        self.assertEqual([path for _, path, _ in self.oauth_calls], ['/oauth/v2/device/code'] * 2)
        self.tick[0] = 5
        self.assertEqual(self.session.poll_login(expected_generation=generation), 'authorized')
        self.assertEqual(self.reopen_store().snapshot().generation, generation + 1)
        self.assertEqual(len(self.oauth_calls), 4)
        self.assertEqual(self.api_calls, [])

    def test_local_cancellation_during_final_device_code_guard_blocks_dispatch(self):
        snapshot = self.store.snapshot
        issuing = []

        def delayed():
            previous = snapshot()
            if self.session._login is not None:
                issuing.append(previous.generation)
                # The second read guards the request after the initial abort check.
                if len(issuing) == 2:
                    self.store.snapshot = snapshot
                    self.session.cancel_login(expected_generation=previous.generation)
            return previous

        self.store.snapshot = delayed
        self.assertIsNone(self.session.begin_login())
        self.assertEqual(issuing, [1, 1])
        self.assertEqual(self.session.status(), dict(state='disconnected', generation=2, login='idle'))
        self.assertEqual(self.oauth_calls + self.api_calls, [])

    def test_delayed_status_cannot_cancel_a_new_device_login(self):
        self.session.begin_login()
        snapshot = self.store.snapshot

        def delayed():
            previous = snapshot()
            self.store.snapshot = snapshot
            self.session.begin_login(expected_generation=previous.generation)
            return previous

        self.store.snapshot = delayed
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.status()
        self.assert_pending_login_survives(2)

    def test_disconnect_cleanup_cannot_cancel_login_started_after_commit(self):
        self.session.begin_login()
        disconnect = self.store.disconnect

        def delayed(**kwargs):
            committed = disconnect(**kwargs)
            self.store.disconnect = disconnect
            self.session.begin_login(expected_generation=2)
            return committed

        self.store.disconnect = delayed
        self.assertTrue(self.session.disconnect())
        self.assert_pending_login_survives(3)

    def test_new_account_during_token_response_survives_old_login(self):
        self.begin_poll()
        def hook(method, path, body):
            if path.endswith('/credentials'):
                return Response(200, body=dict(client_id='synthetic-bound', client_secret='synthetic-secret'))
            self.install(suffix='replacement')
            return self.token_response()
        self.oauth_hook = hook
        self.assertEqual(self.session.poll_login(), 'cancelled')
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')

    def test_other_session_disconnect_during_final_poll_clock_blocks_oauth_dispatch(self):
        other = self.make_session(self.reopen_store())
        for step, last_tick in [('credentials', 2), ('token', 4)]:
            with self.subTest(step=step):
                self.oauth_calls.clear()
                self.session.begin_login()
                generation = self.store.snapshot().generation
                ticks = []

                def clock(ticks=ticks, last_tick=last_tick, generation=generation):
                    ticks.append(5)
                    if len(ticks) == last_tick:
                        other.disconnect(expected_generation=generation)
                    return 5

                self.session._login._clock = clock
                self.assertEqual(self.session.poll_login(expected_generation=generation), 'cancelled')
                expected = ['/oauth/v2/device/code']
                if step == 'token':
                    expected.append('/oauth/v2/device/credentials')
                self.assertEqual([path for _, path, _ in self.oauth_calls], expected)
                self.assertEqual(self.store.snapshot().state, 'disconnected')
                self.assertEqual(self.store.snapshot().generation, generation + 1)
                self.assertIsNone(self.store.snapshot().tokens)
                self.assertEqual(self.session.login_timing()['state'], 'idle')

    def test_login_callbacks_cannot_reenter_and_poll_replacement(self):
        self.begin_poll()
        def cancelled():
            with self.assertRaisesRegex(AuthError, 'login_in_progress'):
                self.session.poll_login()
            with self.assertRaisesRegex(AuthError, 'login_in_progress'):
                self.session.begin_login()
            return False
        self.assertEqual(self.session.poll_login(cancelled=cancelled), 'authorized')
        self.assertEqual(len(self.oauth_calls), 3)

    def test_stale_pinned_poll_does_not_touch_new_attempt(self):
        self.session.begin_login()
        old = self.store.snapshot().generation
        self.session.begin_login(expected_generation=old)
        with self.assertRaisesRegex(AuthError, 'session_changed'):
            self.session.poll_login(expected_generation=old)
        self.assertEqual(self.session.login_timing()['state'], 'pending')
        self.assertEqual(len(self.oauth_calls), 2)


class LoginCancellationTests(SessionFixture):
    def test_invalid_cancellation_probe_cannot_authorize_or_install(self):
        self.begin_poll()
        self.assertEqual(self.session.poll_login(cancelled=lambda: None), 'cancelled')
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertIsNone(self.store.snapshot().tokens)

    def test_shutdown_during_expiry_clock_skips_the_next_oauth_request(self):
        for stage, checks, expected in (('credentials', 2, 1), ('token', 4, 2)):
            with self.subTest(stage=stage):
                self.oauth_calls.clear()
                self.tick[0] = 0
                self.begin_poll()
                readings = []

                def clock(ticks=readings):
                    ticks.append(5)
                    return 5

                self.session._login._clock = clock

                def cancelled(ticks=readings, limit=checks):
                    return len(ticks) >= limit

                self.assertEqual(self.session.poll_login(cancelled=cancelled), 'cancelled')
                self.assertEqual(len(self.oauth_calls), expected)
                self.assertEqual(self.session.login_timing()['state'], 'idle')
                self.assertEqual(self.reopen_store().snapshot().state, 'disconnected')

    def test_storage_failure_cannot_reoffer_a_grant_after_failed_cleanup(self):
        self.begin_poll()
        login = self.session._login
        with patch.object(self.store, 'install', side_effect=AuthError('store_unavailable')), \
                patch.object(self.store, 'disconnect', side_effect=AuthError('store_unavailable')):
            with self.assertRaisesRegex(AuthError, 'store_unavailable'):
                self.session.poll_login()
        self.assertIsNone(login.credentials)
        self.assertIsNone(login.tokens)
        self.assertEqual(self.session.login_timing()['state'], 'idle')
        with self.assertRaisesRegex(AuthError, 'login_not_started'):
            self.session.poll_login()
        self.assertEqual(self.reopen_store().snapshot().state, 'disconnected')
        self.assertEqual(len(self.oauth_calls), 3)
        self.session.begin_login()
        self.tick[0] += 5
        self.assertEqual(self.session.poll_login(), 'authorized')
        self.assertEqual(len(self.oauth_calls), 6)

    def test_cancellation_after_token_response_cannot_install(self):
        self.begin_poll()
        cancelled = [False]
        def hook(method, path, body):
            if path.endswith('/credentials'):
                return Response(200, body=dict(client_id='synthetic-bound', client_secret='synthetic-secret'))
            cancelled[0] = True
            return self.token_response()
        self.oauth_hook = hook
        self.assertEqual(self.session.poll_login(cancelled=lambda: cancelled[0]), 'cancelled')
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertIsNone(self.store.snapshot().tokens)
        self.assertEqual(self.session.login_timing()['state'], 'idle')

    def cancel_at_install(self, *, committed):
        self.begin_poll()
        generation = self.store.snapshot().generation
        entered, release = threading.Event(), threading.Event()
        original = self.store.install
        outcomes, errors = [], []

        def pause():
            entered.set()
            if not release.wait(3):
                raise TimeoutError('synthetic test deadline')

        def paused_install(*args, **kwargs):
            if not committed:
                pause()
            result = original(*args, **kwargs)
            if committed:
                pause()
            return result

        self.store.install = paused_install

        def poll():
            try:
                outcomes.append(self.session.poll_login(expected_generation=generation))
            except Exception as error:
                errors.append(error)

        thread = threading.Thread(target=poll)
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            accepted = self.session.cancel_login(expected_generation=generation)
            if not committed:
                self.assertEqual(self.store.snapshot().generation, generation + 1)
        finally:
            release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        return accepted, outcomes

    def test_accepted_cancel_invalidates_installation_waiting_at_store_boundary(self):
        accepted, outcomes = self.cancel_at_install(committed=False)
        self.assertTrue(accepted)
        self.assertEqual(outcomes, ['cancelled'])
        reopened = self.reopen_store().snapshot()
        self.assertEqual(reopened.state, 'disconnected')
        self.assertIsNone(reopened.credentials)
        self.assertIsNone(reopened.tokens)

    def test_cancel_after_installation_commit_is_not_reported_as_accepted(self):
        accepted, outcomes = self.cancel_at_install(committed=True)
        self.assertFalse(accepted)
        self.assertEqual(outcomes, ['authorized'])
        self.assertEqual(self.store.snapshot().state, 'ready')
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-new-access')


class SessionRefreshTests(SessionFixture):
    def test_refresh_rotates_persisted_pair_once_and_preserves_bound_credentials(self):
        self.install(expires=1050)
        self.assertEqual(self.session.account().type, 'premium')
        self.assertEqual(len(self.oauth_calls), 1)
        form = self.oauth_calls[0][2]
        self.assertEqual(form['code'], 'synthetic-refresh-old')
        self.assertEqual(form['client_secret'], self.bound.client_secret)
        self.assertEqual(form['grant_type'], 'http://oauth.net/grant_type/device/1.0')
        snapshot = self.reopen_store().snapshot()
        self.assertEqual(snapshot.credentials, self.bound)
        self.assertEqual(snapshot.tokens.access_token, 'synthetic-new-access')
        self.assertEqual(snapshot.generation, 2)
        self.session.downloads()
        self.assertEqual(len(self.oauth_calls), 1)

    def test_claim_replaced_during_issue_clock_prevents_refresh_post(self):
        self.install(expires=1050)

        def clock():
            if self.store.snapshot().state == 'refreshing':
                self.install(suffix='replacement')
            return self.now[0]

        self.session._clock = clock
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.account()
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')

    def test_refresh_contention_only_reports_busy_for_the_pinned_account(self):
        other = self.reopen_store()
        for replace, reason in ((False, 'refresh_busy'), (True, 'session_changed')):
            with self.subTest(replace=replace):
                self.install(expires=1050)
                generation = self.store.snapshot().generation

                def clock():
                    if replace:
                        self.install(suffix='replacement')
                    other.claim_refresh(other.snapshot().generation)
                    return self.now[0]

                self.session._clock = clock
                with self.assertRaisesRegex(AuthError, '^' + reason + '$'):
                    self.session.account(expected_generation=generation)
                self.assertEqual(other.snapshot().state, 'refreshing')
                self.assertEqual(self.oauth_calls + self.api_calls, [])

    def test_competing_session_cannot_replay_inflight_refresh(self):
        self.install(expires=1050)
        competitor = self.make_session(self.reopen_store())
        def hook(*args):
            with self.assertRaisesRegex(AuthError, 'refresh_busy'):
                competitor.account()
            with self.assertRaisesRegex(AuthError, 'action_in_progress'):
                self.session.downloads()
            self.assertIsNone(self.store.snapshot().tokens)
            return self.token_response()
        self.oauth_hook = hook
        self.session.account()
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual(len(self.api_calls), 1)

    def test_lost_refresh_is_not_replayed_after_restart(self):
        self.install(expires=1050)
        def lost(*args):
            raise TimeoutError('private credential data')
        self.oauth_hook = lost
        with self.assertRaisesRegex(AuthError, '^transport_error$'):
            self.session.account()
        self.assert_reauth_without_replay()

    def test_refresh_at_validity_margin_requires_new_login_after_restart(self):
        self.install(expires=1050)

        def delayed(*args):
            # The 65-second token has exactly the 60-second margin left on arrival.
            self.now[0] += 5
            return self.token_response(expires_in=65)

        self.oauth_hook = delayed
        with self.assertRaisesRegex(AuthError, '^invalid_token_response$'):
            self.session.account()
        self.assert_reauth_without_replay()

    def assert_reauth_without_replay(self):
        restarted = self.make_session(self.reopen_store())
        with self.assertRaisesRegex(AuthError, 'reauthentication_required'):
            restarted.account()
        self.assertEqual(self.store.snapshot().state, 'reauth')
        self.assertIsNone(self.store.snapshot().tokens)
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual(self.api_calls, [])

    def test_abandoned_claim_expires_and_late_refresh_cannot_restore_tokens(self):
        self.install(expires=1050)
        def hook(*args):
            self.now[0] += 31
            return self.token_response()
        self.oauth_hook = hook
        with self.assertRaisesRegex(AuthError, 'cancelled'):
            self.session.account()
        self.assertEqual(self.store.snapshot().state, 'reauth')
        self.assertIsNone(self.store.snapshot().credentials)

    def test_account_replacement_during_refresh_supersedes_old_result(self):
        for status in (200, 429, None):
            with self.subTest(status=status):
                self.install(expires=1050)
                generation = self.store.snapshot().generation
                self.oauth_calls.clear()
                self.api_calls.clear()

                def hook(*args, reply=status):
                    self.reopen_store().install(self.bound, Tokens('new-access', 'new-refresh', 5000))
                    if reply is None:
                        raise TimeoutError('private credential data')
                    return self.token_response() if reply == 200 else Response(reply, body={})

                self.oauth_hook = hook
                with self.assertRaisesRegex(AuthError, '^session_changed$'):
                    self.session.account(expected_generation=generation)
                self.assertEqual(self.api_calls, [])
                replacement = self.store.snapshot()
                self.assertEqual(replacement.tokens.access_token, 'new-access')
                self.session.account(expected_generation=replacement.generation)
                self.assertEqual(len(self.api_calls), 1)
                self.assertEqual(len(self.oauth_calls), 1)


class UnauthorizedCleanupTests(SessionFixture):
    def setUp(self):
        super().setUp()
        self.install()
        self.api_hook = lambda *args: Response(401, body={})
        disconnect = self.store.disconnect

        def replace_before_clear(expected_generation):
            # A second invocation wins the store lock after the response check.
            self.reopen_store().install(self.bound, Tokens('new-access', 'new-refresh', 5000))
            return disconnect(expected_generation=expected_generation)

        self.store.disconnect = replace_before_clear

    def assert_replacement_preserved(self):
        self.assertEqual(self.reopen_store().snapshot().tokens.access_token, 'new-access')
        self.assertEqual(len(self.api_calls), 1)
        self.assertEqual(self.oauth_calls, [])

    def test_stale_read_does_not_request_reauthentication(self):
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.account()
        self.assert_replacement_preserved()

    def test_sent_resolution_becomes_uncertain_without_retry(self):
        with self.assertRaisesRegex(DebridError, 'uncertain$'):
            self.session.unrestrict('https://host.example/source', expected_generation=1)
        self.assertEqual(self.session.data_revision, 2)
        self.assert_replacement_preserved()


class LocalStatusTests(SessionFixture):
    def test_replacement_during_status_cannot_return_the_old_ready_generation(self):
        self.install()

        def clock():
            self.install(suffix='replacement')
            return self.now[0]

        self.session._clock = clock
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.status()
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')
        self.assertEqual(self.api_calls + self.oauth_calls, [])

    def test_refresh_claim_during_status_invalidates_the_same_generation(self):
        self.install(expires=900)

        def clock():
            self.reopen_store().claim_refresh(1)
            return self.now[0]

        self.session._clock = clock
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.status()
        self.assertEqual(self.store.snapshot().state, 'refreshing')
        self.assertEqual(self.api_calls + self.oauth_calls, [])

    def test_cancelled_replacement_during_status_never_prompts_for_the_old_account(self):
        self.install()
        other = self.make_session(self.reopen_store())

        def clock():
            other.begin_login(expected_generation=1)
            other.cancel_login()
            return self.now[0]

        self.session._clock = clock
        ui = Mock()
        ui.confirm_replace.return_value = False
        flow = AccountFlow(self.session, ui, Mock(), lambda: False, lambda: 0, self.session.disconnect)
        self.assertEqual(flow.connect(), FlowResult.SESSION_CHANGED)
        ui.confirm_replace.assert_not_called()
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertEqual([path for _, path, _ in self.oauth_calls], ['/oauth/v2/device/code'])
        self.assertEqual(self.api_calls, [])


class AccountReadTests(SessionFixture):
    def test_stale_or_invalid_account_guard_cannot_refresh_the_replacement(self):
        self.install()
        self.install(expires=1050, suffix='replacement')
        previous = self.store.snapshot()
        for generation in (1, 2.0, True, '2'):
            with self.subTest(generation=generation):
                with self.assertRaisesRegex(AuthError, '^session_changed$'):
                    self.session.account(expected_generation=generation)
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertEqual(self.store.snapshot(), previous)

    def test_status_and_player_generation_never_refresh(self):
        self.install(expires=1050)
        self.assertEqual(self.session.status()['state'], 'refresh_required')
        self.assertEqual(self.session.current_generation(), 1)
        self.assertEqual(self.session.cache_key(), 1)
        self.now[0] = 1050
        with self.assertRaisesRegex(AuthError, 'session_changed'):
            self.session.current_generation()
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertNotIn('synthetic', repr(self.session))
        self.assertNotIn('synthetic', repr(self.session.status()))

    def test_read_401_clears_only_its_generation(self):
        self.install()
        self.api_hook = lambda *args: Response(401, body={})
        with self.assertRaisesRegex(DebridError, 'reauthenticate'):
            self.session.account()
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.install()
        def late(*args):
            self.install(suffix='replacement')
            return Response(401, body={})
        self.api_hook = late
        with self.assertRaisesRegex(AuthError, 'session_changed'):
            self.session.account()
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')


class ResolutionTests(SessionFixture):
    def test_resolution_requires_explicit_valid_generation(self):
        self.install()
        link = 'https://host.example/source'
        with self.assertRaises(TypeError):
            self.session.unrestrict(link)
        with self.assertRaises(TypeError):
            self.session.unrestrict(link, 1)
        for generation in (None, True, 1.0, '1', -1, 2 ** 63, 0):
            with self.subTest(generation=generation):
                with self.assertRaisesRegex(AuthError, '^session_changed$'):
                    self.session.unrestrict(link, expected_generation=generation)
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertEqual(self.session.data_revision, 0)

    def test_resolution_never_refreshes_or_uses_a_new_generation(self):
        self.install(expires=1060)
        generation = self.session.current_generation()
        link = 'https://host.example/source'
        with self.assertRaisesRegex(AuthError, '^refresh_required$'):
            self.session.unrestrict(link, expected_generation=generation)
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertEqual(self.session.data_revision, 0)
        self.session.account()
        fresh = self.session.current_generation()
        self.assertNotEqual(generation, fresh)
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.unrestrict(link, expected_generation=generation)
        self.assertEqual(len(self.api_calls), 1)
        self.session.unrestrict(link, expected_generation=fresh)
        self.assertEqual(len(self.oauth_calls), 1)
        self.assertEqual([call[0] for call in self.api_calls], ['GET', 'POST'])
        self.assertEqual(self.api_calls[-1][2]['Authorization'], 'Bearer synthetic-new-access')

    def test_replacement_during_final_resolution_margin_check_blocks_dispatch(self):
        self.install()
        readings = iter((False, False, False, True))

        def clock():
            if next(readings, False):
                self.install(suffix='replacement')
            return self.now[0]

        self.session._clock = clock
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.unrestrict('https://host.example/source', expected_generation=1)
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertEqual(self.session.data_revision, 0)
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')

    def test_replacement_inside_shutdown_probe_still_blocks_resolution(self):
        self.install()

        def cancelled():
            self.install(suffix='replacement')
            return False

        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.unrestrict('https://host.example/source', expected_generation=1, cancelled=cancelled)
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertEqual(self.session.data_revision, 0)
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')

    def test_replacement_during_initial_margin_refusal_requires_new_choice(self):
        self.check_replaced_at_margin(iter((1000, 1001)))

    def test_replacement_takes_precedence_over_a_local_refresh_refusal(self):
        self.check_replaced_at_margin(iter((1000, 1000, 1000, 1001)))

    def check_replaced_at_margin(self, readings):
        self.install(expires=1061)

        def clock():
            now = next(readings, 1002)
            if now == 1001:
                self.install(suffix='replacement')
            return now

        self.session._clock = clock
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.session.unrestrict('https://host.example/source', expected_generation=1)
        self.assertEqual(self.oauth_calls + self.api_calls, [])
        self.assertEqual(self.session.data_revision, 0)
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')

    def test_resolution_reentry_blocked_and_uncertain_result_not_retried(self):
        self.install()
        def hook(*args):
            with self.assertRaisesRegex(AuthError, 'action_in_progress'):
                self.session.account()
            with self.assertRaisesRegex(AuthError, 'action_in_progress'):
                self.session.unrestrict('https://host.example/source', expected_generation=1)
            raise TimeoutError('private source URL')
        self.api_hook = hook
        with self.assertRaisesRegex(DebridError, 'uncertain'):
            self.session.unrestrict('https://host.example/source', expected_generation=1)
        self.assertEqual(len(self.api_calls), 1)
        self.assertEqual(self.session.data_revision, 2)
        self.assertEqual(self.store.snapshot().state, 'ready')

    def test_resolution_after_account_change_is_uncertain_without_new_account_clear(self):
        self.install()
        def hook(*args):
            self.install(suffix='replacement')
            return Response(401, body={})
        self.api_hook = hook
        with self.assertRaisesRegex(DebridError, 'uncertain'):
            self.session.unrestrict('https://host.example/source', expected_generation=1)
        self.assertEqual(len(self.api_calls), 1)
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access-replacement')

    def test_invalid_link_rejected_before_refresh_or_profile_access(self):
        class NoStore:
            def snapshot(self):
                raise AssertionError('must not read profile')
        session = self.make_session(NoStore())
        with self.assertRaisesRegex(DebridError, 'invalid_url'):
            session.unrestrict('http://localhost/private', expected_generation=1)
        self.assertEqual(self.oauth_calls + self.api_calls, [])

    def test_parallel_resolution_has_one_callback_in_flight(self):
        self.install()
        entered, release = threading.Event(), threading.Event()
        errors = []
        def hook(*args):
            entered.set()
            if not release.wait(3):
                raise TimeoutError('synthetic test deadline')
            return Response(200, body=dict(id='demo', filename='invented.mp4', filesize=100,
                                          download='https://cdn.example/private-demo'))
        self.api_hook = hook
        def worker():
            try:
                self.session.unrestrict('https://host.example/source', expected_generation=1)
            except Exception as error:
                errors.append(error)
        thread = threading.Thread(target=worker)
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            with self.assertRaisesRegex(AuthError, 'action_in_progress'):
                self.session.unrestrict('https://host.example/source', expected_generation=1)
        finally:
            release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(self.api_calls), 1)
