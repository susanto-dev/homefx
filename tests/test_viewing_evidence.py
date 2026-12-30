"""R8B synthetic evidence and stop reporting across attempts."""
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.completion_review import CompletionReview
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from tools.viewing_evidence import ViewingEvidence


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.file = FIXTURE
        self.session = RecordingSession(RecordingPlayer(), 2, lambda: False,
                                        lambda: 2, playing_file=lambda: self.file)
        self.evidence = ViewingEvidence(self.session)
        self.reply = Mock(return_value='scrobble')
        self.review = CompletionReview(self.session, exclusive=lambda: True,
                                       played_through=self.evidence,
                                       unmodified=lambda *_: True, outcome=self.reply)

    def event(self, name):
        self.assertEqual(self.session.callbacks.callback(name)(), EventResult.ACCEPTED)

    def start(self, *, initial_sample=True):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.selection = self.session.current
        self.event('onAVStarted')
        self.assertTrue(self.evidence.observe(self.selection, 'start', 0))
        self.assertEqual(self.review.report(self.selection), 'recorded')
        if initial_sample:
            self.assertTrue(self.measure(0, 0))

    def measure(self, position, seconds, event='sample', duration=100):
        self.assertEqual(self.session.callbacks.sample(position, duration)(), EventResult.ACCEPTED)
        return self.evidence.observe(self.selection, event, seconds * 10**9)

    def stop(self):
        self.event('onPlayBackStopped')
        return self.review.report(self.selection)

    def test_queued_pause_cannot_retire_a_temporarily_hidden_recording(self):
        self.start()
        self.assertEqual(self.session.callbacks.sample(10, 100)(), EventResult.ACCEPTED)
        pause = self.session.callbacks.callback('onPlayBackPaused')
        self.file = None
        self.assertFalse(self.evidence.observe(self.selection, 'sample', 10 * 10**9))
        self.file = FIXTURE
        self.assertEqual(pause(), EventResult.ACCEPTED)
        self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_not_called()

    def test_retired_recorder_cannot_supply_terminal_coverage(self):
        self.start()
        self.assertTrue(self.measure(80, 80))
        self.event('onPlayBackStopped')
        report = (MOVIE, 2, 1, self.selection.snapshot())
        self.assertTrue(self.evidence(*report))
        self.session._player = RecordingPlayer()
        self.assertFalse(self.evidence(*report))

    def test_other_session_cannot_claim_same_title_attempt_and_offset(self):
        self.check_other_session(self.evidence)

    def test_bound_evidence_method_still_requires_original_session(self):
        self.check_other_session(self.evidence.__call__)

    def check_other_session(self, played):
        self.start()
        self.assertTrue(self.measure(80, 80))
        self.event('onPlayBackStopped')
        other = RecordingSession(RecordingPlayer(), 2, lambda: False, lambda: 2, playing_file=lambda: FIXTURE)
        review = CompletionReview(other, exclusive=lambda: True, played_through=played,
                                  unmodified=lambda *_: True, outcome=self.reply)
        self.assertEqual(other.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(other.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(review.report(other.current), 'recorded')
        self.assertEqual(other.callbacks.sample(80, 100)(), EventResult.ACCEPTED)
        self.assertEqual(other.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(review.report(other.current), 'unverified')
        self.reply.assert_not_called()

    def test_response_decides_completion_for_continuous_playback(self):
        for response, decision in [('pause', 'resume'), ('scrobble', 'watched')]:
            self.start()
            self.reply.return_value = response
            self.assertTrue(self.measure(80, 80))
            self.assertEqual(self.stop(), decision)

    def test_forward_seek_gets_no_credit_even_if_enough_time_elapsed(self):
        self.start()
        self.assertTrue(self.measure(10, 10))
        self.assertTrue(self.measure(85, 90, 'seek'))
        self.assertTrue(self.measure(95, 100))
        self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_not_called()

    def test_repeated_sections_cannot_cover_a_skipped_gap(self):
        self.start()
        self.measure(50, 50)
        self.measure(0, 51, 'seek')
        self.measure(50, 101)
        self.measure(95, 102, 'seek')
        self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_not_called()

    def test_rewind_and_play_through_gap_is_eligible(self):
        self.start()
        self.measure(10, 10)
        self.measure(80, 11, 'seek')
        self.measure(5, 12, 'seek')
        self.measure(85, 92)
        self.assertEqual(self.stop(), 'watched')

    def test_paused_time_cannot_cover_a_jump_after_resume(self):
        self.start()
        self.measure(10, 10)
        self.event('onPlayBackPaused')
        self.assertTrue(self.evidence.observe(self.selection, 'pause', 10 * 10**9))
        self.event('onPlayBackResumed')
        self.assertTrue(self.evidence.observe(self.selection, 'resume', 200 * 10**9))
        self.assertFalse(self.measure(90, 201))
        self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_not_called()

    def test_unknown_changed_or_out_of_order_samples_retire_the_attempt(self):
        for position, elapsed, duration in [(30, 30, None), (30, 30, 101),
                                             (25, 10, 100), (80, 30, 100)]:
            self.start()
            self.measure(20, 20)
            self.assertFalse(self.measure(position, elapsed, duration=duration))
            self.assertFalse(self.measure(90, 100))
            self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_not_called()

    def test_untracked_notification_invalidates_earlier_coverage(self):
        self.start()
        self.measure(80, 80)
        self.event('onPlayBackPaused')
        self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_not_called()

    def test_same_title_restart_does_not_inherit_coverage(self):
        self.start()
        self.measure(95, 95)
        self.assertEqual(self.stop(), 'watched')
        old = self.selection
        self.start()
        self.assertFalse(self.evidence.observe(old, 'sample', 100 * 10**9))
        self.assertTrue(self.measure(95, 1, 'seek'))
        self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_called_once()

    def test_pause_before_first_position_allows_playback_measured_from_zero(self):
        self.start(initial_sample=False)
        self.event('onPlayBackPaused')
        self.assertTrue(self.evidence.observe(self.selection, 'pause', 0))
        self.event('onPlayBackResumed')
        self.assertTrue(self.evidence.observe(self.selection, 'resume', 100 * 10**9))
        self.assertTrue(self.measure(0, 100))
        self.assertTrue(self.measure(90, 190))
        self.assertEqual(self.stop(), 'watched')
        self.reply.assert_called_once()

    def test_first_sample_while_paused_cannot_claim_prior_time(self):
        self.start(initial_sample=False)
        self.event('onPlayBackPaused')
        self.assertTrue(self.evidence.observe(self.selection, 'pause', 0))
        self.assertTrue(self.measure(0, 10))
        self.event('onPlayBackResumed')
        self.assertTrue(self.evidence.observe(self.selection, 'resume', 100 * 10**9))
        self.assertFalse(self.measure(90, 101))
        self.assertEqual(self.stop(), 'unverified')
        self.reply.assert_not_called()
