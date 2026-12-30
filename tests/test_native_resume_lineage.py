"""Only the last dispatch in this recording session can supply a resume."""
import unittest
from unittest.mock import Mock

from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_resume import ResumeTransfer
from tools.native_session import RecordingSession


class ResumeLineageTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        self.prompt = Mock(return_value=True)
        self.seeks = []

    def start(self, session):
        self.assertEqual(session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def stop_at(self, session, position):
        self.start(session)
        self.assertEqual(session.callbacks.sample(position, 60)(), EventResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        return session.current

    def assert_stale(self, previous):
        self.start(self.session)
        self.assertFalse(self.session.controls.resume(previous, self.prompt, self.seeks.append))
        self.prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_newer_stop_supersedes_older_position(self):
        old = self.stop_at(self.session, 12)
        self.stop_at(self.session, 34)
        self.assert_stale(old)

    def test_completion_supersedes_older_position(self):
        old = self.stop_at(self.session, 12)
        self.start(self.session)
        self.assertEqual(self.session.callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        self.assert_stale(old)

    def test_other_sessions_first_stop_cannot_replace_this_sessions_first_stop(self):
        other = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        foreign = self.stop_at(other, 12)
        self.stop_at(self.session, 34)
        self.assert_stale(foreign)

    def check_rejected_transfer(self, source_session):
        old = self.stop_at(source_session, 12)
        latest = self.stop_at(self.session, 34)
        self.start(self.session)
        transfer = ResumeTransfer(old)
        self.assertFalse(transfer.offer(self.session.current, self.prompt, self.seeks.append))
        self.assertFalse(self.session.controls.resume(latest, self.prompt, self.seeks.append))
        self.prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_direct_transfer_rejects_foreign_stop_even_with_same_attempt_id(self):
        self.check_rejected_transfer(RecordingSession(self.player, 4, lambda: False, lambda: 4))

    def test_direct_transfer_rejects_superseded_stop(self):
        self.check_rejected_transfer(self.session)

    def test_detached_bookmark_cannot_bypass_live_recording_lineage(self):
        old = self.stop_at(self.session, 12)
        latest = self.stop_at(self.session, 34)
        self.start(self.session)
        self.assertFalse(self.session.current.offer_resume(old.stopped_bookmark(), self.prompt, self.seeks.append))
        self.prompt.assert_not_called()
        self.assertTrue(ResumeTransfer(latest).offer(self.session.current, self.prompt, self.seeks.append))
        self.assertEqual(self.seeks, [34])

    def test_new_transfer_cannot_revive_decision_spent_before_start(self):
        previous = self.stop_at(self.session, 12)
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertFalse(self.session.controls.resume(previous, self.prompt, self.seeks.append))
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertFalse(ResumeTransfer(previous).offer(self.session.current, self.prompt, self.seeks.append))
        self.prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_cancelled_picker_preserves_latest_stop(self):
        self.stop_at(self.session, 12)
        latest = self.stop_at(self.session, 34)
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: -1), PlaybackResult.CANCELLED)
        self.start(self.session)
        self.assertTrue(self.session.controls.resume(latest, self.prompt, self.seeks.append))
        self.prompt.assert_called_once_with(34)
        self.assertEqual(self.seeks, [34])

    def test_replaced_session_player_spends_resume_before_prompt(self):
        previous = self.stop_at(self.session, 12)
        self.start(self.session)
        self.session._player = RecordingPlayer()
        self.assertFalse(self.session.controls.resume(previous, self.prompt, self.seeks.append))
        self.session._player = self.player
        self.assertFalse(self.session.controls.resume(previous, self.prompt, self.seeks.append))
        self.prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_matching_replacement_cannot_rebind_both_attempts_to_new_player(self):
        previous = self.stop_at(self.session, 12)
        self.session._player = previous._player = RecordingPlayer()
        self.assert_stale(previous)

    def test_selection_replacement_during_confirmation_blocks_seek(self):
        previous = self.stop_at(self.session, 12)
        self.start(self.session)

        def confirm(_):
            self.session.current._player = RecordingPlayer()
            return True

        self.prompt.side_effect = confirm
        self.assertFalse(self.session.controls.resume(previous, self.prompt, self.seeks.append))
        self.prompt.assert_called_once_with(12)
        self.assertEqual(self.seeks, [])

    def test_late_session_detachment_during_seek_check_blocks_seek(self):
        previous = self.stop_at(self.session, 12)
        self.start(self.session)
        replay = self.session.current

        def detach():
            replay._session = None
            return 4

        def recheck():
            # The source was still valid after approval. Detach only on
            # the following destination probe, just before seeking.
            if self.prompt.called:
                replay._current = detach
            return 4

        previous._current = recheck
        self.assertFalse(self.session.controls.resume(previous, self.prompt, self.seeks.append))
        self.prompt.assert_called_once_with(12)
        self.assertIsNone(replay._session)
        self.assertEqual(self.seeks, [])
