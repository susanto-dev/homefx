"""Saved Home and Search coverage during a synchronous fabricated subtitle search."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_completion as completion
from tools.native_playback import EventResult


NS = completion.SECOND_NS


class CompletionSubtitleTests(TestCase):
    def open(self, **options):
        case = completion.SkinCompletionTests()
        self.addCleanup(case.doCleanups)
        case.open(**options)
        self.assertTrue(case.measure(100))
        case.position.reset_mock()
        case.duration.reset_mock()
        return case

    def dialog(self, case, *, ticks=(110, 125, 150), resume=160, playing=False):
        observed = []

        def show():
            if not playing:
                case.event('onPlayBackPaused')
                observed.append(case.review.transition(case.handle, 100 * NS))
            for tick in ticks:
                observed.append(case.review.sample(case.handle, tick * NS))
            if not playing:
                case.event('onPlayBackResumed')
                observed.append(case.review.transition(case.handle, resume * NS))
            return 'cancelled'

        result = case.review.subtitles(case.handle, show, requested=True)
        self.assertEqual(result.state, 'cancelled')
        case.position.assert_not_called()
        case.duration.assert_not_called()
        return observed

    def unverified(self, case):
        case.event('onPlayBackEnded')
        self.assertEqual(case.finish(), ('unverified', False))
        case.outcome.assert_not_called()
        case.unchanged()

    def test_manual_search_preserves_continuous_viewing_and_exact_return(self):
        for search in (False, True):
            with self.subTest(search=search):
                case = self.open(series=search, search=search)
                self.assertEqual(self.dialog(case), [True, False, False, False, True])
                self.assertTrue(case.measure(7000, 7060))
                case.event('onPlayBackEnded')
                self.assertEqual(case.finish(), ('watched', True))
                case.outcome.assert_called_once()
                self.assertEqual(case.video.take_focus(case.handle), case.card)
                self.assertIsNone(case.video.take_focus(case.handle))

    def test_pause_before_search_keeps_latest_poll_time_until_resume_after_close(self):
        case = self.open()
        case.event('onPlayBackPaused')
        self.assertTrue(case.review.transition(case.handle, 100 * NS))
        self.assertTrue(case.measure(100, 110))
        case.position.reset_mock()
        case.duration.reset_mock()
        polls = []

        def show():
            polls.append(case.review.sample(case.handle, 150 * NS))
            return 'no_match'

        self.assertEqual(case.review.subtitles(case.handle, show, requested=True).state, 'no_match')
        self.assertEqual(polls, [False])
        case.position.assert_not_called()
        case.duration.assert_not_called()
        case.event('onPlayBackResumed')
        self.assertFalse(case.review.transition(case.handle, 145 * NS))
        self.unverified(case)

    def test_paused_time_or_an_interrupted_measurement_cannot_count(self):
        for options in ({}, dict(ticks=(90,)), dict(ticks=(130, 120)), dict(resume=140), dict(playing=True)):
            with self.subTest(options=options):
                case = self.open()
                self.dialog(case, **options)
                self.assertFalse(case.measure(7000, 7060 if options else 7000))
                self.unverified(case)

    def test_nested_search_and_queued_resume_cannot_read_timers_or_replace_the_dialog(self):
        case = self.open()
        nested = Mock()
        results = []

        def show():
            results.append(case.review.subtitles(case.handle, nested, requested=True).state)
            case.event('onPlayBackPaused')
            results.append(case.review.transition(case.handle, 100 * NS))
            resume = case.handle.callback('onPlayBackResumed')
            results.append(case.review.sample(case.handle, 120 * NS))
            results.append(resume())
            results.append(case.review.transition(case.handle, 140 * NS))
            return 'selected'

        self.assertEqual(case.review.subtitles(case.handle, show, requested=False).state, 'ignored')
        self.assertEqual(results, [])
        self.assertEqual(case.review.subtitles(case.handle, show, requested=True).state, 'selected')
        self.assertEqual(results, ['busy', True, False, EventResult.ACCEPTED, False])
        nested.assert_not_called()
        case.position.assert_not_called()
        case.duration.assert_not_called()
        self.unverified(case)
