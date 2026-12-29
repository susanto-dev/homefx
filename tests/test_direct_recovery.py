"""Resolution diagnostics belong to one submission, never to the recorder."""
import unittest
from unittest.mock import ANY, Mock

from test_direct_playback import LINK, MEDIA, MOVIE
from test_direct_prepare import YES
from tools.direct_selection import DirectSelection
from tools.direct_session import DirectRecordingSession
from resources.lib.debrid_auth import AuthError
from resources.lib.debrid_client import DebridError, Download
from resources.lib.playback import PlaybackResult


class DirectRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.provider.current_generation.return_value = 7
        self.provider.unrestrict.return_value = Download('fixture', MEDIA, 'demo.mp4', 42)
        self.player = Mock(return_value=True)
        self.session = DirectRecordingSession(self.provider, self.player, lambda: False)

    def choice(self):
        return DirectSelection(MOVIE, LINK, 7).confirm(**YES)

    def submit(self, choice):
        return self.session.play_with_recovery(choice, MOVIE, 7)

    def test_unknown_failures_and_invalid_media_return_only_a_fixed_reason(self):
        self.provider.unrestrict.side_effect = [
            RuntimeError('private ' + LINK), DebridError('private ' + MEDIA),
            AuthError('private'), Download('fixture', MEDIA + '?secret', 'private.mp4', 42)]
        for _ in range(4):
            self.assertEqual(self.submit(self.choice()), (PlaybackResult.RESOLVE_FAILED, 'failed'))
        self.assertEqual(self.provider.unrestrict.call_count, 4)
        self.player.assert_not_called()

    def test_unknown_account_probe_failure_is_still_unavailable(self):
        self.provider.current_generation.side_effect = AuthError('credential_store_failed')
        self.assertEqual(self.submit(self.choice()), (PlaybackResult.STATE_UNAVAILABLE, None))
        self.provider.unrestrict.assert_not_called()
        self.player.assert_not_called()

    def test_account_transition_during_resolution_requires_a_new_decision(self):
        for state, reason in (('refresh_required', 'refresh_required'), ('session_changed', 'changed')):
            with self.subTest(state=state):
                self.provider.unrestrict.side_effect = AuthError(state)
                choice = self.choice()
                self.assertEqual(self.submit(choice), (PlaybackResult.RESOLVE_FAILED, reason))
                self.assertEqual(self.submit(choice), (PlaybackResult.SOURCE_MISSING, None))
        self.assertEqual(self.provider.unrestrict.call_count, 2)
        self.player.assert_not_called()

    def test_nested_submission_cannot_consume_a_competing_choice_or_inherit_an_error(self):
        competing = self.choice()
        nested = []

        def resolve(*args, **kwargs):
            nested.append(self.submit(competing))
            raise DebridError('uncertain')

        self.provider.unrestrict.side_effect = resolve
        self.assertEqual(self.submit(self.choice()), (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assertEqual(nested, [(PlaybackResult.ALREADY_ATTEMPTED, None)])
        self.provider.unrestrict.assert_called_once()
        self.player.assert_not_called()
        self.provider.unrestrict.side_effect = None
        self.assertEqual(self.submit(competing), (PlaybackResult.ACCEPTED, None))
        self.player.assert_called_once_with(MEDIA, MOVIE, 0)

    def test_replacement_during_acknowledgement_clock_keeps_recorder_reserved(self):
        def clock():
            if self.player.called:
                self.provider.current_generation.return_value = 8
            return 0

        self.session = DirectRecordingSession(self.provider, self.player, lambda: False, clock=clock)
        self.assertEqual(self.submit(self.choice()), (PlaybackResult.START_UNCERTAIN, None))
        self.assertEqual(self.session.snapshot().state, 'session_changed')
        self.assertEqual(self.submit(self.choice()), (PlaybackResult.ALREADY_ATTEMPTED, None))
        self.provider.unrestrict.assert_called_once_with(LINK, expected_generation=7, cancelled=ANY)
        self.player.assert_called_once_with(MEDIA, MOVIE, 0)

    def test_lost_player_acknowledgement_keeps_reservation_without_a_provider_reason(self):
        self.player.side_effect = TimeoutError('private ' + MEDIA)
        self.assertEqual(self.submit(self.choice()), (PlaybackResult.START_UNCERTAIN, None))
        self.assertEqual(self.submit(self.choice()), (PlaybackResult.ALREADY_ATTEMPTED, None))
        self.provider.unrestrict.assert_called_once()
        self.player.assert_called_once_with(MEDIA, MOVIE, 0)
