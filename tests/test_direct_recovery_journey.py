"""Resolution outcomes across synthetic HTTP and reopened account stores."""
import unittest
from unittest.mock import Mock

from test_account_assembly_workflows import response
from test_debrid_readiness import ACCOUNT, THROTTLED, DebridFixture
from test_direct_journey import EPISODE, MEDIA, RESOLVED, SOURCE
from test_direct_readiness_journey import YES
from resources.lib.playback import PlaybackResult
from tools.direct_session import DirectRecordingSession


class ResolutionRecoveryTests(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.player = Mock(return_value=True)
        self.confirm = Mock(return_value=YES)
        self.recording = self.reopen()

    def reopen(self):
        return DirectRecordingSession(self.open().session, self.player, lambda: False,
                                      clock=lambda: self.fixture.tick[0])

    def prepared(self):
        self.network.responses.append(ACCOUNT)
        status, selection, generation = self.recording.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual((status, generation), ('ready', self.initial.generation))
        return selection, EPISODE, generation

    def failed_resolution(self, reply, reason):
        args = self.prepared()
        before = len(self.network.calls)
        self.network.responses.append(reply)
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.RESOLVE_FAILED, reason))
        self.assertIsNone(self.recording.callbacks)
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SOURCE_MISSING, None))
        self.assertEqual(len(self.network.calls), before + 1)
        self.assertTrue(b''.join(self.network.sockets[-1].sent).startswith(b'POST /rest/1.0/unrestrict/link '))
        self.player.assert_not_called()

    def test_cancellation_during_pre_resolution_clock_check_spends_choice_without_posting(self):
        ticks = []

        def clock():
            ticks.append(0)
            return self.fixture.tick[0]

        self.recording = DirectRecordingSession(self.open().session, self.player,
                                                lambda: len(ticks) >= 2, clock=clock)
        args = self.prepared()
        before = len(self.network.calls)
        result = self.recording.play_with_recovery(*args)
        self.assertEqual(len(self.network.calls), before)
        self.assertEqual(result, (PlaybackResult.CANCELLED, None))
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SOURCE_MISSING, None))
        self.assertIsNone(self.recording.callbacks)
        self.player.assert_not_called()

    def test_shutdown_during_final_grant_check_spends_choice_without_posting(self):
        for stop, expected in ((True, PlaybackResult.CANCELLED), (None, PlaybackResult.STATE_UNAVAILABLE)):
            with self.subTest(stop=stop):
                session = self.open().session
                checks = []
                check = session._resolution_snapshot

                def grant(generation, original=check):
                    snapshot = original(generation)
                    checks.append(generation)
                    return snapshot

                session._resolution_snapshot = grant
                self.recording = DirectRecordingSession(session, self.player,
                                                        lambda value=stop: value if len(checks) == 2 else False)
                args = self.prepared()
                before = len(self.network.calls)
                self.assertEqual(self.recording.play_with_recovery(*args), (expected, None))
                self.assertEqual(checks, [self.initial.generation] * 2)
                self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SOURCE_MISSING, None))
                self.assertEqual((len(self.network.calls), session.data_revision), (before, 0))
                self.assertIsNone(self.recording.callbacks)
                self.player.assert_not_called()

    def test_cancellation_after_submission_cannot_disprove_uncertain_resolution(self):
        session = self.open().session
        self.recording = DirectRecordingSession(session, self.player, lambda: session.data_revision > 0)
        self.failed_resolution(RESOLVED[:-5], 'uncertain')
        self.assertEqual(session.data_revision, 2)

    def test_incomplete_and_server_failures_leave_post_outcome_unknown(self):
        for reply in (RESOLVED[:-5], response({'error': 'private'}, 503)):
            self.failed_resolution(reply, 'uncertain')

    def test_account_change_during_reconfirmation_after_uncertain_post_requires_new_choice(self):
        self.failed_resolution(RESOLVED[:-5], 'uncertain')
        session = self.open().session
        recording = DirectRecordingSession(session, self.player, lambda: False,
                                           clock=lambda: self.fixture.tick[0])
        clock = session._clock

        def replace_during_status():
            session._clock = clock
            self.login('replacement')
            return clock()

        def approve(_):
            session._clock = replace_during_status
            return YES

        before = len(self.network.calls)
        self.network.responses.append(ACCOUNT)
        self.assertEqual(recording.prepare(EPISODE, SOURCE, approve), ('changed', None, None))
        self.assertEqual(len(self.network.calls), before + 4)  # One read and three login calls.
        self.network.responses.append(ACCOUNT)
        status, choice, generation = recording.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual((status, generation), ('ready', self.snapshot().generation))
        self.assertNotEqual(generation, self.initial.generation)
        self.assertIsNotNone(choice)
        self.assertEqual(self.confirm.call_count, 2)
        self.assertEqual(len(self.network.calls), before + 5)
        self.player.assert_not_called()

    def test_permission_denial_keeps_account_but_unauthorized_disconnects(self):
        self.failed_resolution(response({}, 403), 'permission')
        self.assertEqual(self.open().session.current_generation(), self.initial.generation)
        self.failed_resolution(response({}, 401), 'reauth')
        self.assertEqual(self.open().session.status()['state'], 'disconnected')

    def test_throttled_resolution_blocks_new_confirmation_until_cooldown_expires(self):
        self.failed_resolution(THROTTLED, 'throttled')
        before = len(self.network.calls)
        self.recording = self.reopen()
        self.fixture.tick[0] += 119
        self.assertEqual(self.recording.prepare(EPISODE, SOURCE, self.confirm), ('throttled', None, None))
        self.assertEqual(len(self.network.calls), before)
        self.confirm.assert_called_once_with(EPISODE)
        self.fixture.tick[0] += 1
        args = self.prepared()
        self.assertEqual(self.confirm.call_count, 2)
        self.network.responses.append(RESOLVED)
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.ACCEPTED, None))
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_disconnect_after_confirmation_spends_choice_without_resolving(self):
        args = self.prepared()
        before = len(self.network.calls)
        self.assertTrue(self.open().session.disconnect())
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SESSION_CHANGED, None))
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SOURCE_MISSING, None))
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()

    def test_replaced_account_does_not_attempt_resolution(self):
        args = self.prepared()
        self.login('second')
        before = len(self.network.calls)
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SESSION_CHANGED, None))
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()

    def test_entering_refresh_margin_at_dispatch_spends_choice_without_posting(self):
        args = self.prepared()
        session = self.recording._session
        self.fixture.tick[0] += self.initial.tokens.expires_at - session._clock() - session._margin - 1
        check = session._resolution_snapshot

        def prepare_resolution(generation):
            snapshot = check(generation)
            # The second check, inside the client request, sees a near-expiry grant.
            self.fixture.tick[0] += 1
            session._resolution_snapshot = check
            return snapshot

        session._resolution_snapshot = prepare_resolution
        before = len(self.network.calls)
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.RESOLVE_FAILED, 'refresh_required'))
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SOURCE_MISSING, None))
        self.assertEqual(len(self.network.calls), before)
        self.assertEqual(session.data_revision, 0)
        self.assertIsNone(self.recording.callbacks)
        self.player.assert_not_called()

    def test_near_expiry_requires_explicit_refresh_without_posting(self):
        args = self.prepared()
        self.fixture.tick[0] = 3550
        before = len(self.network.calls)
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.RESOLVE_FAILED, 'refresh_required'))
        self.assertEqual(self.recording.play_with_recovery(*args), (PlaybackResult.SOURCE_MISSING, None))
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()
