"""A rejected restart offer does not need to reopen the private stop."""
from dataclasses import replace
from unittest import TestCase

import test_tagged_restart_comparison as tagged
import test_widget_restart_comparison as saved


class RestartReplyTests(TestCase):
    def open(self, flow):
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(flow.tearDown)
        return flow

    def test_newer_completion_before_the_dialog_ends_this_attempt_without_extra_reads(self):
        flow = self.open(saved.RestartComparisonTests())
        flow._complete_during_check(2)
        self.assertEqual(flow.decide(), saved.STALE)
        self.assertTrue(flow.remote.completed)
        flow.case.prompt.assert_not_called()
        self.assertFalse(flow.replay.land())
        self.assertEqual(flow.decide(), saved.STALE)
        self.assertEqual((flow.case.read.call_count, flow.read_trakt.call_count,
                          flow.replay.restart.read.call_count), (1, 2, 2))

    def test_tagged_stop_survives_unanswered_or_invalid_prompt_without_another_private_read(self):
        flow = self.open(tagged.TaggedRestartComparisonTests())
        for reply in (None, -1, True, 1, 'cancel'):
            with self.subTest(reply=reply):
                flow.reopen()
                flow.replay.prompt.return_value = reply
                expected = ('cancelled', None) if reply == 'cancel' else tagged.STALE
                self.assertEqual(flow.decide(), expected)
                self.assertEqual(flow.decide(), tagged.STALE)
                self.assertFalse(flow.replay.land())
                flow.replay.prompt.assert_called_once()
                flow.replay.position.assert_not_called()
                self.assertEqual((flow.read.call_count, flow.checkpoint.call_count), (2, 2))
                self.assertEqual(flow.path.read_bytes(), flow.saved)

    def test_different_cut_requires_a_confirmed_visible_index_before_reopening(self):
        flow = self.open(tagged.TaggedRestartComparisonTests())
        flow.remote = replace(flow.remote, edition='other')
        for reply in (0, ('confirm', True), ('confirm', 2), ('skip', 1)):
            with self.subTest(reply=reply):
                flow.reopen()
                flow.replay.prompt.return_value = reply
                self.assertEqual(flow.decide(), tagged.STALE)
                self.assertEqual(flow.replay.prompt.call_args.args[0].state, 'review_media')
                self.assertEqual((flow.read.call_count, flow.checkpoint.call_count), (2, 2))
        flow.reopen()
        flow.replay.prompt.return_value = ('confirm', 1)
        self.assertEqual(flow.decide(), ('resume', 40))
        self.assertEqual((flow.read.call_count, flow.checkpoint.call_count), (4, 4))
        self.assertTrue(flow.replay.land())

    def test_valid_start_over_and_resume_still_reject_a_changed_pause(self):
        flow = self.open(tagged.TaggedRestartComparisonTests())
        for reply in ('beginning', 0):
            with self.subTest(reply=reply):
                flow.reopen()

                def rewind(*_):
                    flow.remote = replace(flow.remote, position=flow.remote.position - 1)
                    return reply

                flow.replay.prompt.side_effect = rewind
                self.assertEqual(flow.decide(), tagged.STALE)
                self.assertFalse(flow.replay.land())
                self.assertEqual((flow.read.call_count, flow.checkpoint.call_count), (3, 3))
