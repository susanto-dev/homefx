"""Private R3 dialog, recording and restarted recovery with fabricated viewing IDs."""
from dataclasses import replace
from datetime import timedelta
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from test_history_restart import TITLE, BEFORE, NOW, LATEST, PREVIOUS
from tools.history_restart import HistoryRestart
from resources.lib.trakt_actions import ActionResult


class CorrectionPromptTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.account = ('synthetic', TITLE.generation)
        self.read = Mock(return_value=TITLE)
        self.confirm = Mock(return_value=True)
        self.record = Mock(return_value=ActionResult('confirmed', 'removed'))

    def open(self):
        return HistoryRestart(self.folder.name, lambda: self.account, lambda: True, self.read, self.record)

    def prompt(self, *answers, view=TITLE):
        self.pick = Mock(side_effect=answers)
        return self.open().prompt(view, self.pick, self.confirm, watched_at=NOW + timedelta(hours=1))

    def test_undo_latest_uses_timestamp_while_removing_older_viewing_preserves_latest(self):
        self.assertEqual(self.prompt(1), 'still_watched')
        self.assertEqual(self.pick.call_args.args[1], ('Mark watched', 'Undo latest viewing', 'Remove selected viewing'))
        self.assertEqual(self.record.call_args.args[0].viewing_id, LATEST[0])
        self.assertIn('Undo latest viewing #17 for Episode #52', self.confirm.call_args.args[0])
        self.assertIn('stay watched', self.confirm.call_args.args[0])
        self.assertEqual(self.prompt(2, 1), 'still_watched')
        self.assertEqual(self.record.call_args.args[0].viewing_id, PREVIOUS[0])
        self.assertIn('Remove selected viewing #41', self.confirm.call_args.args[0])

    def test_latest_tie_requires_a_distinct_id_even_after_restart(self):
        tied = replace(TITLE, plays=(LATEST, (31, NOW), PREVIOUS))
        self.read.return_value = tied
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(1, 1, view=tied), 'pending')
        menu, rows = self.pick.call_args_list
        self.assertIn('share a timestamp', menu.args[0])
        self.assertNotIn('Undo latest viewing', menu.args[1])
        self.assertEqual(rows.args[1][:2], ('2026-12-29 00:00:00 UTC — #31', '2026-12-29 00:00:00 UTC — #17'))
        self.assertEqual(self.record.call_args.args[0].viewing_id, 17)
        # Another viewer removed the other tied play. That proves nothing about #17.
        self.read.return_value = TITLE
        retry = Mock(return_value=True)
        self.assertEqual(self.open().prompt_retry(retry), 'pending')
        retry.assert_not_called()
        self.read.return_value = replace(tied, plays=(PREVIOUS, (31, NOW)))
        self.assertEqual(self.open().prompt_retry(retry), 'still_watched')
        retry.assert_not_called()
        self.record.assert_called_once()

    def test_retry_explains_only_viewing_and_blocks_if_it_disappears_during_confirmation(self):
        self.read.return_value = BEFORE
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(1, view=BEFORE), 'pending')
        self.read.side_effect = [BEFORE, replace(BEFORE, plays=())]
        retry = Mock(return_value=True)
        self.assertEqual(self.open().prompt_retry(retry), 'blocked')
        message = retry.call_args.args[0]
        self.assertIn('still unconfirmed', message)
        self.assertIn('only viewing', message)
        self.assertIn('#41', message)
        self.record.assert_called_once()

    def test_no_previous_play_allows_only_mark_and_never_retries_a_lost_reply(self):
        empty = replace(TITLE, plays=())
        self.read.return_value = empty
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(0, view=empty), 'pending')
        self.assertEqual(self.pick.call_args.args[1], ('Mark watched',))
        self.assertIn('Mark Episode #52 watched', self.confirm.call_args.args[0])
        self.assertEqual(self.open().prompt_retry(self.fail), 'unchanged')
        self.assertEqual(self.prompt(0, view=empty), 'pending')
        self.pick.assert_not_called()
        self.record.assert_called_once()

    def test_invalid_or_cancelled_choices_and_changed_snapshot_never_reach_confirmation(self):
        for answer in (True, -2, 3, TimeoutError()):
            self.assertEqual(self.prompt(2, answer), 'blocked')
        self.assertEqual(self.prompt(-1), 'cancelled')
        self.assertEqual(self.prompt(2, -1), 'cancelled')
        self.read.side_effect = [TITLE, BEFORE]
        self.assertEqual(self.prompt(2, 0), 'blocked')
        self.pick.assert_called_once()
        self.confirm.assert_not_called()
        self.record.assert_not_called()
