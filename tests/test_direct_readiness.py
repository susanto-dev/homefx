"""Account preparation is separate from link confirmation and resolution."""
import unittest
from unittest.mock import Mock

from test_debrid_readiness import ACCOUNT, DebridFixture
from tools.direct_readiness import check_account, recheck
from resources.lib.debrid_auth import AuthError, RefreshDeferred
from resources.lib.debrid_client import Account, DebridError


class DirectReadinessTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock(spec_set=['status', 'account', 'current_generation'])
        self.status = {'state': 'ready', 'generation': 3, 'login': 'idle'}
        self.session.status.return_value = self.status
        self.session.current_generation.return_value = 3
        self.session.account.return_value = Account('free', 0, '2030-01-01T00:00:00+00:00')
        self.cancelled = False

    def check(self):
        return check_account(self.session, lambda: self.cancelled)

    def test_stable_account_allows_confirmation_without_exporting_entitlement(self):
        self.assertEqual(self.check(), ('ready', 3))
        self.assertEqual(recheck(self.session, lambda: False, 3), 'ready')
        self.status['state'] = 'refresh_required'
        self.assertEqual(recheck(self.session, lambda: False, 3), 'changed')
        self.session.account.assert_called_once_with(expected_generation=3)

    def test_unready_or_malformed_login_cannot_start_a_read(self):
        for change, result in (({'state': 'disconnected'}, 'disconnected'),
                               ({'state': 'reauth'}, 'reauth'),
                               ({'state': 'refreshing'}, 'unavailable'),
                               ({'login': 'pending'}, 'unavailable'),
                               ({'generation': True}, 'unavailable'),
                               ({'generation': 0}, 'unavailable')):
            with self.subTest(change=change):
                self.session.status.return_value = dict(self.status, **change)
                self.assertEqual(self.check(), (result, None))
        self.session.account.assert_not_called()

    def test_cancellation_before_and_during_read(self):
        for self.cancelled, result in ((True, 'cancelled'), (0, 'unavailable')):
            self.assertEqual(self.check(), (result, None))
        self.session.account.assert_not_called()
        self.cancelled = False

        def stop(*, expected_generation):
            self.cancelled = True
            return self.session.account.return_value

        self.session.account.side_effect = stop
        self.assertEqual(self.check(), ('cancelled', None))
        self.session.account.assert_called_once_with(expected_generation=3)

    def test_cancellation_during_refresh_status_prevents_account_and_refresh(self):
        def needs_refresh():
            self.cancelled = True
            return dict(self.status, state='refresh_required')

        self.session.status.side_effect = needs_refresh
        self.assertEqual(self.check(), ('cancelled', None))
        self.session.account.assert_not_called()

    def test_owner_probe_cannot_outlive_permission_to_read(self):
        for stop, expected in ((True, 'cancelled'), (None, 'unavailable'), (0, 'unavailable'),
                               (RuntimeError('private'), 'unavailable')):
            with self.subTest(stop=stop):
                self.session.account.reset_mock()
                cancelled = Mock(return_value=False)

                def owner(result=stop):
                    cancelled.side_effect = [result]
                    return 3

                self.session.current_generation.side_effect = owner
                self.assertEqual(check_account(self.session, cancelled), (expected, None))
                self.session.account.assert_not_called()

    def test_shutdown_during_second_ownership_probe_still_vetoes_readiness(self):
        def owner():
            self.cancelled = self.session.current_generation.call_count == 2
            return 3

        self.session.current_generation.side_effect = owner
        self.assertEqual(self.check(), ('cancelled', None))
        self.session.account.assert_not_called()

    def test_refresh_or_replacement_needs_another_explicit_check(self):
        def switch(*, expected_generation):
            self.status.update(state='ready', generation=4)
            self.session.current_generation.return_value = 4
            return self.session.account.return_value

        for state in ('ready', 'refresh_required'):
            with self.subTest(state=state):
                self.session.account.reset_mock()
                self.session.current_generation.return_value = 3
                self.status.update(generation=3)
                self.status['state'] = state
                self.session.account.side_effect = switch
                self.assertEqual(self.check(), ('changed', None))
                self.session.account.assert_called_once_with(expected_generation=3)
                self.session.account.side_effect = None
                self.assertEqual(self.check(), ('ready', 4))

    def test_final_owner_check_and_account_shape_fail_closed(self):
        self.session.current_generation.side_effect = [3, 3, 3, 4]
        self.assertEqual(self.check(), ('changed', None))
        self.session.account.assert_called_once_with(expected_generation=3)
        self.session.current_generation.side_effect = None
        self.session.account.return_value = Mock(spec=Account)
        self.assertEqual(self.check(), ('unavailable', None))

    def test_failed_refresh_rechecks_ownership_and_shutdown_before_reporting_reauth(self):
        for generation, stop, expected in ((4, False, 'changed'), (3, True, 'cancelled')):
            with self.subTest(generation=generation, stop=stop):
                self.status.update(state='refresh_required', generation=3)
                self.session.account.reset_mock()
                self.cancelled = False

                def fail(*, expected_generation, owner=generation, shutdown=stop):
                    self.status.update(state='reauth', generation=owner)
                    self.cancelled = shutdown
                    raise AuthError('transport_error')

                self.session.account.side_effect = fail
                self.assertEqual(self.check(), (expected, None))
                self.session.account.assert_called_once_with(expected_generation=3)

    def test_failed_read_does_not_offer_recovery_after_shutdown_or_a_broken_probe(self):
        for failure in (RefreshDeferred('rate_limited'), AuthError('reauthentication_required'),
                        DebridError('reauthenticate', 401), DebridError('rate_limit', 429)):
            for stop, result in ((True, 'cancelled'), (None, 'unavailable'), (RuntimeError('private'), 'unavailable')):
                with self.subTest(failure=type(failure), result=result):
                    cancelled = Mock(return_value=False)

                    def fail(*, expected_generation):
                        cancelled.side_effect = [stop]
                        raise failure

                    self.session.account.reset_mock()
                    self.session.account.side_effect = fail
                    self.assertEqual(check_account(self.session, cancelled), (result, None))
                    self.session.account.assert_called_once_with(expected_generation=3)

    def test_fixed_failures_do_not_retry_or_return_error_text(self):
        for failure, result in ((DebridError('rate_limit', 429), 'throttled'),
                                (DebridError('reauthenticate', 401), 'reauth'),
                                (AuthError('session_changed'), 'changed'),
                                (RefreshDeferred('rate_limited'), 'throttled'),
                                (TimeoutError('private'), 'unavailable')):
            with self.subTest(result=result):
                self.session.account.reset_mock()
                self.session.account.side_effect = failure
                self.assertEqual(self.check(), (result, None))
                self.session.account.assert_called_once_with(expected_generation=3)


