"""Explicit account preparation with fresh assemblies and memory-only HTTP."""
import unittest
from unittest.mock import Mock

from test_account_assembly_workflows import response
from test_debrid_readiness import ACCOUNT, THROTTLED, DebridFixture, grant
from test_direct_journey import EPISODE, MEDIA, RESOLVED, SOURCE
from resources.lib.playback import PlaybackResult
from tools.direct_session import DirectRecordingSession


YES = dict(title_matches=True, authorized=True, host_supported=True)


class DirectReadinessJourneyTests(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.confirm = Mock(return_value=YES)
        self.player = Mock(return_value=True)

    def recording(self):
        return DirectRecordingSession(self.open().session, self.player, lambda: False,
                                      clock=lambda: self.fixture.tick[0])

    def requests_since(self, start):
        return [b' '.join(b''.join(sock.sent).split(b' ', 2)[:2]) for sock in self.network.sockets[start:]]

    def test_refresh_requires_fresh_check_before_confirmation_and_separate_play(self):
        self.fixture.tick[0] = 3550
        before = len(self.network.calls)
        self.network.responses.extend([grant('rotated'), ACCOUNT])
        result = self.recording().prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual(result, ('changed', None, None))
        self.confirm.assert_not_called()
        self.assertEqual(self.requests_since(before), [b'POST /oauth/v2/token', b'GET /rest/1.0/user'])

        recording = self.recording()
        self.network.responses.append(ACCOUNT)
        status, choice, generation = recording.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual((status, generation), ('ready', self.snapshot().generation))
        self.assertNotEqual(generation, self.initial.generation)
        self.confirm.assert_called_once_with(EPISODE)
        self.assertEqual(self.requests_since(before + 2), [b'GET /rest/1.0/user'])
        self.player.assert_not_called()

        self.network.responses.append(RESOLVED)
        self.assertEqual(recording.play(choice, EPISODE, generation), PlaybackResult.ACCEPTED)
        self.assertEqual(self.requests_since(before + 3), [b'POST /rest/1.0/unrestrict/link'])
        self.assertIn(b'Bearer synthetic-access-rotated', b''.join(self.network.sockets[-1].sent))
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_cooldown_survives_reopen_without_repeating_request_or_prompt(self):
        before = len(self.network.calls)
        self.network.responses.append(THROTTLED)
        for elapsed in (0, 119):
            self.fixture.tick[0] += elapsed
            result = self.recording().prepare(EPISODE, SOURCE, self.confirm)
            self.assertEqual(result, ('throttled', None, None))
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.confirm.assert_not_called()
        self.fixture.tick[0] += 1
        self.network.responses.append(ACCOUNT)
        status, _, generation = self.recording().prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual((status, generation), ('ready', self.initial.generation))
        self.assertEqual(self.requests_since(before + 1), [b'GET /rest/1.0/user'])
        self.confirm.assert_called_once_with(EPISODE)
        self.player.assert_not_called()

    def test_cancelled_account_get_keeps_throttle_on_reopen(self):
        self.check_cancelled_account_get(THROTTLED, 'throttled')
        self.assertEqual(self.snapshot().tokens, self.initial.tokens)

    def test_cancelled_account_get_keeps_disconnect_on_reopen(self):
        self.check_cancelled_account_get(response({}, 401), 'disconnected')
        self.assertIsNone(self.snapshot().tokens)

    def check_cancelled_account_get(self, reply, recovery):
        before = len(self.network.calls)
        self.network.responses.append(reply)
        # Shutdown starts only once the synthetic account request is in flight.
        recording = DirectRecordingSession(self.open().session, self.player,
                                           lambda: len(self.network.calls) > before)
        interrupted = recording.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.assertEqual(self.recording().prepare(EPISODE, SOURCE, self.confirm), (recovery, None, None))
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.confirm.assert_not_called()
        self.player.assert_not_called()
        self.assertEqual(interrupted, ('cancelled', None, None))

    def assert_failed_refresh_requires_login(self, response):
        self.fixture.tick[0] = 3550
        before = len(self.network.calls)
        self.network.responses.append(response)
        for _ in range(2):
            self.assertEqual(self.recording().prepare(EPISODE, SOURCE, self.confirm), ('reauth', None, None))
        self.assertEqual(self.snapshot().state, 'reauth')
        self.assertIsNone(self.snapshot().tokens)
        self.assertEqual(self.requests_since(before), [b'POST /oauth/v2/token'])
        self.confirm.assert_not_called()
        self.player.assert_not_called()

    def test_throttled_refresh_consumes_grant_and_requires_login_immediately(self):
        self.assert_failed_refresh_requires_login(THROTTLED)

    def test_truncated_refresh_requires_login_on_first_check_and_reopen(self):
        self.assert_failed_refresh_requires_login(grant('lost')[:-8])

    def test_local_cooldown_before_refresh_keeps_the_grant(self):
        before = len(self.network.calls)
        self.network.responses.append(THROTTLED)
        for tick in (3500, 3550):
            self.fixture.tick[0] = tick
            self.assertEqual(self.recording().prepare(EPISODE, SOURCE, self.confirm), ('throttled', None, None))
        self.assertEqual(self.snapshot().tokens, self.initial.tokens)
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.confirm.assert_not_called()
        self.player.assert_not_called()

    def test_grant_entering_refresh_margin_during_approval_check_discards_choice(self):
        session = self.open().session
        owner = session.current_generation

        def slow_owner():
            self.fixture.tick[0] = 3550
            return owner()  # Still valid, but resolution would need a refresh.

        def approve(_):
            session.current_generation = slow_owner
            return YES

        recording = DirectRecordingSession(session, self.player, lambda: False)
        self.network.responses.append(ACCOUNT)
        before = len(self.network.calls)
        self.assertEqual(recording.prepare(EPISODE, SOURCE, approve), ('changed', None, None))
        self.assertEqual(session.status()['state'], 'refresh_required')
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.player.assert_not_called()

    def test_final_owner_probe_crossing_refresh_margin_discards_choice(self):
        session = self.open().session
        owner = session.current_generation

        def approve(_):
            def slow_final_probe():
                if session.current_generation.call_count == 2:
                    self.fixture.tick[0] = 3550
                return owner()

            session.current_generation = Mock(side_effect=slow_final_probe)
            return YES

        self.network.responses.append(ACCOUNT)
        before = len(self.network.calls)
        recording = DirectRecordingSession(session, self.player, lambda: False)
        self.assertEqual(recording.prepare(EPISODE, SOURCE, approve), ('changed', None, None))
        self.assertEqual(session.status()['state'], 'refresh_required')
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.player.assert_not_called()

    def test_final_shutdown_poll_cannot_return_a_disconnected_choice(self):
        self.check_final_disconnect(after_consent=True)

    def test_final_shutdown_poll_before_consent_suppresses_prompt(self):
        self.check_final_disconnect(after_consent=False)

    def check_final_disconnect(self, *, after_consent):
        session = self.open().session
        probe = Mock(wraps=session.current_generation)
        session.current_generation = probe
        status = session.status
        pending = False

        def final_status():
            nonlocal pending
            result = status()
            pending = probe.call_count == (6 if after_consent else 4)
            return result

        session.status = final_status

        before = len(self.network.calls)
        self.network.responses.append(ACCOUNT)

        def cancelled():
            # Two ownership probes per guard, before GET, after GET and
            # after confirmation. Disconnect on the last poll of that guard.
            if pending:
                session.disconnect()
            return False

        recording = DirectRecordingSession(session, self.player, cancelled)
        result = recording.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual(result, ('changed', None, None))
        self.assertEqual(self.confirm.called, after_consent)
        self.assertEqual(self.snapshot().state, 'disconnected')
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.player.assert_not_called()

    def test_disconnect_during_confirmation_still_reports_disconnected(self):
        session = self.open().session

        def approve(_):
            session.disconnect()
            return YES

        recording = DirectRecordingSession(session, self.player, lambda: False)
        self.network.responses.append(ACCOUNT)
        before = len(self.network.calls)
        self.assertEqual(recording.prepare(EPISODE, SOURCE, approve), ('disconnected', None, None))
        self.assertEqual(self.requests_since(before), [b'GET /rest/1.0/user'])
        self.player.assert_not_called()

    def test_account_switch_in_shutdown_poll_after_approval_status_discards_choice(self):
        session = self.open().session
        status = session.status
        switch = False

        def arm_switch():
            nonlocal switch
            snapshot = status()
            switch = True
            session.status = status
            return snapshot

        def approve(_):
            session.status = arm_switch
            return YES

        def cancelled():
            nonlocal switch
            if switch:
                switch = False
                self.login('second')
            return False

        recording = DirectRecordingSession(session, self.player, cancelled)
        self.network.responses.append(ACCOUNT)
        before = len(self.network.calls)
        self.assertEqual(recording.prepare(EPISODE, SOURCE, approve), ('changed', None, None))
        self.assertNotEqual(self.snapshot().generation, self.initial.generation)
        self.assertEqual(len(self.network.calls), before + 4)  # One read and three login calls.
        self.player.assert_not_called()

    def test_replacement_in_confirmation_cannot_bind_the_link_to_the_new_account(self):
        def replace(_):
            self.login('second')
            return YES

        self.network.responses.append(ACCOUNT)
        self.confirm.side_effect = replace
        before = len(self.network.calls)
        result = self.recording().prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual(result, ('changed', None, None))
        self.confirm.assert_called_once_with(EPISODE)
        self.assertNotEqual(self.snapshot().generation, self.initial.generation)
        self.assertEqual(len(self.network.calls), before + 4)  # One read and three login calls.
        self.player.assert_not_called()
