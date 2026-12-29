"""R8B synthetic completion and uncertain stop responses."""
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.completion_review import CompletionReview
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class CompletionReviewTests(unittest.TestCase):
    def setUp(self):
        self.owner, self.cancelled = 2, False
        self.session = RecordingSession(RecordingPlayer(), 2, lambda: self.cancelled,
                                        lambda: self.owner, playing_file=lambda: FIXTURE)
        self.played = Mock(return_value=True)
        self.unmodified = Mock(return_value=True)
        self.reply = Mock(return_value='scrobble')
        self.review = CompletionReview(self.session, exclusive=lambda: True,
                                       played_through=self.played,
                                       unmodified=self.unmodified, outcome=self.reply)

    def start(self, position=80, duration=100):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.selection = self.session.current
        self.event('onAVStarted')
        self.assertEqual(self.report(), 'recorded')
        self.assertEqual(self.session.callbacks.sample(position, duration)(), EventResult.ACCEPTED)

    def event(self, name):
        self.assertEqual(self.session.callbacks.callback(name)(), EventResult.ACCEPTED)

    def report(self):
        return self.review.report(self.selection)

    def test_boundary_follows_response_without_guessing_equality_rule(self):
        for reply, expected in [('pause', 'resume'), ('scrobble', 'watched'), (None, 'pending')]:
            with self.subTest(reply=reply):
                self.start()
                self.reply.return_value = reply
                self.event('onPlayBackStopped')
                self.assertEqual(self.report(), expected)
                title, owner, attempt, sample = self.reply.call_args.args
                self.assertEqual((title, owner, attempt), (MOVIE, 2, self.selection._attempt_id))
                self.assertEqual(sample.progress, 80)
                self.assertIsNone(sample.watched)
                self.assertEqual(self.report(), 'duplicate')
        self.assertEqual(self.reply.call_count, 3)

    def test_seek_to_end_is_not_played_time(self):
        self.start(99)
        self.played.return_value = False
        self.event('onPlayBackEnded')
        self.assertEqual(self.report(), 'unverified')
        self.reply.assert_not_called()

    def test_unknown_duration_invalidates_earlier_measurement(self):
        self.start()
        self.assertEqual(self.session.callbacks.sample(95, None)(), EventResult.ACCEPTED)
        self.event('onPlayBackEnded')
        self.assertEqual(self.report(), 'unverified')
        self.reply.assert_not_called()

    def test_error_and_replaced_attempt_cannot_complete(self):
        self.start()
        self.event('onPlayBackError')
        self.assertEqual(self.report(), 'ignored')
        old = self.selection
        self.start()
        self.assertEqual(self.review.report(old), 'stale')
        self.reply.assert_not_called()

    def test_manual_correction_before_stop_blocks_reporting(self):
        self.start()
        self.unmodified.return_value = False
        self.event('onPlayBackStopped')
        self.assertEqual(self.report(), 'unverified')
        self.reply.assert_not_called()

    def test_late_response_does_not_override_correction_or_account_change(self):
        for change in ('correction', 'cancel', 'replace'):
            with self.subTest(change=change):
                self.owner, self.cancelled = 2, False
                self.unmodified.return_value = True
                self.start()
                self.event('onPlayBackEnded')

                def reply(*args):
                    if change == 'correction':
                        self.unmodified.return_value = False
                    elif change == 'cancel':
                        self.cancelled = True
                    else:
                        self.owner = 3
                    return 'scrobble'

                self.reply.side_effect = reply
                self.assertEqual(self.report(), 'unverified')

    def test_cancel_during_progress_probe_blocks_stop(self):
        self.start()
        self.played.side_effect = lambda *_: setattr(self, 'cancelled', True) or True
        self.event('onPlayBackStopped')
        self.assertEqual(self.report(), 'unverified')
        self.reply.assert_not_called()

    def test_timeout_never_reissues_terminal_observation(self):
        self.start()
        self.event('onPlayBackStopped')
        self.reply.side_effect = TimeoutError
        self.assertEqual(self.report(), 'pending')
        self.assertEqual(self.report(), 'duplicate')
        self.reply.assert_called_once()
