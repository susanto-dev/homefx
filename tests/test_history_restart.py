"""Fabricated viewing history across process loss and explicit readback."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tools import private_checkpoint
from tools.history_restart import HistoryRestart, HistoryView
from tools.reporting_restart import ReportingRestart
from resources.lib.trakt_actions import ActionResult


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
PREVIOUS = (41, NOW - timedelta(days=5))
LATEST = (17, NOW)
TITLE = HistoryView(3, 'episode', 52, (PREVIOUS, LATEST), True)
BEFORE = replace(TITLE, plays=(PREVIOUS,))


class HistoryRestartTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.profile = Path(folder.name)
        self.account = ('example_account', 3)
        self.exclusive = True
        self.read = Mock(return_value=TITLE)
        self.record = Mock(side_effect=TimeoutError())
        self.confirm = Mock(return_value=True)

    def open(self):
        return HistoryRestart(self.profile, lambda: self.account, lambda: self.exclusive,
                              self.read, self.record)

    def test_reporting_recovery_in_confirmation_skips_nested_history_lock(self):
        nested = []
        reporter = ReportingRestart(self.profile, lambda: self.account)

        def confirm(_):
            # The outer history mutation already holds its private reservation.
            # Observe only the reporter's attempt, without relying on a timeout.
            with patch.object(private_checkpoint, '_locked', wraps=private_checkpoint._locked) as lock:
                nested.append((reporter.recovery(), lock.call_count))
            return True

        self.confirm.side_effect = confirm
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        self.assertEqual(nested, [('unavailable', 0)])
        # Once the outer reservation is released the durable journal is visible.
        self.assertEqual(reporter.recovery(), 'pending')
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        self.read.return_value = BEFORE
        self.assertEqual(self.open().check(), 'still_watched')
        self.assertEqual(ReportingRestart(self.profile, lambda: self.account).recovery(), 'idle')
        self.confirm.assert_called_once()
        self.record.assert_called_once()
        self.assertEqual(self.record.call_args.args[0].viewing_id, LATEST[0])

    def test_damaged_pending_correction_cannot_redirect_readback_or_enable_reporting(self):
        flow = self.open()
        self.assertEqual(flow.choose(TITLE, 'undo_latest', self.confirm), 'pending')
        saved = json.loads(flow._path.read_text())
        self.read.reset_mock()
        for field, value in ((4, 53), (3, 'movie'), (6, 41), (7, PREVIOUS[1].isoformat()),
                             (8, '0' * 64), (-1, None)):
            with self.subTest(field=field):
                damaged = saved.copy()
                damaged[field] = value
                data = json.dumps(damaged)
                flow._path.write_text(data)
                self.assertEqual(self.open().prompt_retry(self.confirm), 'unavailable')
                self.assertEqual(ReportingRestart(self.profile, lambda: self.account).recovery(), 'pending')
                self.assertEqual(flow._path.read_text(), data)
                self.read.assert_not_called()
                self.confirm.assert_called_once()
                self.record.assert_called_once()

    def test_legacy_removal_still_requires_exact_readback_without_replay(self):
        flow = self.open()
        self.assertEqual(flow.check(), 'idle')
        fields = ['v1', *flow._identity(), 'episode', 52, 'undo_latest', 17, NOW.isoformat()]
        rows = [[17, NOW.isoformat()], [41, PREVIOUS[1].isoformat()]]
        digest = hashlib.sha256(json.dumps([fields, rows]).encode('ascii')).hexdigest()
        flow._path.write_text(json.dumps([*fields, digest]))
        self.assertEqual(self.open().check(), 'unchanged')
        self.read.return_value = BEFORE
        self.assertEqual(self.open().prompt_retry(self.confirm), 'still_watched')
        self.assertEqual(self.open().check(), 'idle')
        self.record.assert_not_called()
        self.confirm.assert_not_called()

    def test_interrupted_mark_never_replays_even_with_retry_consent(self):
        self.read.return_value = BEFORE
        self.record.side_effect = SystemExit()
        with self.assertRaises(SystemExit):
            self.open().choose(BEFORE, 'mark_watched', self.confirm, watched_at=NOW)
        self.assertEqual(self.open().choose(BEFORE, 'mark_watched', self.confirm, watched_at=NOW), 'pending')
        self.assertEqual(self.open().check(retry_removal=self.confirm), 'unchanged')
        self.read.return_value = replace(TITLE, plays=(PREVIOUS, LATEST, (2, NOW)))
        self.assertEqual(self.open().check(), 'pending')
        self.read.return_value = TITLE
        self.assertEqual(self.open().check(), 'observed')
        self.assertEqual(self.open().check(), 'idle')
        self.assertEqual(self.confirm.call_count, 1)
        self.assertEqual(self.record.call_count, 1)

    def test_malformed_reply_keeps_exact_correction_pending_until_readback(self):
        for operation, before, after, options, reason, observed in (
                ('mark_watched', BEFORE, TITLE, dict(watched_at=NOW), 'added', 'observed'),
                ('undo_latest', TITLE, BEFORE, {}, 'removed', 'still_watched')):
            for reply in (ActionResult('failed', 'invalid_response'),
                          ActionResult('not_found', 'forbidden'),
                          ActionResult('confirmed', reason, retry_after=60)):
                with self.subTest(operation=operation, reply=reply):
                    self.read.return_value = before
                    self.record.reset_mock()
                    self.confirm.reset_mock()
                    self.record.side_effect = [reply]
                    self.assertEqual(self.open().choose(before, operation, self.confirm, **options), 'pending')
                    self.assertEqual(self.open().choose(before, operation, self.confirm, **options), 'pending')
                    self.assertEqual(self.open().check(), 'unchanged')
                    self.read.return_value = after
                    self.assertEqual(self.open().check(), observed)
                    self.assertEqual(self.open().check(), 'idle')
                    self.record.assert_called_once()
                    self.confirm.assert_called_once()

    def test_definitive_history_replies_release_checkpoint_without_readback(self):
        for operation, view, options, reply, outcome in (
                ('mark_watched', BEFORE, dict(watched_at=NOW), ActionResult('confirmed', 'added'), 'confirmed'),
                ('mark_watched', BEFORE, dict(watched_at=NOW), ActionResult('not_found', 'item_not_found'), 'not_found'),
                ('undo_latest', TITLE, {}, ActionResult('failed', 'forbidden'), 'failed'),
                ('undo_latest', TITLE, {}, ActionResult('confirmed', 'removed'), 'still_watched')):
            with self.subTest(operation=operation, reply=reply):
                self.read.return_value = view
                self.record.side_effect = [reply]
                self.assertEqual(self.open().choose(view, operation, self.confirm, **options), outcome)
                self.read.reset_mock()
                self.assertEqual(self.open().check(), 'idle')
                self.read.assert_not_called()

    def test_verified_removal_cannot_be_retried_after_a_stale_second_read(self):
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        self.read.reset_mock()
        self.read.side_effect = [BEFORE, TITLE, TITLE]
        self.assertEqual(self.open().check(retry_removal=self.confirm), 'still_watched')
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual(self.record.call_count, 1)
        self.assertEqual(self.confirm.call_count, 1)
        self.assertEqual(self.open().check(), 'idle')

    def test_retry_rechecks_history_after_confirmation(self):
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        self.read.side_effect = [TITLE, BEFORE]
        self.assertEqual(self.open().check(retry_removal=self.confirm), 'blocked')
        self.assertEqual(self.record.call_count, 1)
        self.assertEqual(self.confirm.call_count, 2)

    def test_uncertain_undo_requires_exact_remaining_history(self):
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        for unknown in (replace(BEFORE, complete=False), replace(BEFORE, kind='movie'),
                        replace(BEFORE, trakt_id=53), replace(BEFORE, generation=4),
                        replace(BEFORE, plays=()), replace(BEFORE, plays=((42, PREVIOUS[1]),))):
            self.read.return_value = unknown
            self.assertEqual(self.open().check(retry_removal=self.confirm), 'pending')
        self.read.return_value = BEFORE
        self.assertEqual(self.open().check(), 'still_watched')
        self.assertEqual(self.open().check(), 'idle')
        self.assertEqual(self.record.call_count, 1)

    def test_selected_removal_retry_rechecks_choice_and_reporter(self):
        self.assertEqual(self.open().choose(TITLE, 'remove_selected', self.confirm, viewing_id=41), 'pending')
        self.assertEqual(self.open().check(), 'unchanged')
        self.assertEqual(self.open().check(retry_removal=lambda _: False), 'cancelled')
        self.exclusive = False
        self.assertEqual(self.open().check(retry_removal=self.confirm), 'blocked')
        self.exclusive = True
        self.record.side_effect = [ActionResult('confirmed', 'removed')]
        self.assertEqual(self.open().check(retry_removal=self.confirm), 'still_watched')
        self.assertEqual([call.args[0].viewing_id for call in self.record.call_args_list], [41, 41])
        self.assertEqual(self.open().check(), 'idle')

    def test_lost_reporting_ownership_during_undo_keeps_checkpoint_until_earlier_play_verified(self):
        def collision(_):
            self.exclusive = False
            return ActionResult('confirmed', 'removed')

        self.record.side_effect = collision
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        self.read.reset_mock()
        self.read.return_value = BEFORE
        self.assertEqual(self.open().check(), 'blocked')
        self.read.assert_not_called()
        self.exclusive = True
        self.read.return_value = replace(BEFORE, plays=())
        self.assertEqual(self.open().check(), 'pending')
        self.read.return_value = BEFORE
        self.assertEqual(self.open().check(), 'still_watched')
        self.assertEqual(self.open().check(), 'idle')
        self.record.assert_called_once()

    def test_selected_removal_cannot_be_attributed_during_competing_reporter_readback(self):
        self.assertEqual(self.open().choose(TITLE, 'remove_selected', self.confirm, viewing_id=41), 'pending')
        remaining = replace(TITLE, plays=(LATEST,))

        def collision(*_):
            self.exclusive = False
            return remaining

        self.read.side_effect = collision
        self.assertEqual(self.open().prompt_retry(self.confirm), 'blocked')
        self.exclusive = True
        self.read.side_effect = None
        self.read.return_value = remaining
        self.assertEqual(self.open().prompt_retry(self.confirm), 'still_watched')
        self.confirm.assert_called_once()
        self.record.assert_called_once()

    def test_private_profile_and_account_binding(self):
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        path = self.open()._path
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        for text in (self.account[0], PREVIOUS[1].isoformat()):
            self.assertNotIn(text, path.read_text())
        for account in (('another', 3), ('example_account', 4)):
            self.account = account
            self.assertEqual(self.open().check(), 'stale')
        self.account = ('example_account', 3)
        with TemporaryDirectory() as other:
            self.profile = Path(other)
            self.open()._path.touch(mode=0o600)
            self.open()._path.write_bytes(path.read_bytes())
            self.assertEqual(self.open().check(), 'stale')
        self.assertEqual(self.read.call_count, 1)

    def test_checkpoint_failure_and_missing_or_corrupt_state_block_dispatch(self):
        self.assertEqual(self.open().check(), 'idle')
        flow = self.open()
        with patch.object(flow, '_save', side_effect=OSError()):
            self.assertEqual(flow.choose(TITLE, 'undo_latest', self.confirm), 'unavailable')
        for raw in ('null', '[1]', 'x' * 513):
            flow._path.write_text(raw)
            self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'unavailable')
        flow._path.unlink()
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'unavailable')
        self.record.assert_not_called()

    def test_identity_changes_after_loading_journal_blocks_readback(self):
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        self.read.reset_mock()
        flow = self.open()
        flow._current = Mock(side_effect=[self.account, ('another', 3)])
        self.assertEqual(flow.check(), 'stale')
        self.read.assert_not_called()

    def test_account_switch_during_checkpoint_cannot_record(self):
        self.assertEqual(self.open().check(), 'idle')
        flow = self.open()
        def switch(row):
            self.open()._save(row)
            self.account = ('another', 3)
        with patch.object(flow, '_save', side_effect=switch):
            self.assertEqual(flow.choose(TITLE, 'undo_latest', self.confirm), 'pending')
        self.assertEqual(self.open().check(), 'stale')
        self.record.assert_not_called()

    def test_unsent_mark_does_not_block_reporting_after_ownership_loss(self):
        self.read.return_value = BEFORE
        reporter = ReportingRestart(self.profile, lambda: self.account)
        for veto in (False, TimeoutError()):
            with self.subTest(veto=type(veto).__name__):
                flow = self.open()
                saved = flow._save

                def save(row):
                    saved(row)
                    if row != ['v1']:
                        flow._sole = Mock(side_effect=[veto, False])

                with patch.object(flow, '_save', side_effect=save):
                    outcome = flow.choose(BEFORE, 'mark_watched', self.confirm, watched_at=NOW)
                self.record.assert_not_called()
                self.assertEqual(outcome, 'blocked')
                self.assertEqual(self.open().check(), 'idle')
                self.assertEqual(reporter.recovery(), 'idle')

    def test_vetoed_removal_retry_preserves_original_lost_reply(self):
        self.assertEqual(self.open().choose(TITLE, 'undo_latest', self.confirm), 'pending')
        flow = self.open()
        original = flow._path.read_bytes()
        flow._sole = Mock(return_value=True)

        def retry(_):
            # Veto the durable recorder after the correction session checks.
            flow._sole = Mock(return_value=False)
            return True

        self.assertEqual(flow.check(retry_removal=retry), 'pending')
        self.assertEqual(flow._path.read_bytes(), original)
        self.record.assert_called_once()
        self.read.return_value = BEFORE
        self.assertEqual(self.open().check(), 'still_watched')

    def test_unsent_cleanup_failure_keeps_durable_block_without_replay(self):
        self.assertEqual(self.open().check(), 'idle')
        flow = self.open()
        saved = flow._save
        self.read.return_value = BEFORE

        def save(row):
            if row == ['v1']:
                raise OSError()
            saved(row)
            self.exclusive = False

        with patch.object(flow, '_save', side_effect=save):
            result = flow.choose(BEFORE, 'mark_watched', self.confirm, watched_at=NOW)
        self.assertEqual(result, 'unavailable')
        self.exclusive = True
        self.assertEqual(self.open().choose(BEFORE, 'mark_watched', self.confirm, watched_at=NOW), 'pending')
        self.record.assert_not_called()
        self.confirm.assert_called_once()

    def test_identity_probe_after_reservation_cannot_transfer_reporting(self):
        flow = self.open()
        saved = flow._save

        def lose():
            self.exclusive = False
            return self.account

        def reserve(row):
            saved(row)
            if row != ['v1']:
                flow._current = lose

        with patch.object(flow, '_save', side_effect=reserve):
            self.assertEqual(flow.choose(TITLE, 'undo_latest', self.confirm), 'blocked')
        self.record.assert_not_called()
        self.exclusive = True
        self.assertEqual(self.open().check(), 'idle')
