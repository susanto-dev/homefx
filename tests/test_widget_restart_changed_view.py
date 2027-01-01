"""Discard changed restart evidence before reopening the saved Video stop."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase

import test_widget_restart_comparison as saved
from test_restart_progress import progress


class ChangedRestartViewTests(TestCase):
    def setUp(self):
        self.flow = flow = saved.RestartComparisonTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(flow.tearDown)
        self.case = flow.case
        self.stop = flow.replay.restart.read

    def reads(self):
        return self.case.read.call_count, self.flow.read_trakt.call_count, self.stop.call_count

    def test_cancel_does_not_reopen_progress_or_arm_a_landing(self):
        self.case.prompt.return_value = 'cancel'
        self.assertEqual(self.flow.decide(), ('cancelled', None))
        self.assertEqual(self.flow.decide(), saved.STALE)
        self.assertFalse(self.flow.replay.land())
        self.assertEqual(self.reads(), (1, 2, 2))

    def test_edition_changes_during_start_over_before_either_private_read(self):
        def change(*_):
            self.case.view = replace(self.case.view, edition='another')
            return 'beginning'

        self.case.prompt.side_effect = change
        self.assertEqual(self.flow.decide(), saved.STALE)
        self.case.prompt.assert_called_once()
        self.assertFalse(self.flow.replay.land())
        self.assertEqual(self.reads(), (2, 2, 2))

    def test_corrected_pause_spends_consent_but_a_fresh_attempt_can_resume(self):
        def rewind(*_):
            self.flow.remote = replace(self.flow.remote, position=900)
            return 0

        self.case.prompt.side_effect = rewind
        self.assertEqual(self.flow.decide(), saved.STALE)
        self.assertEqual(self.flow.decide(), saved.STALE)
        self.assertFalse(self.flow.replay.land())
        self.assertEqual(self.reads(), (2, 3, 2))

        self.case.prompt.side_effect = None
        self.flow.replay.reopen()
        self.assertEqual(self.flow.decide(), ('resume', 900))
        self.case.sample(900)
        self.assertTrue(self.flow.replay.land())
        self.assertEqual(self.reads(), (5, 9, 8))

    def test_changed_duration_at_landing_cannot_be_retried_after_restoration(self):
        self.assertEqual(self.flow.decide(), ('resume', 1200))
        self.case.sample(1200)
        original = self.case.view
        self.case.view = replace(original, duration=7201)
        self.assertFalse(self.flow.replay.land())
        self.case.view = original
        self.assertFalse(self.flow.replay.land())
        self.assertEqual(self.reads(), (3, 4, 4))

    def test_changed_older_completion_vetoes_matching_pause_before_checkpoint(self):
        pair = progress(self.case.origin.identity, duration=7200, as_of=saved.NOW)
        self.flow.remote = pair
        self.assertEqual(self.flow.decide(), ('resume', 40))
        self.case.sample(40)
        revised = replace(pair.completion, at=pair.completion.at - timedelta(seconds=1))
        self.flow.remote = replace(pair, completion=revised)
        self.assertFalse(self.flow.replay.land())
        self.assertEqual(self.reads(), (3, 5, 4))
