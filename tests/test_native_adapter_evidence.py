"""Follow one tagged synthetic episode through evidence, review and explicit Next."""
import unittest
from unittest.mock import Mock

from test_native_next import NEXT
from test_native_playback import EPISODE, FIXTURE
from test_native_selection import SECOND, source
from test_native_series_offer import rows
from test_resume_prompt import NOW
from tools.completion_next import review_and_offer
from tools.completion_review import CompletionReview
from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult, PlaybackResult
from tools.resume_choice import Activity
from tools.resume_prompt import ResumeView


NS = 1_000_000_000


class AdapterEvidenceTests(unittest.TestCase):
    def setUp(self, **options):
        self.owner = Mock(return_value=4)
        self.record = Mock(return_value=None)
        self.position = Mock(return_value=0)
        self.adapter = self.recorder(**options)
        self.session = self.adapter.session
        self.reply = Mock(return_value='scrobble')
        self.review = CompletionReview(self.session, exclusive=lambda: True, unmodified=lambda *_: True,
                                       played_through=self.adapter.evidence, outcome=self.reply)
        self.series = Mock(return_value=rows())
        self.next_prompt = Mock(return_value=True)
        remote = Activity('synthetic-a', 4, EPISODE, 'cut', 100, NOW, 25, True)
        self.read = Mock(return_value=ResumeView('synthetic-a', FIXTURE, 'cut', 100, None, remote))

    def recorder(self, **options):
        return RecordingAdapter(4, lambda: False, self.owner, record=self.record,
                                playing_file=lambda: FIXTURE, position=self.position, duration=lambda: 100,
                                resume_account='synthetic-a', **options)

    def choose(self, adapter):
        self.assertEqual(adapter.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0),
                         PlaybackResult.ACCEPTED)
        return (self.record.call_args.args[1],)

    def event(self, name, at_ns=None):
        deliver = self.adapter.capture(name, origins=self.tags, at_ns=at_ns)
        self.assertEqual(deliver(), EventResult.ACCEPTED)
        self.assertEqual(deliver(), EventResult.STALE)

    def start(self, at_ns=0):
        self.tags = self.choose(self.adapter)
        self.episode = self.session.current
        self.event('onAVStarted', at_ns)
        self.assertEqual(self.review.report(self.episode), 'recorded')

    def decide(self, answer, started_ns=0):
        return self.adapter.resume(origins=self.tags, started_ns=started_ns, as_of=NOW,
                                   read=self.read, prompt=lambda *_: answer)

    def measure(self, position, seconds, *, seek=False):
        self.position.return_value = position
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=seconds * NS, seek=seek), EventResult.ACCEPTED)

    def offer(self):
        return review_and_offer(self.review, self.episode, NEXT, self.series, self.next_prompt)

    def unverified(self):
        self.event('onPlayBackEnded')
        self.assertEqual(self.offer(), ('unverified', False))
        self.reply.assert_not_called()
        self.series.assert_not_called()
        self.next_prompt.assert_not_called()

    def test_start_over_landing_pause_and_continuous_viewing_allow_one_explicit_successor(self):
        self.start()
        self.assertEqual(self.decide('beginning'), ('beginning', None))
        self.position.assert_not_called()
        self.assertTrue(self.adapter.observe_landing(NS, origins=self.tags))
        self.position.assert_called_once_with()
        self.measure(10, 11)
        self.event('onPlayBackPaused', 11 * NS)
        self.event('onPlayBackResumed', 71 * NS)
        self.measure(95, 156)
        self.event('onPlayBackEnded')
        self.assertEqual(self.offer(), ('watched', True))
        self.assertEqual(self.offer(), ('duplicate', False))
        self.reply.assert_called_once()
        title, generation, attempt, sample = self.reply.call_args.args
        self.assertEqual((title, generation, attempt, sample.position, sample.state), (EPISODE, 4, 1, 95, 'ended'))
        self.next_prompt.assert_called_once_with(NEXT)
        self.record.assert_called_once()
        self.assertEqual(self.session.choose_next(self.episode, [source(SECOND, NEXT)], lambda _: 0),
                         PlaybackResult.ACCEPTED)
        self.assertEqual(self.record.call_args.args[0], SECOND)
        self.assertIsNot(self.record.call_args.args[1], self.tags[0])

    def test_resume_skips_prefix_even_with_enough_elapsed_time(self):
        self.start(at_ns=None)  # Legacy start timestamp supplied by the resume call.
        self.assertEqual(self.decide(0), ('resume', 25))
        self.position.return_value = 25
        self.assertTrue(self.adapter.observe_landing(25 * NS, origins=self.tags))
        self.measure(95, 100)
        self.unverified()

    def test_rewind_after_resume_can_establish_coverage_from_zero(self):
        self.start(at_ns=None)
        self.assertEqual(self.decide(0), ('resume', 25))
        self.position.return_value = 25
        self.assertTrue(self.adapter.observe_landing(NS, origins=self.tags))
        self.measure(0, 2, seek=True)
        self.measure(95, 97)
        self.event('onPlayBackStopped')
        self.assertEqual(self.offer(), ('watched', False))
        self.series.assert_not_called()

    def test_choice_and_landing_cannot_be_replaced_by_ordinary_sample(self):
        for answer in ('beginning', 'cancel'):
            self.start()
            self.assertEqual(self.decide(answer), ('beginning' if answer == 'beginning' else 'cancelled', None))
            self.measure(0, 1)
            self.assertFalse(self.adapter.observe_landing(NS, origins=self.tags))
            self.measure(95, 96)
            self.unverified()

    def test_different_start_clock_cannot_replace_original_or_open_private_read(self):
        self.start(NS)
        self.assertEqual(self.decide(0), ('stale', None))
        self.read.assert_not_called()
        self.assertEqual(self.decide('beginning', NS), ('beginning', None))
        self.assertTrue(self.adapter.observe_landing(NS, origins=self.tags))
        self.measure(95, 96)
        self.event('onPlayBackEnded')
        self.assertEqual(self.offer(), ('watched', True))

    def test_seek_never_earns_skipped_time_even_if_timer_read_fails(self):
        for position, result in ((85, EventResult.ACCEPTED), (None, EventResult.INVALID)):
            self.start()
            self.measure(0, 0)
            self.position.return_value = position
            self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=90 * NS, seek=True), result)
            self.measure(95, 100)
            self.unverified()

    def test_seek_queued_after_start_closes_resume_before_delivery_and_waits_for_landing(self):
        self.tags = self.choose(self.adapter)
        start = self.adapter.capture('onAVStarted', origins=self.tags, at_ns=0)
        seek = self.adapter.capture('onPlayBackSeek', origins=self.tags)
        self.assertEqual(start(), EventResult.ACCEPTED)
        self.assertEqual(self.decide(0), ('stale', None))
        self.read.assert_not_called()
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=NS), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(seek(), EventResult.ACCEPTED)
        self.assertEqual(self.decide(0), ('stale', None))
        self.measure(70, 10)
        self.event('onPlayBackStopped')
        self.assertEqual(self.session.current.stopped_bookmark()['position'], 70)

    def test_seek_delivered_ahead_of_queued_start_cannot_supply_av_evidence(self):
        self.tags = self.choose(self.adapter)
        start = self.adapter.capture('onAVStarted', origins=self.tags, at_ns=0)
        self.event('onPlayBackSeek')
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=NS), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(start(), EventResult.ACCEPTED)
        self.assertEqual(self.decide(0), ('stale', None))
        self.read.assert_not_called()
        self.measure(10, 2)
        self.event('onPlayBackStopped')
        self.assertEqual(self.session.current.stopped_bookmark()['position'], 10)

    def test_seek_captured_before_any_start_cannot_cancel_later_resume(self):
        self.tags = self.choose(self.adapter)
        early = self.adapter.capture('onPlayBackSeek', origins=self.tags)
        self.event('onAVStarted', 0)
        self.assertEqual(early(), EventResult.STALE)
        self.assertEqual(self.decide(0), ('resume', 25))

    def test_tagged_forward_seek_excludes_skipped_time_even_after_a_long_gap(self):
        self.start()
        self.measure(0, 0)
        self.event('onPlayBackSeek')
        self.measure(85, 90)
        self.measure(95, 100)
        self.unverified()

    def test_paused_rewind_can_recover_coverage_after_rewatching(self):
        self.start()
        self.measure(0, 0)
        self.measure(20, 20)
        self.event('onPlayBackPaused', 20 * NS)
        self.event('onPlayBackSeek')
        self.measure(5, 21)
        self.event('onPlayBackResumed', 30 * NS)
        self.measure(95, 120)
        self.event('onPlayBackStopped')
        self.assertEqual(self.episode.stopped_bookmark()['position'], 95)
        self.assertEqual(self.offer(), ('watched', False))

    def test_stop_before_seek_landing_retires_old_bookmark_and_completion(self):
        self.start()
        self.measure(0, 0)
        self.measure(95, 95)
        delayed = self.adapter.capture('onPlayBackSeek', origins=self.tags)
        self.event('onPlayBackStopped')
        self.assertIsNone(self.episode.stopped_bookmark())
        self.assertEqual(self.offer(), ('unverified', False))
        self.reply.assert_not_called()
        self.start()
        self.assertEqual(delayed(), EventResult.STALE)
        self.measure(0, 0)
        self.measure(95, 95)
        self.event('onPlayBackStopped')
        self.assertEqual(self.offer(), ('watched', False))

    def test_newest_seek_owns_landing_and_interrupts_a_timer_pair(self):
        self.start()
        self.measure(0, 0)
        pending = []

        def scrub():
            for _ in range(2):
                pending.append(self.adapter.capture('onPlayBackSeek', origins=self.tags))
            return 30

        self.position.side_effect = scrub
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=30 * NS), EventResult.STALE)
        self.position.side_effect = None
        self.position.reset_mock()
        self.assertEqual(pending[0](), EventResult.STALE)
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=31 * NS), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(pending[1](), EventResult.ACCEPTED)
        self.measure(60, 32)
        self.event('onPlayBackStopped')
        self.assertEqual(self.episode.stopped_bookmark()['position'], 60)

    def test_seek_during_ownership_probe_waits_for_new_readings(self):
        self.start()
        pending = []

        def owner():
            if not pending:
                pending.append(self.adapter.capture('onPlayBackSeek', origins=self.tags))
            return 4

        self.owner.side_effect = owner
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=NS), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(pending[0](), EventResult.ACCEPTED)
        self.measure(25, 2)
        self.event('onPlayBackStopped')
        self.assertEqual(self.episode.stopped_bookmark()['position'], 25)

    def test_manual_scrub_cannot_prove_a_pending_resume_even_at_identical_offset(self):
        self.start()
        self.assertEqual(self.decide(0), ('resume', 25))
        self.position.return_value = 25
        self.event('onPlayBackSeek')
        self.assertFalse(self.adapter.observe_landing(NS, origins=self.tags))
        self.position.assert_not_called()
        self.measure(25, 2)
        self.event('onPlayBackStopped')
        self.assertEqual(self.episode.stopped_bookmark()['position'], 25)

    def test_paused_time_cannot_cover_a_jump(self):
        self.start()
        self.measure(0, 0)
        self.event('onPlayBackPaused', NS)
        self.event('onPlayBackResumed', 100 * NS)
        self.measure(95, 105)
        self.unverified()

    def test_invalid_pause_timestamp_cannot_hide_an_interruption(self):
        self.start()
        self.measure(0, 0)
        pause = self.adapter.capture('onPlayBackPaused', origins=self.tags, at_ns=True)
        self.assertEqual(pause(), EventResult.INVALID)
        self.measure(95, 100)
        self.unverified()

    def test_missing_timer_pair_breaks_continuity(self):
        self.start()
        self.measure(0, 0)
        self.position.side_effect = RuntimeError
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=NS), EventResult.INVALID)
        self.position.side_effect = None
        self.measure(95, 100)
        self.unverified()

    def test_failed_activity_recheck_cannot_be_replaced_by_another_zero(self):
        self.start()
        self.assertEqual(self.decide('beginning'), ('beginning', None))
        self.read.return_value = None
        self.assertFalse(self.adapter.observe_landing(NS, origins=self.tags))
        self.measure(0, 2)
        self.measure(95, 100)
        self.unverified()

    def test_wrong_or_ambiguous_origin_cannot_supply_zero_or_end(self):
        self.start()
        other = self.choose(self.recorder())
        for tags in ((), other, self.tags + other):
            self.assertEqual(self.adapter.sample(origins=tags, at_ns=0), EventResult.INVALID)
            self.assertEqual(self.adapter.capture('onPlayBackEnded', origins=tags)(), EventResult.INVALID)
        self.position.assert_not_called()
        self.measure(95, 100)
        self.unverified()

    def test_untimed_sample_or_untagged_terminal_breaks_coverage(self):
        self.start()
        self.measure(0, 0)
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.ACCEPTED)
        self.measure(95, 100)
        self.unverified()
        self.start()
        self.measure(0, 0)
        self.measure(95, 100)
        self.assertEqual(self.session.callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        self.assertEqual(self.offer(), ('unverified', False))
        self.reply.assert_not_called()

    def test_profile_replacement_after_tagged_end_vetoes_review_at_equal_generation(self):
        self.start()
        self.measure(0, 0)
        self.measure(95, 100)
        self.event('onPlayBackEnded')
        self.adapter._resume_account = 'synthetic-b'
        self.assertEqual(self.offer(), ('unverified', False))
        self.reply.assert_not_called()
        self.series.assert_not_called()

    def test_late_timer_cannot_change_last_measurement_or_revoke_completion(self):
        self.start()
        self.measure(0, 0)
        self.measure(95, 100)
        end = self.adapter.capture('onPlayBackEnded', origins=self.tags)
        self.position.reset_mock()
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=101 * NS), EventResult.STALE)
        self.assertEqual(end(), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.sample(origins=self.tags, at_ns=102 * NS), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(self.offer(), ('watched', True))

    def test_synchronous_av_start_observed_after_dispatch(self):
        def started(item, origin):
            return_values.append(self.adapter.capture('onAVStarted', origins=(origin,), at_ns=0)())

        return_values = []
        self.record.side_effect = started
        self.tags = self.choose(self.adapter)
        self.assertEqual(return_values, [EventResult.ACCEPTED])
        self.episode = self.session.current
        self.assertEqual(self.review.report(self.episode), 'recorded')
        self.measure(0, 0)
        self.measure(95, 100)
        self.reply.return_value = 'pause'
        self.event('onPlayBackEnded')
        self.assertEqual(self.offer(), ('resume', False))
        self.series.assert_not_called()
