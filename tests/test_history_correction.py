"""Fabricated per-viewing corrections. No account, transport or profile."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import Mock

from tools.history_correction import HistoryCorrection, HistoryView
from resources.lib.trakt_actions import ActionResult


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
EARLY = (87, NOW - timedelta(days=1))
LATE = (12, NOW)
TITLE = HistoryView(1, 'movie', 42, (LATE, EARLY), True)
REMOVED = ActionResult('confirmed', 'removed')
LOST = ActionResult('uncertain', 'request_outcome_unknown')


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.account = 1
        self.reporter = True
        self.read = Mock(return_value=TITLE)
        self.record = Mock(return_value=REMOVED)
        self.confirm = Mock(return_value=True)
        self.flow = self.build(TITLE)

    def build(self, view):
        return HistoryCorrection(view, lambda: self.account, lambda: self.reporter,
                                 self.read, self.record)

    def test_latest_by_time_or_explicit_older_play_preserves_other_viewing(self):
        for operation, args, target in (('undo_latest', {}, LATE),
                                        ('remove_selected', {'viewing_id': 87}, EARLY)):
            flow = self.build(TITLE)
            self.read.return_value = replace(TITLE, plays=(EARLY, LATE))
            self.assertEqual(flow.choose(operation, self.confirm, **args), 'still_watched')
            intent = self.confirm.call_args.args[0]
            self.assertEqual((intent.viewing_id, intent.watched_at), target)
            self.assertTrue(intent.stays_watched)
            self.assertNotIn('2026', repr(intent))
            self.record.assert_called_with(intent)
            self.assertEqual(flow.choose(operation, self.confirm, **args), 'closed')
        self.assertEqual(self.record.call_count, 2)

    def test_reject_bulk_or_ambiguous_selection_before_prompt(self):
        for view, operation, args in (
                (TITLE, 'clear', {}), (TITLE, 'remove_selected', {'viewing_id': True}),
                (TITLE, 'remove_selected', {'viewing_id': 42}), (TITLE, 'undo_latest', {'viewing_id': 12}),
                (replace(TITLE, complete=False), 'undo_latest', {}),
                (replace(TITLE, generation=True), 'undo_latest', {}),
                (replace(TITLE, plays=(EARLY, EARLY)), 'undo_latest', {}),
                (replace(TITLE, plays=(LATE, (13, NOW))), 'undo_latest', {}),
                (TITLE, 'mark_watched', {'watched_at': NOW}),
                (TITLE, 'mark_watched', {'watched_at': NOW.replace(tzinfo=None)})):
            self.assertEqual(self.build(view).choose(operation, self.confirm, **args), 'invalid')
        self.confirm.assert_not_called()
        self.record.assert_not_called()

    def test_rejected_action_is_distinct_from_a_rejected_retry_after_lost_reply(self):
        rejected = ActionResult('failed', 'forbidden')
        self.record.side_effect = [rejected, LOST, rejected]
        self.assertEqual(self.flow.choose('undo_latest', self.confirm), 'failed')
        self.assertEqual(self.flow.check(), 'closed')
        fresh = self.build(TITLE)
        self.assertEqual(fresh.choose('undo_latest', self.confirm), 'pending')
        self.assertEqual(fresh.check(retry_removal=self.confirm), 'pending')
        self.assertEqual(fresh.check(), 'unchanged')

    def test_lost_removal_reconciles_only_exact_remaining_plays(self):
        self.record.side_effect = TimeoutError('synthetic private detail')
        self.assertEqual(self.flow.choose('undo_latest', self.confirm), 'pending')
        self.assertEqual(self.flow.choose('undo_latest', self.confirm), 'pending')
        observed = replace(TITLE, plays=(EARLY,))
        self.read.side_effect = [TimeoutError(), replace(observed, complete=False),
                                 replace(observed, kind='episode'), replace(observed, trakt_id=43),
                                 replace(observed, generation=True), replace(observed, plays=()),
                                 replace(observed, plays=(LATE,)), observed]
        for _ in range(7):
            self.assertEqual(self.flow.check(), 'pending')
        self.assertEqual(self.flow.check(), 'still_watched')
        self.record.assert_called_once()
        self.confirm.assert_called_once()

    def test_removal_retry_needs_unchanged_view_and_fresh_consent(self):
        only = replace(TITLE, plays=(LATE,))
        flow = self.build(only)
        self.read.return_value = only
        self.record.side_effect = [LOST, REMOVED]
        self.assertEqual(flow.choose('undo_latest', self.confirm), 'pending')
        self.assertEqual(flow.check(), 'unchanged')
        self.assertEqual(flow.check(retry_removal=lambda _: False), 'cancelled')
        self.record.assert_called_once()
        self.assertEqual(flow.check(retry_removal=self.confirm), 'confirmed')
        self.assertEqual(self.record.call_count, 2)
        self.assertEqual(self.confirm.call_count, 2)
        self.assertFalse(self.record.call_args.args[0].stays_watched)

    def test_lost_episode_mark_is_never_replayed_even_if_unchanged(self):
        episode = replace(TITLE, kind='episode', plays=(EARLY,))
        flow = self.build(episode)
        self.read.return_value = episode
        self.record.return_value = LOST
        self.assertEqual(flow.choose('mark_watched', self.confirm, watched_at=NOW), 'pending')
        self.read.assert_called_with(1, 'episode', 42)
        self.assertEqual(flow.check(retry_removal=self.confirm), 'unchanged')
        for plays in ((EARLY, (14, NOW - timedelta(seconds=1))), (EARLY, LATE, (13, NOW)), (LATE,)):
            self.read.return_value = replace(episode, plays=plays)
            self.assertEqual(flow.check(), 'pending')
        self.read.return_value = replace(episode, plays=(EARLY, LATE))
        self.assertEqual(flow.check(), 'observed')
        self.confirm.assert_called_once()
        self.record.assert_called_once()

    def test_decline_or_changed_history_and_competing_reporter_block_dispatch(self):
        self.assertEqual(self.flow.choose('undo_latest', lambda _: 1), 'cancelled')
        self.read.return_value = replace(TITLE, plays=(EARLY,))
        self.assertEqual(self.flow.choose('undo_latest', self.confirm), 'blocked')
        self.read.return_value = TITLE
        def collision(_):
            self.reporter = False
            return True
        self.assertEqual(self.flow.choose('undo_latest', collision), 'blocked')
        self.record.assert_not_called()

    def test_account_change_during_confirmation_or_dispatch(self):
        def switch(_):
            self.account += 1
            return True
        self.assertEqual(self.flow.choose('undo_latest', switch), 'blocked')
        self.read.assert_not_called()
        self.record.assert_not_called()
        view = replace(TITLE, generation=2)
        self.read.return_value = view
        flow = self.build(view)
        def record(intent):
            switch(intent)
            return REMOVED
        self.record.side_effect = record
        self.assertEqual(flow.choose('undo_latest', self.confirm), 'pending')
        self.assertEqual(flow.check(retry_removal=self.confirm), 'pending')
        self.read.assert_called_once_with(2, 'movie', 42)

    def test_competing_reporter_during_readback_cannot_close_lost_undo(self):
        self.record.return_value = LOST
        self.assertEqual(self.flow.choose('undo_latest', self.confirm), 'pending')
        remaining = replace(TITLE, plays=(EARLY,))

        def collision(*_):
            self.reporter = False
            return remaining

        self.read.side_effect = collision
        self.assertEqual(self.flow.check(retry_removal=self.confirm), 'blocked')
        self.reporter = True
        self.read.side_effect = None
        self.read.return_value = remaining
        self.assertEqual(self.flow.check(), 'still_watched')
        self.record.assert_called_once()
        self.confirm.assert_called_once()

    def test_reentry_cannot_dispatch_twice_and_successful_mark_closes_session(self):
        nested = []
        def confirm(_):
            nested.append(self.flow.choose('undo_latest', self.confirm))
            nested.append(self.flow.check())
            return True
        self.record.return_value = ActionResult('confirmed', 'added')
        self.assertEqual(self.flow.choose('mark_watched', confirm,
                                          watched_at=NOW + timedelta(days=1)), 'confirmed')
        self.assertEqual(nested, ['busy', 'busy'])
        self.record.assert_called_once()

    def test_confirmation_loss_cannot_be_hidden_by_a_read_restoring_the_reporter(self):
        def lose(_):
            self.reporter = False
            return True

        def restore(*_):
            self.reporter = True
            return TITLE

        self.read.side_effect = restore
        self.assertEqual(self.flow.choose('undo_latest', lose), 'blocked')
        self.read.assert_not_called()
        self.record.assert_not_called()