class RefreshOwnershipTests(DebridFixture, unittest.TestCase):
    def test_replacement_after_final_probe_waits_for_an_explicit_account_read(self):
        session = self.open().session
        current_generation = session.current_generation

        def replace_after_probe():
            generation = current_generation()
            session.current_generation = current_generation
            self.login('replacement')
            self.network.responses.append(ACCOUNT)
            return generation

        session.current_generation = replace_after_probe
        before = len(self.network.calls)
        self.assertEqual(check_account(session, lambda: False), ('changed', None))
        self.assertEqual(len(self.network.calls), before + 3)  # Only the replacement login.
        self.assertEqual(check_account(session, lambda: False), ('ready', self.snapshot().generation))
        self.assertEqual(len(self.network.calls), before + 4)
        self.assertIn(b'Bearer synthetic-access-replacement', b''.join(self.network.sockets[-1].sent))

    def test_replacement_during_refresh_probe_never_reads_the_new_account(self):
        self.fixture.tick[0] = 3550
        session = self.open().session
        status = session.status
        before = len(self.network.calls)

        def replace():
            snapshot = status()
            self.assertEqual(snapshot['state'], 'refresh_required')
            self.login('replacement')
            session.status = status
            return snapshot

        session.status = replace
        session.account = Mock(return_value=Account("free", 0, "2030-01-01T00:00:00Z"))
        self.assertEqual(check_account(session, lambda: False), ('changed', None))
        session.account.assert_not_called()
        self.assertEqual(len(self.network.calls), before + 3)  # Only the explicit replacement login.
