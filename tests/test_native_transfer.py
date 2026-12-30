"""Transfer from one stopped recording to another explicit selection."""
from copy import copy
import unittest
from unittest.mock import Mock

from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_playback import EventResult, LocalSelection, PlaybackResult
from tools.native_resume import ResumeTransfer


class ResumeTransferTests(unittest.TestCase):
    def selection(self, attempt, choice=0, owner=lambda: 4):
        selected = LocalSelection(RecordingPlayer(), attempt, 4, lambda: False, owner,
                                  confirmed=MOVIE, candidates=[source(), source(SECOND)])
        self.assertEqual(selected.choose(lambda _: choice), PlaybackResult.ACCEPTED)
        self.assertEqual(selected.observe(attempt, 4, 1, 'av_started'), EventResult.ACCEPTED)
        return selected

    def setUp(self):
        self.generation = 4
        self.previous = self.selection(1, owner=lambda: self.generation)
        self.assertEqual(self.previous.observe(1, 4, 2, 'sample', 19.5, 120), EventResult.ACCEPTED)
        self.assertEqual(self.previous.observe(1, 4, 3, 'stopped'), EventResult.ACCEPTED)
        self.transfer = ResumeTransfer(self.previous)
        self.seeks = []

    def test_standalone_source_replacement_during_prompt_blocks_seek(self):
        current = self.selection(2)

        def accept(_):
            self.previous._player = RecordingPlayer()
            return True

        prompt = Mock(side_effect=accept)
        self.assertFalse(self.transfer.offer(current, prompt, self.seeks.append))
        prompt.assert_called_once_with(19.5)
        self.assertEqual(self.seeks, [])

    def test_standalone_destination_replacement_after_last_source_check_blocks_seek(self):
        current = self.selection(2)
        replacement = RecordingPlayer()
        prompt = Mock(return_value=True)

        def swap():
            current._player = replacement
            return 4

        def source_owner():
            if prompt.called:
                current._current = swap
            return 4

        self.previous._current = source_owner
        self.assertFalse(self.transfer.offer(current, prompt, self.seeks.append))
        self.assertIs(current._player, replacement)
        self.assertEqual(self.seeks, [])

    def test_copy_cannot_duplicate_a_resume_decision_across_destinations(self):
        with self.assertRaisesRegex(TypeError, '^noncopyable_resume_transfer$'):
            copy(self.transfer)
        prompt = Mock(return_value=True)
        self.assertTrue(self.transfer.offer(self.selection(2), prompt, self.seeks.append))
        self.assertFalse(self.transfer.offer(self.selection(3), prompt, self.seeks.append))
        prompt.assert_called_once_with(19.5)
        self.assertEqual(self.seeks, [19.5])

    def test_nested_offer_cannot_redirect_or_repeat_the_seek(self):
        current, other = self.selection(2), self.selection(3)
        nested = Mock(return_value=True)
        results = []

        def accept(_):
            results.append(self.transfer.offer(other, nested, self.seeks.append))
            return True

        self.assertTrue(self.transfer.offer(current, accept, self.seeks.append))
        self.assertEqual(results, [False])
        self.assertFalse(self.transfer.offer(other, nested, self.seeks.append))
        nested.assert_not_called()
        self.assertEqual(self.seeks, [19.5])
        self.assertIsNone(current.snapshot().position)

    def test_wrong_attempt_or_file_consumes_transfer_before_prompt(self):
        prompt = Mock(return_value=True)
        for current in (Mock(), self.previous, self.selection(1), self.selection(2, choice=1)):
            transfer = ResumeTransfer(self.previous)
            self.assertFalse(transfer.offer(current, prompt, self.seeks.append))
            self.assertFalse(transfer.offer(self.selection(3), prompt, self.seeks.append))
        prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_source_ownership_loss_during_prompt_blocks_seek_on_still_active_destination(self):
        current = self.selection(2)

        def accept(_):
            self.generation += 1
            return True

        self.assertFalse(self.transfer.offer(current, accept, self.seeks.append))
        self.assertEqual(self.generation, 5)
        self.assertEqual(current.snapshot().state, 'playing')
        self.assertEqual(self.seeks, [])

    def test_destination_activity_during_source_recheck_blocks_seek(self):
        current = self.selection(2)
        events = []
        armed = False

        def owner():
            if armed and not events:
                events.append(current.observe(2, 4, 2, 'sample', 6, 120))
            return 4

        previous = self.selection(3, owner=owner)
        previous.observe(3, 4, 2, 'sample', 45, 120)
        previous.observe(3, 4, 3, 'stopped')

        def accept(_):
            nonlocal armed
            armed = True
            return True

        self.assertFalse(ResumeTransfer(previous).offer(current, accept, self.seeks.append))
        self.assertEqual(events, [EventResult.ACCEPTED])
        self.assertEqual(self.seeks, [])
