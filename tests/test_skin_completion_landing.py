"""A resumed recording can earn fresh coverage only after a measured rewind."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_completion as completion
from test_local_restart import CUT, FILE
from tools.native_playback import EventResult


class SavedCompletionLandingTests(TestCase):
    def open(self, *, series=False, search=False, beginning=False):
        case = self.case = completion.SkinCompletionTests()
        self.addCleanup(case.doCleanups)
        case.open(series=series, search=search, start=False)
        self.assertTrue(case.review.start(case.handle, at_ns=0, **case.options))
        picker = Mock(return_value=1 if beginning else 0)
        choice = case.video.saved_startup(case.handle, restart=case.case.restart, started_ns=0,
                                          picker=picker, **case.options)
        picker.assert_called_once()
        self.assertEqual(choice, ('beginning', None) if beginning else ('resume', 127))
        case.position.return_value = 0 if beginning else 127
        return case

    def land(self):
        case = self.case
        self.assertTrue(case.review.landing(case.handle, 1_000_000_000))
        self.assertFalse(case.review.landing(case.handle, 2_000_000_000))
        case.position.assert_called_once()
        case.duration.assert_called_once()
        self.assertEqual(case.handle.sequence, 2)
        case.outcome.assert_not_called()

    def rewind(self, position):
        case = self.case
        self.assertEqual(case.video.capture_seek(case.handle)(), EventResult.ACCEPTED)
        self.assertTrue(case.measure(position, 3))

    def unverified(self):
        case = self.case
        case.event('onPlayBackEnded')
        self.assertEqual(case.finish(), ('unverified', False))
        case.outcome.assert_not_called()
        case.unchanged()

    def test_saved_search_episode_rewind_and_continuous_rewatch_retires_only_on_verified_reply(self):
        case = self.open(search=True, series=True)
        self.land()
        self.assertTrue(case.measure(128, 2))
        self.rewind(0)
        self.assertTrue(case.measure(7000, 7003))
        case.unchanged()
        case.event('onPlayBackEnded')
        self.assertEqual(case.finish(), ('watched', True))
        case.outcome.assert_called_once()
        self.assertEqual(case.video.take_focus(case.handle), case.card)
        reopened = case.case.video.reopen_checkpoint()
        result = reopened.read(*case.case.scope, case.case.origin.identity, FILE, CUT,
                               episode_id=22, include_completion=True)
        self.assertTrue(result.completed)

    def test_home_start_over_still_requires_zero_and_elapsed_time(self):
        case = self.open(beginning=True)
        self.land()
        self.assertTrue(case.measure(7000, 7001))
        case.event('onPlayBackStopped')
        self.assertEqual(case.finish(), ('watched', True))
        self.assertEqual(case.video.take_focus(case.handle), case.card)

    def test_elapsed_time_after_resume_cannot_cover_missing_prefix(self):
        case = self.open()
        self.land()
        self.assertTrue(case.measure(7000, 7010))
        self.unverified()

    def test_rewind_short_of_zero_leaves_gap(self):
        case = self.open()
        self.land()
        self.rewind(1)
        self.assertTrue(case.measure(7000, 7010))
        self.unverified()

    def test_time_spent_before_rewind_does_not_cover_later_jump(self):
        case = self.open()
        self.land()
        self.rewind(0)
        self.assertFalse(case.measure(7000, 7002))
        self.unverified()

    def test_wrong_offset_or_duration_cannot_seed_a_later_rewatch(self):
        for position, duration in ((0, 7200), (127, 7201)):
            with self.subTest(position=position, duration=duration):
                case = self.open()
                case.position.return_value = position
                case.duration.return_value = duration
                self.assertFalse(case.review.landing(case.handle, 1))
                self.assertFalse(case.review.landing(case.handle, 2))
                self.unverified()

    def test_resume_and_stop_without_coverage_saves_new_position_but_never_reports(self):
        case = self.open(search=True)
        self.land()
        self.assertTrue(case.measure(327, 201))
        case.event('onPlayBackStopped')
        self.assertEqual(case.finish(), ('unverified', False))
        case.outcome.assert_not_called()
        self.assertTrue(case.save_stop())
        self.assertEqual(case.video.take_focus(case.handle), case.card)
        reopened = case.case.video.reopen_checkpoint()
        result = reopened.read(*case.case.scope, case.case.grant["identity"], FILE, CUT)
        self.assertEqual(result.position, 327)
        self.assertFalse(result.completed)

    def test_newer_progress_during_landing_remains_authoritative(self):
        case = self.open(series=True)
        case.case.save_stop(40, completion.END)
        self.assertFalse(case.review.landing(case.handle, 1))
        case.event('onPlayBackEnded')
        self.assertEqual(case.finish(), ('unverified', False))
        case.outcome.assert_not_called()
        reopened = case.case.video.reopen_checkpoint()
        result = reopened.read(*case.case.scope, case.case.origin.identity, FILE, CUT, episode_id=22)
        self.assertEqual(result.position, 40)

    def test_manual_seek_cannot_substitute_for_startup_measurement(self):
        case = self.open()
        self.assertEqual(case.video.capture_seek(case.handle)(), EventResult.ACCEPTED)
        self.assertFalse(case.review.landing(case.handle, 1))
        case.position.assert_not_called()
        self.rewind(0)
        self.assertTrue(case.measure(7000, 7003))
        self.unverified()
