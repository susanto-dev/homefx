"""Restart after a single host resolution against a fabricated provider."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from test_debrid_readiness import ACCOUNT, THROTTLED, DebridFixture
from test_direct_journey import EPISODE, MEDIA, RESOLVED, SOURCE
from test_direct_readiness_journey import YES
from tools.direct_restart import DirectRestart
from tools.direct_session import DirectRecordingSession
from resources.lib.playback import PlaybackResult


class DirectRestartTests(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.player = Mock(return_value=True)
        self.confirm = Mock(return_value=YES)
        self.restart()

    def restart(self):
        self.provider = DirectRestart(self.path, self.open().session)
        self.session = DirectRecordingSession(self.provider, self.player, lambda: False)

    def prepare(self):
        self.network.responses.append(ACCOUNT)
        state, selection, generation = self.session.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual(state, 'ready')
        return selection, EPISODE, generation

    def assert_blocked(self, state):
        before = len(self.network.calls)
        self.restart()
        self.assertEqual(self.provider.recovery(), state)
        self.confirm.reset_mock()
        self.assertEqual(self.session.prepare(EPISODE, SOURCE, self.confirm), ('unavailable', None, None))
        self.confirm.assert_not_called()
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()

    def test_uncertain_resolution_survives_reopen_and_account_replacement_without_replay(self):
        selection = self.prepare()
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED[:-5])
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_blocked('uncertain')
        self.assertEqual(self.session.play(*selection), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before + 1)
        for path in self.path.iterdir():
            for marker in (SOURCE, MEDIA, 'synthetic-access', 'unrelated.mkv'):
                self.assertNotIn(marker.encode(), path.read_bytes())
        self.login('replacement')
        self.assert_blocked('stale')

    def test_process_loss_after_submission_blocks_an_already_prepared_competing_choice(self):
        selection = self.prepare()
        first, endpoint = self.session, self.provider._session
        self.restart()
        competing = self.prepare()
        second = self.session
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED)
        original = endpoint.unrestrict

        def stop(*args, **kwargs):
            original(*args, **kwargs)
            raise SystemExit()

        with patch.object(endpoint, 'unrestrict', stop), self.assertRaises(SystemExit):
            first.play(*selection)
        self.assert_blocked('uncertain')
        self.assertEqual(second.play(*competing), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(len(self.network.calls), before + 1)
        self.player.assert_not_called()

    def test_definitive_throttle_and_success_retire_marker_without_automatic_retry(self):
        selection = self.prepare()
        self.network.responses.append(THROTTLED)
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.RESOLVE_FAILED, 'throttled'))
        self.restart()
        self.assertEqual(self.provider.recovery(), 'idle')
        self.fixture.tick[0] += 121
        selection = self.prepare()
        self.network.responses.append(RESOLVED)
        self.player.side_effect = TimeoutError()
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.START_UNCERTAIN, None))
        self.assertEqual(self.provider.recovery(), 'idle')
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_failed_cleanup_after_success_does_not_deliver_or_replay_the_link(self):
        selection = self.prepare()
        before = len(self.network.calls)
        save = self.provider._save

        def interrupt(row):
            if row == ['v1']:
                raise OSError()
            save(row)

        self.network.responses.append(RESOLVED)
        with patch.object(self.provider, '_save', interrupt):
            self.assertEqual(self.session.play_with_recovery(*selection),
                             (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_blocked('uncertain')

    def test_missing_marker_and_failed_write_are_not_permission_to_post(self):
        selection = self.prepare()
        before = len(self.network.calls)
        with patch.object(self.provider, '_save', side_effect=OSError()):
            self.assertEqual(self.session.play(*selection), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(len(self.network.calls), before)
        self.provider._path.unlink()
        self.assert_blocked('unavailable')
