"""Account interactions with real private stores and synthetic service responses."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx'))
from resources.lib.account_flow import AccountFlow, FlowResult
from resources.lib.trakt_auth import TokenSet
from resources.lib.trakt_client import Response
from resources.lib.trakt_session import Session
from resources.lib.trakt_tokens import TokenStore
from resources.lib.trakt_library import Library


class UI:
    def __init__(self):
        self.codes, self.closed = [], 0
        self.replace = self.disconnect = True

    def confirm_replace(self):
        return self.replace

    def confirm_disconnect(self):
        return self.disconnect

    def show_code(self, code, url):
        self.codes.append((code, url))

    def close(self):
        self.closed += 1


class AccountFlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = TokenStore(temp.name)
        self.tick, self.cancel = 0, False
        self.calls, self.waits = [], []
        self.responses = [Response(200, body={
            'access_token': 'synthetic-access', 'refresh_token': 'synthetic-refresh',
            'token_type': 'bearer', 'created_at': 1000, 'expires_in': 3600})]
        self.token_hook = None
        self.expires = 600

        def oauth(method, path, body):
            self.calls.append((path, self.tick))
            if path.endswith('/code'):
                return Response(200, body={'device_code': 'synthetic-private-code',
                    'user_code': 'DEMO', 'verification_url': 'https://trakt.tv/activate',
                    'interval': 5, 'expires_in': self.expires})
            if self.token_hook:
                self.token_hook()
            return self.responses.pop(0) if self.responses else Response(400)

        self.session = Session(self.store, oauth, None, 'synthetic-client',
            'https://example.invalid/callback', clock=lambda: 1000,
            monotonic=lambda: self.tick)
        self.ui = UI()
        self.library = Library(self.session)
        self.flow = AccountFlow(self.session, self.ui, self.wait,
            lambda: self.cancel, lambda: self.tick, self.library.disconnect)

    def wait(self, seconds):
        self.waits.append(seconds)
        self.tick += seconds
        return False

    def install(self):
        self.store.install(TokenSet('synthetic-new-access', 'synthetic-new-refresh', 5000))

    def test_authorization_polls_only_when_due_and_closes(self):
        self.assertEqual(self.flow.connect(), FlowResult.AUTHORIZED)
        self.assertEqual(self.calls, [('/oauth/device/code', 0), ('/oauth/device/token', 5)])
        self.assertTrue(all(0 < delay <= 1 for delay in self.waits))
        self.assertEqual(self.ui.closed, 1)
        self.assertEqual(self.store.snapshot().state, 'ready')
        self.assertEqual(self.ui.codes, [('DEMO', 'https://trakt.tv/activate')])
        self.assertNotIn('synthetic', repr(self.flow))

    def test_declined_replacement_preserves_credentials_without_requests(self):
        self.install()
        before = self.store.snapshot()
        self.ui.replace = False
        self.assertEqual(self.flow.connect(), FlowResult.CANCELLED)
        self.assertEqual(self.store.snapshot(), before)
        self.assertEqual(self.calls, [])

    def test_lost_grant_still_requires_consent_with_a_replace_only_adapter(self):
        self.install()
        claim = self.store.claim_refresh(self.store.snapshot().generation)
        self.store.fail_refresh(claim)
        before = self.store.snapshot()
        self.assertEqual(before.state, 'reauth')
        self.ui.replace = False
        self.assertEqual(self.flow.connect(), FlowResult.CANCELLED)
        self.assertEqual(self.store.snapshot(), before)
        self.assertEqual(self.calls, [])

    def test_late_or_invalid_confirmation_clock_preserves_working_account(self):
        for reading, outcome in ((610, FlowResult.TIMEOUT), (611, FlowResult.TIMEOUT),
                                 (9, FlowResult.FAILED), (True, FlowResult.FAILED),
                                 (float('nan'), FlowResult.FAILED), (float('inf'), FlowResult.FAILED)):
            with self.subTest(reading=reading):
                self.calls.clear()
                self.tick = 10
                self.install()
                before = self.store.snapshot()
                def confirm():
                    self.tick = reading
                    return True
                self.ui.confirm_replace = confirm
                self.assertEqual(self.flow.connect(), outcome)
                self.assertEqual(self.store.snapshot(), before)
                self.assertEqual(self.calls, [])
                self.assertEqual(self.ui.codes, [])

    def test_bad_initial_clock_never_begins_replacement(self):
        self.install()
        before = self.store.snapshot()
        for reading in (-1, False, None, '0', 10 ** 12 + 1, float('nan')):
            with self.subTest(reading=reading):
                self.tick = reading
                self.assertEqual(self.flow.connect(), FlowResult.FAILED)
                self.assertEqual(self.store.snapshot(), before)
                self.assertEqual(self.calls, [])

    def test_replacement_deadline_includes_final_generation_read(self):
        self.install()
        before = self.store.snapshot()
        status = self.session.status
        def check():
            self.tick += 300
            return status()
        self.session.status = check
        self.assertEqual(self.flow.connect(), FlowResult.TIMEOUT)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.store.snapshot(), before)

    def test_replacement_within_budget_still_succeeds(self):
        self.install()
        def confirm():
            self.tick = 594
            return True
        self.ui.confirm_replace = confirm
        self.assertEqual(self.flow.connect(), FlowResult.AUTHORIZED)
        self.assertEqual(self.calls, [('/oauth/device/code', 594), ('/oauth/device/token', 599)])
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-access')

    def delay_issuance(self, seconds):
        oauth = self.session._oauth
        def delayed(*args):
            response = oauth(*args)
            if args[1].endswith('/code'):
                self.tick += seconds
            return response
        self.session._oauth = delayed

    def test_code_expired_on_arrival_is_not_shown_or_polled(self):
        self.expires = 10
        self.delay_issuance(10)
        self.assertEqual(self.flow.connect(), FlowResult.EXPIRED)
        self.assertEqual(self.calls, [('/oauth/device/code', 0)])
        self.assertEqual((self.ui.codes, self.waits), ([], []))
        self.assertEqual(self.session.status()['login'], 'idle')
        self.assertIsNone(self.store.snapshot().tokens)

    def test_partial_issuance_delay_does_not_extend_expiry_or_shorten_poll_interval(self):
        self.expires = 10
        self.delay_issuance(6)
        self.assertEqual(self.flow.connect(), FlowResult.EXPIRED)
        self.assertEqual(self.tick, 10)
        self.assertEqual(self.calls, [('/oauth/device/code', 0)])
        self.assertEqual(self.ui.closed, 1)
        self.assertIsNone(self.store.snapshot().tokens)
        self.expires = 60
        self.assertEqual(self.flow.connect(), FlowResult.AUTHORIZED)
        self.assertEqual(self.calls[1:], [('/oauth/device/code', 10), ('/oauth/device/token', 21)])

    def test_failed_issuance_respects_shutdown_and_interaction_deadline(self):
        def interrupted(*args):
            self.calls.append(args[1])
            self.cancel = shutdown
            self.tick = elapsed
            raise OSError('synthetic transport failure')

        self.session._oauth = interrupted
        for shutdown, elapsed, outcome in ((True, 1, FlowResult.CANCELLED),
                                            (False, 600, FlowResult.TIMEOUT),
                                            (False, 1, FlowResult.FAILED)):
            with self.subTest(shutdown=shutdown, elapsed=elapsed):
                self.tick, self.cancel = 0, False
                self.calls.clear()
                self.assertEqual(self.flow.connect(), outcome)
                self.assertEqual(self.calls, ['/oauth/device/code'])
                self.assertEqual((self.ui.codes, self.waits), ([], []))
                self.assertEqual(self.session.status()['login'], 'idle')

    def test_replacement_during_failed_issuance_preserves_new_grant(self):
        def fail(*args):
            self.install()
            raise RuntimeError('synthetic failure')
        self.session._oauth = fail
        self.assertEqual(self.flow.connect(), FlowResult.SESSION_CHANGED)
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-new-access')
        self.assertEqual(self.ui.codes, [])

    def test_timing_read_cannot_display_a_late_or_expired_code(self):
        timing = self.session.login_timing
        for expiry, outcome in ((1000, FlowResult.TIMEOUT), (60, FlowResult.EXPIRED)):
            with self.subTest(expiry=expiry):
                self.tick = 0
                self.expires = expiry
                def slow(**kwargs):
                    result = timing(**kwargs)
                    self.tick = min(self.expires, 600)
                    return result
                self.session.login_timing = slow
                self.assertEqual(self.flow.connect(), outcome)
                self.assertEqual(self.ui.codes, [])
                self.assertEqual(self.session.status()['login'], 'idle')
                self.assertEqual(self.waits, [])

    def test_invalid_cancel_probe_cannot_start_replacement_or_disconnect(self):
        self.install()
        before = self.store.snapshot()
        self.flow.cancelled = lambda: None
        self.assertEqual(self.flow.connect(), FlowResult.FAILED)
        self.assertEqual(self.flow.disconnect(), FlowResult.FAILED)
        self.assertEqual(self.store.snapshot(), before)
        self.assertEqual(self.calls, [])

    def test_nonboolean_confirmation_is_not_permission_to_remove_an_account(self):
        self.install()
        before = self.store.snapshot()
        self.ui.replace = self.ui.disconnect = 'no'
        self.assertEqual(self.flow.connect(), FlowResult.FAILED)
        self.assertEqual(self.flow.disconnect(), FlowResult.FAILED)
        self.assertEqual(self.store.snapshot(), before)
        self.assertEqual(self.calls, [])

    def test_invalid_wait_result_stops_before_poll(self):
        def wait(seconds):
            self.tick += seconds
        self.flow.wait = wait
        self.assertEqual(self.flow.connect(), FlowResult.FAILED)
        self.assertEqual(self.calls, [('/oauth/device/code', 0)])
        self.assertEqual(self.ui.closed, 1)
        self.assertEqual(self.session.status()['login'], 'idle')

    def test_invalid_clock_during_token_request_cannot_install(self):
        success = self.responses[0]
        for reading in (4, float('nan'), False):
            with self.subTest(reading=reading):
                self.tick = 0
                self.responses = [success]
                self.token_hook = lambda: setattr(self, 'tick', reading)
                self.assertEqual(self.flow.connect(), FlowResult.FAILED)
                self.assertEqual(self.store.snapshot().state, 'disconnected')
                self.assertEqual(self.session.status()['login'], 'idle')

    def test_replacement_during_confirmation_is_preserved(self):
        self.install()
        def confirm():
            self.install()
            return True
        self.ui.confirm_replace = confirm
        self.assertEqual(self.flow.connect(), FlowResult.SESSION_CHANGED)
        self.assertEqual(self.store.snapshot().generation, 2)
        self.assertEqual(self.calls, [])

    def test_pending_and_rate_limit_respect_next_poll(self):
        success = self.responses[0]
        self.responses = [Response(400), Response(429, headers={'Retry-After': '20'}), success]
        self.assertEqual(self.flow.connect(), FlowResult.AUTHORIZED)
        self.assertEqual([tick for _, tick in self.calls], [0, 5, 10, 30])

    def test_terminal_responses_never_retry(self):
        for status, outcome in ((404, 'invalid'), (409, 'used'), (410, 'expired'),
                                (418, 'denied'), (500, 'failed')):
            with self.subTest(status=status):
                self.responses = [Response(status)]
                before = len(self.calls)
                self.assertEqual(self.flow.connect().value, outcome)
                self.assertEqual(len(self.calls) - before, 2)
                self.assertEqual(self.session.status()['login'], 'idle')

    def test_local_expiry_and_overall_timeout(self):
        self.expires = 2
        self.assertEqual(self.flow.connect(), FlowResult.EXPIRED)
        self.assertEqual(len(self.calls), 1)
        self.expires = 600
        self.flow.max_seconds = 2
        self.assertEqual(self.flow.connect(), FlowResult.TIMEOUT)
        self.assertEqual(len(self.calls), 2)

    def test_wait_cancellation_and_inflight_cancellation_do_not_install_tokens(self):
        self.flow.wait = lambda seconds: True
        self.assertEqual(self.flow.connect(), FlowResult.CANCELLED)
        self.assertEqual(len(self.calls), 1)
        self.flow.wait = self.wait
        self.token_hook = lambda: setattr(self, 'cancel', True)
        self.assertEqual(self.flow.connect(), FlowResult.CANCELLED)
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertEqual(self.ui.closed, 2)

    def test_frozen_clock_fails_without_polling(self):
        self.flow.wait = lambda seconds: False
        self.assertEqual(self.flow.connect(), FlowResult.FAILED)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.session.status()['login'], 'idle')

    def test_ui_exception_is_redacted_and_attempt_closed(self):
        def failed(*args):
            raise OSError('synthetic-private-code /private/path')
        self.ui.show_code = failed
        result = self.flow.connect()
        self.assertEqual(result, FlowResult.FAILED)
        self.assertNotIn('synthetic', repr(result))
        self.assertEqual(self.ui.closed, 1)
        self.assertEqual(self.session.status()['login'], 'idle')

    def test_token_storage_failure_is_not_authorized(self):
        def failed(*args, **kwargs):
            raise OSError('synthetic-private-path')
        self.store.install = failed
        self.assertEqual(self.flow.connect(), FlowResult.FAILED)
        self.assertEqual(self.session.status()['login'], 'idle')

    def test_close_failure_does_not_undo_committed_authorization(self):
        def failed():
            self.install()
            raise OSError('synthetic-private-error')
        self.ui.close = failed
        self.assertEqual(self.flow.connect(), FlowResult.AUTHORIZED)
        self.assertEqual(self.store.snapshot().tokens.access_token, 'synthetic-new-access')

    def test_disconnect_decline_then_confirm(self):
        self.install()
        self.ui.disconnect = False
        self.assertEqual(self.flow.disconnect(), FlowResult.CANCELLED)
        self.assertEqual(self.store.snapshot().state, 'ready')
        self.ui.disconnect = True
        self.assertEqual(self.flow.disconnect(), FlowResult.DISCONNECTED)
        self.assertEqual(self.store.snapshot().state, 'disconnected')

    def test_disconnect_stale_confirmation_preserves_replacement(self):
        self.install()
        def confirm():
            self.install()
            return True
        self.ui.confirm_disconnect = confirm
        self.assertEqual(self.flow.disconnect(), FlowResult.SESSION_CHANGED)
        self.assertEqual(self.store.snapshot().generation, 2)

    def test_replacement_during_disconnect_status_check_skips_confirmation(self):
        self.install()

        def replace():
            self.install()
            return 1000

        self.session._clock = replace
        self.ui.confirm_disconnect = Mock(return_value=True)
        self.assertEqual(self.flow.disconnect(), FlowResult.SESSION_CHANGED)
        self.ui.confirm_disconnect.assert_not_called()
        self.assertEqual(self.store.snapshot().generation, 2)
        self.assertEqual(self.store.snapshot().state, 'ready')

    def test_disconnect_requires_an_explicit_boolean_cleanup_result(self):
        self.install()
        before = self.store.snapshot()
        for result in ('ok', 1, None):
            self.flow.disconnect_callback = Mock(return_value=result)
            self.assertEqual(self.flow.disconnect(), FlowResult.FAILED)
            self.assertEqual(self.store.snapshot(), before)

    def test_disconnect_cleanup_failure_is_not_success(self):
        def failed(**kwargs):
            raise OSError('synthetic-private-path')
        self.flow.disconnect_callback = failed
        self.assertEqual(self.flow.disconnect(), FlowResult.FAILED)

    def test_cancellation_callback_failure_cannot_install_credentials(self):
        def token_hook():
            def failed():
                raise OSError('synthetic-private-error')
            self.flow.cancelled = failed
        self.token_hook = token_hook
        self.assertEqual(self.flow.connect(), FlowResult.CANCELLED)
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertEqual(self.ui.closed, 1)

    def test_backward_clock_and_wait_exception_end_attempt(self):
        def backwards(seconds):
            self.tick -= 1
            return False
        self.flow.wait = backwards
        self.assertEqual(self.flow.connect(), FlowResult.FAILED)
        self.tick = 0
        def failed(seconds):
            raise OSError('synthetic-private-error')
        self.flow.wait = failed
        self.assertEqual(self.flow.connect(), FlowResult.FAILED)
        self.assertEqual(self.session.status()['login'], 'idle')
        self.assertEqual(len(self.calls), 2)

    def test_code_expires_during_last_install_check_before_overall_timeout(self):
        self.expires = 30

        def wall_clock():
            # The session checks its own expiry first. Time reaches the code
            # deadline at the controller's subsequent cancellation probe.
            self.flow.clock = lambda: self.expires
            return 1000

        self.token_hook = lambda: setattr(self.session, '_clock', wall_clock)
        self.assertEqual(self.flow.connect(), FlowResult.EXPIRED)
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertEqual(self.session.status()['login'], 'idle')
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.ui.closed, 1)

    def test_device_code_expires_inside_final_shutdown_probe(self):
        self.expires = 30

        def wall_clock():
            # The second shutdown probe runs after the flow reads its clock.
            def delayed():
                if self.flow.cancelled.call_count == 2:
                    self.tick = self.expires
                return False
            self.flow.cancelled = Mock(side_effect=delayed)
            return 1000

        self.token_hook = lambda: setattr(self.session, '_clock', wall_clock)
        self.assertEqual(self.flow.connect(), FlowResult.EXPIRED)
        self.assertEqual(self.store.snapshot().state, 'disconnected')
        self.assertEqual(self.session.status()['login'], 'idle')
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.ui.closed, 1)

    def test_timeout_during_token_request_prevents_install(self):
        self.token_hook = lambda: setattr(self, 'tick', 601)
        self.assertEqual(self.flow.connect(), FlowResult.TIMEOUT)
        self.assertEqual(self.store.snapshot().state, 'disconnected')

    def test_cancelled_display_stops_without_waiting_for_a_second_abort_signal(self):
        self.ui.show_code = Mock(return_value=False)
        self.assertEqual(self.flow.connect(), FlowResult.CANCELLED)
        self.assertEqual(self.waits, [])
        self.assertEqual(self.calls, [('/oauth/device/code', 0)])
        self.assertEqual(self.session.status()['login'], 'idle')
        self.assertEqual(self.ui.closed, 1)

    def test_cancelled_code_request_never_shows_code(self):
        original = self.session._oauth
        def request(*args):
            response = original(*args)
            self.cancel = True
            return response
        self.session._oauth = request
        self.assertEqual(self.flow.connect(), FlowResult.CANCELLED)
        self.assertEqual(self.ui.codes, [])
        self.assertEqual(self.session.status()['login'], 'idle')

    def test_replacement_attempt_during_wait_is_neither_polled_nor_cancelled(self):
        def replace(seconds):
            self.tick += seconds
            self.session.begin_login()
            return False
        self.flow.wait = replace
        self.assertEqual(self.flow.connect(), FlowResult.SESSION_CHANGED)
        self.assertEqual(self.session.login_timing()['state'], 'pending')
        self.assertEqual(self.calls, [('/oauth/device/code', 0), ('/oauth/device/code', 1)])
        self.assertEqual(self.store.snapshot().state, 'disconnected')

    def test_failed_begin_cannot_claim_and_cancel_competing_attempt(self):
        original = self.session.begin_login
        def competing(**kwargs):
            original()
            return original(**kwargs)
        self.session.begin_login = competing
        self.assertEqual(self.flow.connect(), FlowResult.SESSION_CHANGED)
        self.assertEqual(self.session.login_timing()['state'], 'pending')
        self.assertEqual(self.calls, [('/oauth/device/code', 0)])
        self.assertEqual(self.ui.codes, [])

    def test_replacement_in_poll_callback_survives_old_controller_cleanup(self):
        self.token_hook = lambda: self.session.begin_login()
        self.assertEqual(self.flow.connect(), FlowResult.SESSION_CHANGED)
        self.assertEqual(self.session.login_timing()['state'], 'pending')
        self.assertEqual(self.store.snapshot().state, 'disconnected')
