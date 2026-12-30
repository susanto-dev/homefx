"""Synthetic R2 destination choices, confirmation and restart."""
from dataclasses import replace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from tools.list_recovery import ListChange, ListRef, Membership, WATCHLIST
from tools.list_restart import RestartRecovery
from resources.lib.trakt_actions import ActionResult


OWN = ListRef(7, 'me', '[B]Private', True)
OTHER = replace(OWN, trakt_id=9)
FOLLOWED = ListRef(8, 'other', 'Followed', False)
SAVED = Membership(3, WATCHLIST, 12, True, True, 'show')
ABSENT = Membership(3, OTHER, 12, False, True, 'movie')


class ListPromptTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.account = ('synthetic', 3)
        self.lists = Mock(return_value=[OWN, FOLLOWED, OTHER])
        self.pick = Mock(return_value=2)
        self.confirm = Mock(return_value=True)
        self.read = Mock(return_value=ABSENT)
        self.record = Mock(return_value=ActionResult('confirmed', 'added'))

    def open(self):
        return RestartRecovery(self.folder.name, lambda: self.account, self.record, self.read)

    def prompt(self, operation='add', kind='movie'):
        return self.open().prompt(3, kind, 12, operation, read_lists=self.lists,
                                  pick=self.pick, confirm=self.confirm)

    def test_duplicate_names_keep_distinct_ids_and_followed_list_never_appears(self):
        self.assertEqual(self.prompt(), 'confirmed')
        self.pick.assert_called_once_with('Add movie #12 to', (
            'Watchlist', 'Owned list #7 — (B)Private', 'Owned list #9 — (B)Private'))
        self.confirm.assert_called_once_with('Add movie #12 to Owned list #9 — (B)Private?')
        choice = ListChange(3, OTHER, 12, 'add', 'movie')
        self.record.assert_called_once_with(choice)
        key = replace(choice, destination=ListRef(9, 'me', '', False))
        self.assertEqual([call.args for call in self.read.call_args_list], [(key,), (key,)])

    def test_echoed_destination_cannot_authorize_an_owned_list_prompt(self):
        self.read.side_effect = lambda key: replace(ABSENT, destination=key.destination)
        self.assertEqual(self.prompt(), 'blocked')
        self.confirm.assert_not_called()
        self.record.assert_not_called()
        self.assertEqual(self.open().check(), 'idle')

    def test_echo_after_remove_confirmation_cannot_prove_continued_ownership(self):
        present = replace(ABSENT, present=True)

        def read(key):
            return present if self.read.call_count == 1 else replace(present, destination=key.destination)

        self.read.side_effect = read
        self.assertEqual(self.prompt('remove'), 'blocked')
        self.confirm.assert_called_once()
        self.record.assert_not_called()
        self.assertEqual(self.open().check(), 'idle')

    def test_watchlist_removal_requires_fresh_consent_even_after_restart(self):
        self.lists.return_value = [FOLLOWED]
        self.pick.return_value = 0
        self.read.return_value = SAVED
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt('remove', 'show'), 'pending')
        self.pick.assert_called_once_with('Remove show #12 from', ('Watchlist',))
        self.confirm.assert_called_once_with('Remove show #12 from Watchlist?')
        self.assertEqual(self.prompt(), 'pending')
        self.lists.assert_called_once()
        decline = Mock(return_value=False)
        self.assertEqual(self.open().prompt_retry(decline), 'cancelled')
        self.assertIn('unconfirmed', decline.call_args.args[0])
        self.read.side_effect = [SAVED, replace(SAVED, present=False)]
        self.assertEqual(self.open().prompt_retry(self.confirm), 'blocked')
        self.read.side_effect = None
        self.read.return_value = replace(SAVED, present=False)
        self.assertEqual(self.open().check(), 'observed')
        self.record.assert_called_once_with(ListChange(3, WATCHLIST, 12, 'remove', 'show'))

    def test_retry_identifies_renamed_list_and_checks_membership_after_approval(self):
        self.record.side_effect = [TimeoutError(), ActionResult('confirmed', 'added')]
        self.assertEqual(self.prompt(), 'pending')
        self.assertNotIn('Private', self.open()._path.read_text())
        renamed = replace(OTHER, name='Fresh name')
        self.read.return_value = replace(ABSENT, destination=renamed)
        self.assertEqual(self.open().prompt_retry(self.confirm), 'confirmed')
        self.assertIn('Owned list #9 — Fresh name', self.confirm.call_args.args[0])
        self.record.assert_called_with(ListChange(3, renamed, 12, 'add', 'movie'))
        self.assertEqual(self.open().check(), 'idle')

    def test_incomplete_foreign_or_changed_observations_block_a_change(self):
        for view in (replace(ABSENT, complete=False), replace(ABSENT, kind='show'),
                     replace(ABSENT, destination=FOLLOWED), replace(ABSENT, destination=OWN)):
            self.read.return_value = view
            self.assertEqual(self.prompt(), 'blocked')
        self.read.return_value = replace(ABSENT, present=True)
        self.assertEqual(self.prompt(), 'already_present')
        self.read.return_value = ABSENT
        self.assertEqual(self.prompt('remove'), 'already_absent')
        self.confirm.assert_not_called()
        for destination in (replace(OTHER, name='Renamed'), replace(OTHER, writable=False)):
            self.read.side_effect = [ABSENT, replace(ABSENT, destination=destination)]
            self.assertEqual(self.prompt(), 'blocked')
        self.assertEqual(self.open().check(), 'idle')
        self.record.assert_not_called()

    def test_account_switch_at_each_boundary_stops_before_any_record(self):
        for boundary in (self.lists, self.pick, self.read, self.confirm):
            def switch(*_):
                self.account = ('replacement', 3)
                return boundary.return_value

            boundary.side_effect = switch
            self.assertEqual(self.prompt(), 'stale')
            self.account = ('synthetic', 3)
            boundary.side_effect = None
        self.record.assert_not_called()
        self.assertEqual(self.open().check(), 'idle')

    def test_reject_invalid_choices_before_membership_reads(self):
        for answer, expected in ((True, 'invalid'), (3, 'invalid'), (-1, 'cancelled')):
            self.pick.return_value = answer
            self.assertEqual(self.prompt(), expected)
        self.pick.reset_mock()
        for refs in ([OWN, OWN], [replace(FOLLOWED, writable=True)], None):
            self.lists.return_value = refs
            self.assertEqual(self.prompt(), 'unavailable')
        self.pick.assert_not_called()
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.record.assert_not_called()
