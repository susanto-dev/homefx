"""Home card → explicit, synthetic Watchlist and owned list changes."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from tools.list_recovery import ListChange, ListRef, Membership, WATCHLIST
from tools.skin_actions import CardTarget
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_lists import CardLists
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import home_window
from resources.lib.trakt_actions import ActionResult


OWN = ListRef(9, 'me', 'Private $INFO[fixture]', True)
FOLLOWED = ListRef(5, 'creator', 'Public pin', False)
ABSENT = Membership(4, OWN, 7, False, True, 'show')


class SkinListTests(TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.scope = ('viewer', 4)
        self.lists = Mock(return_value=[FOLLOWED, OWN])
        self.read = Mock(return_value=ABSENT)
        self.record = Mock(return_value=ActionResult('confirmed', 'added'))
        self.pick = Mock(return_value=1)
        self.confirm = Mock(return_value=True)
        self.reopen()

    def reopen(self, kind='show', key=7):
        titles = Title('movie', 7, 'Film'), Title('show', 7, 'Series'), Title('show', 8, 'Other')
        self.catalogue = PlaylistCatalogue('viewer', 4, [Playlist(5, 'Public pin', 'creator', False, titles)],
                                           lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        details = open_details(self.rows, home_window(self.rows, 201), 5, kind, key)
        self.actions = CardLists(self.folder.name, CardTarget(self.rows, details), read_lists=self.lists,
                                 read_membership=self.read, record=self.record)

    def prompt(self, operation='add'):
        return self.actions.prompt(operation, pick=self.pick, confirm=self.confirm)

    def test_pin_never_authorizes_edit_and_followed_destination_is_excluded(self):
        self.record.assert_not_called()
        self.assertEqual(self.prompt(), 'confirmed')
        self.pick.assert_called_once_with('Add show #7 to', ('Watchlist', 'Owned list #9 — Private ＄INFO(fixture)'))
        self.confirm.assert_called_once_with('Add show #7 to Owned list #9 — Private ＄INFO(fixture)?')
        self.lists.assert_called_once_with('viewer', 4)
        self.assertEqual([call.args for call in self.read.call_args_list],
                         [('viewer', ListChange(4, ListRef(9, 'me', '', False), 7, 'add', 'show'))] * 2)
        self.record.assert_called_once_with('viewer', ListChange(4, OWN, 7, 'add', 'show'))
        self.assertEqual([row.id for row in self.rows.home()], [5])
        self.lists.return_value = [FOLLOWED]
        self.assertEqual(self.prompt(), 'invalid')
        self.record.assert_called_once()

    def test_movie_watchlist_removal_requires_explicit_confirmation(self):
        self.reopen('movie')
        self.pick.return_value = 0
        self.read.return_value = Membership(4, WATCHLIST, 7, True, True, 'movie')
        self.confirm.return_value = False
        self.assertEqual(self.prompt('remove'), 'cancelled')
        self.confirm.assert_called_once_with('Remove movie #7 from Watchlist?')
        self.record.assert_not_called()
        self.confirm.return_value = True
        self.record.return_value = ActionResult('confirmed', 'removed')
        self.assertEqual(self.prompt('remove'), 'confirmed')
        self.record.assert_called_once_with('viewer', ListChange(4, WATCHLIST, 7, 'remove', 'movie'))

    def test_lost_acknowledgement_survives_restart_and_only_matching_card_can_reconcile(self):
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(), 'pending')
        journal = Path(self.folder.name, 'simulated-list-change.json').read_text()
        self.assertNotRegex(journal, 'Public pin|Series|Private|viewer')
        self.read.reset_mock()
        self.confirm.reset_mock()
        for kind, key in (('movie', 7), ('show', 8)):
            self.reopen(kind, key)
            self.assertEqual(self.actions.check(), 'pending')
            self.assertEqual(self.actions.retry(self.confirm), 'pending')
            self.assertEqual(self.prompt(), 'pending')
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.reopen()
        self.assertEqual(self.actions.check(), 'unchanged')
        self.read.return_value = replace(ABSENT, present=True)
        self.assertEqual(self.actions.check(), 'observed')
        self.assertEqual(self.actions.check(), 'idle')
        self.record.assert_called_once()

    def test_retry_dialog_error_cannot_hide_an_account_switch(self):
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(), 'pending')
        self.reopen()

        def switch_and_fail(_):
            self.scope = ('replacement', 4)
            raise RuntimeError()

        self.assertEqual(self.actions.retry(switch_and_fail), 'cancelled')
        self.scope = ('viewer', 4)
        self.read.reset_mock()
        self.assertEqual(self.actions.check(), 'stale')
        self.read.assert_not_called()
        self.record.assert_called_once()
        self.reopen()
        self.assertEqual(self.actions.check(), 'unchanged')
        self.record.assert_called_once()

    def test_explicit_retry_requires_fresh_owned_destination_and_new_consent(self):
        self.record.side_effect = [TimeoutError(), ActionResult('confirmed', 'added')]
        self.assertEqual(self.prompt(), 'pending')
        self.reopen()
        self.read.return_value = replace(ABSENT, destination=FOLLOWED)
        self.assertEqual(self.actions.retry(self.confirm), 'pending')
        self.read.return_value = replace(ABSENT, destination=replace(OWN, name='Renamed'))
        self.confirm.return_value = False
        self.assertEqual(self.actions.retry(self.confirm), 'cancelled')
        self.assertIn('Renamed', self.confirm.call_args.args[0])
        self.record.assert_called_once()
        self.confirm.return_value = True
        self.assertEqual(self.actions.retry(self.confirm), 'confirmed')
        self.assertEqual(self.record.call_count, 2)

    def test_withdrawal_during_consent_and_membership_drift_prevent_dispatch(self):
        def revoke(_):
            self.catalogue.revoke(5)
            return True

        self.confirm.side_effect = revoke
        self.assertNotEqual(self.prompt(), 'confirmed')
        self.reopen()
        self.confirm.side_effect = None
        self.read.side_effect = [ABSENT, replace(ABSENT, kind='movie')]
        self.assertEqual(self.prompt(), 'blocked')
        self.record.assert_not_called()

    def test_same_generation_account_replacement_in_picker_stops_before_membership(self):
        def switch(*_):
            self.scope = ('replacement', 4)
            return 1

        self.pick.side_effect = switch
        self.assertNotEqual(self.prompt(), 'confirmed')
        self.read.assert_not_called()
        self.record.assert_not_called()

    def test_reentrant_check_and_card_loss_during_recorder_leave_pending_checkpoint(self):
        nested = []
        movie = open_details(self.rows, home_window(self.rows, 201), 5, 'movie', 7)
        other = CardLists(self.folder.name, CardTarget(self.rows, movie), read_lists=self.lists,
                          read_membership=self.read, record=self.record)

        def hide(account, change):
            nested.append(other.check())
            self.rows.hide(5)
            return ActionResult('confirmed', 'added')

        self.record.side_effect = hide
        self.assertEqual(self.prompt(), 'pending')
        self.assertEqual(nested, ['busy'])
        self.reopen()
        self.assertEqual(self.actions.check(), 'unchanged')
        self.record.assert_called_once()

    def test_stale_card_does_not_open_journal_or_offer_destinations(self):
        self.rows.hide(5)
        self.assertEqual(self.prompt(), 'stale')
        self.assertEqual(self.actions.check(), 'stale')
        self.assertEqual(self.actions.retry(self.confirm), 'stale')
        self.lists.assert_not_called()
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.assertEqual(list(Path(self.folder.name).iterdir()), [])
