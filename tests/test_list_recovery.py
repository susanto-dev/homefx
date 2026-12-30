"""Consent and readback for fabricated Watchlist and owned-list movies and shows."""
from dataclasses import replace
from itertools import product
import unittest
from unittest.mock import Mock

from tools.list_recovery import ListChange, ListRecovery, Membership, WATCHLIST
from resources.lib.trakt_actions import ActionResult, MutationClient, prepare
from resources.lib.trakt_client import ListRef


OWN = ListRef(7, 'me', 'Synthetic private list', True)
ADD = ListChange(1, OWN, 11, 'add', 'movie')
SAVED = Membership(1, OWN, 11, True, True, 'movie')
OK = ActionResult('confirmed', 'added')
REMOVED = ActionResult('confirmed', 'removed')
LOST = ActionResult('uncertain', 'request_outcome_unknown')


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.account = 1
        self.confirm = Mock(return_value=True)
        self.record = Mock(return_value=OK)
        self.read = Mock(return_value=SAVED)
        self.session = ListRecovery(lambda: self.account, self.record, self.read)

    def test_only_exact_confirmed_title_and_destination_are_recorded(self):
        for destination, operation, kind in product((OWN, WATCHLIST), ('add', 'remove'), ('movie', 'show')):
            self.record.return_value = OK if operation == 'add' else REMOVED
            change = ListChange(1, destination, 11, operation, kind)
            self.assertEqual(self.session.choose(change, self.confirm), 'confirmed')
            self.confirm.assert_called_with(change)
            self.record.assert_called_with(change)
        self.assertEqual(self.record.call_count, 8)
        self.read.assert_not_called()

    def test_followed_lists_and_ambiguous_ids_never_reach_confirmation(self):
        for change in (replace(ADD, destination=replace(OWN, owner='other')),
                       replace(ADD, destination=replace(OWN, writable=False), operation='remove'),
                       replace(ADD, destination='unknown'), replace(ADD, trakt_id=True),
                       replace(ADD, destination=WATCHLIST, trakt_id=-1),
                       replace(ADD, kind='episode'), replace(ADD, kind=None),
                       replace(ADD, kind='show', destination=replace(OWN, writable=1)),
                       replace(ADD, kind='show', destination=replace(OWN, owner='other')),
                       replace(ADD, kind='show', destination=replace(OWN, trakt_id=True)),
                       replace(ADD, kind='show', trakt_id=10 ** 20),
                       replace(ADD, operation='clear'), replace(ADD, generation=True)):
            self.assertEqual(self.session.choose(change, self.confirm), 'invalid')
        self.confirm.assert_not_called()
        self.record.assert_not_called()

    def test_cancelled_removal_and_account_replacement_during_prompt(self):
        remove = replace(ADD, operation='remove')
        for answer in (False, None, 1):
            self.assertEqual(self.session.choose(remove, lambda _: answer), 'cancelled')

        def switch(_):
            self.account = 2
            return True

        self.assertEqual(self.session.choose(remove, switch), 'stale')
        self.record.assert_not_called()

    def test_lost_owned_reply_reconciles_once_without_replaying_the_request(self):
        client = MutationClient(Mock(side_effect=TimeoutError()), 'fixture', 'synthetic')
        self.record.side_effect = lambda c: client.execute(
            prepare('add_movie_to_list', c.destination, c.trakt_id))
        self.assertEqual(self.session.choose(ADD, self.confirm), 'pending')
        self.assertEqual(self.session.choose(ADD, self.confirm), 'pending')
        self.read.side_effect = [TimeoutError(), SAVED]
        self.assertEqual(self.session.check(), 'pending')
        self.assertEqual(self.session.request_retry(self.confirm), 'observed')
        self.assertEqual(self.session.check(), 'idle')
        self.record.assert_called_once_with(ADD)
        self.confirm.assert_called_once_with(ADD)
        self.assertNotIn(OWN.name, repr(ADD) + repr(SAVED))

    def test_confirmation_for_opposite_operation_requires_readback(self):
        remove = replace(ADD, operation='remove')
        self.assertEqual(self.session.choose(remove, self.confirm), 'pending')
        self.read.return_value = replace(SAVED, present=False)
        self.assertEqual(self.session.check(), 'observed')
        self.record.assert_called_once_with(remove)

    def test_partial_wrong_account_title_or_destination_cannot_authorize_retry(self):
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.session.choose(ADD, self.confirm), 'pending')
        absent = replace(SAVED, present=False)
        for view in (None, replace(absent, complete=False), replace(absent, present=0),
                     replace(absent, generation=True), replace(absent, trakt_id=12),
                     replace(absent, destination=replace(OWN, trakt_id=8)),
                     replace(absent, destination=replace(OWN, owner='other')),
                     replace(absent, destination=replace(OWN, name='bad\nlabel')),
                     replace(absent, destination=WATCHLIST), replace(absent, generation=2),
                     replace(absent, destination=replace(OWN, writable=1))):
            self.read.return_value = view
            self.assertEqual(self.session.request_retry(self.confirm), 'pending')
        self.record.assert_called_once_with(ADD)
        self.confirm.assert_called_once_with(ADD)

    def test_wrong_media_kind_neither_confirms_nor_authorizes_retry_for_shared_trakt_id(self):
        show = replace(ADD, kind='show')
        self.record.return_value = LOST
        self.assertEqual(self.session.choose(show, self.confirm), 'pending')
        for present in (True, False):
            self.read.return_value = replace(SAVED, present=present)
            self.assertEqual(self.session.request_retry(self.confirm), 'pending')
        self.confirm.assert_called_once_with(show)
        self.record.assert_called_once_with(show)
        self.read.return_value = replace(SAVED, kind='show')
        self.assertEqual(self.session.check(), 'observed')

    def test_renamed_list_can_confirm_membership_without_retry(self):
        self.record.return_value = LOST
        self.assertEqual(self.session.choose(ADD, self.confirm), 'pending')
        self.read.return_value = replace(SAVED, destination=replace(OWN, name='Renamed'))
        self.assertEqual(self.session.check(), 'observed')
        self.record.assert_called_once_with(ADD)

    def test_in_memory_recovery_cannot_reuse_the_original_destination_as_proof(self):
        self.record.return_value = LOST
        self.assertEqual(self.session.choose(ADD, self.confirm), 'pending')
        self.read.side_effect = lambda change: replace(SAVED, destination=change.destination)
        self.assertEqual(self.session.check(), 'pending')
        self.read.side_effect = None
        self.assertEqual(self.session.check(), 'observed')
        self.record.assert_called_once_with(ADD)

    def test_manual_retry_prompts_with_fresh_list_name(self):
        renamed = replace(OWN, name='Renamed')
        self.record.side_effect = [LOST, OK]
        self.assertEqual(self.session.choose(ADD, self.confirm), 'pending')
        self.read.return_value = replace(SAVED, destination=renamed, present=False)
        self.assertEqual(self.session.request_retry(self.confirm), 'confirmed')
        self.confirm.assert_called_with(replace(ADD, destination=renamed))
        self.record.assert_called_with(replace(ADD, destination=renamed))

    def test_retry_rechecks_show_ownership_after_confirmation_before_removing(self):
        remove = replace(ADD, operation='remove', kind='show')
        self.record.side_effect = [LOST, REMOVED]
        self.assertEqual(self.session.choose(remove, self.confirm), 'pending')
        view = replace(SAVED, kind='show')
        for changed in (replace(view, destination=replace(OWN, owner='other', writable=False)),
                        replace(view, destination=replace(OWN, name='Renamed')),
                        replace(view, complete=False), replace(view, kind='movie'), TimeoutError()):
            self.read.side_effect = [view, changed]
            self.assertEqual(self.session.request_retry(self.confirm), 'blocked')
            self.record.assert_called_once_with(remove)
        self.read.side_effect = [view, view]
        self.assertEqual(self.session.request_retry(self.confirm), 'confirmed')
        self.assertEqual(self.record.call_count, 2)

    def test_watchlist_removal_requires_readback_and_fresh_confirmation_each_retry(self):
        remove = ListChange(1, WATCHLIST, 11, 'remove', 'movie')
        self.record.side_effect = [LOST, ActionResult('failed', 'rejected'), REMOVED]
        self.read.return_value = replace(SAVED, destination=WATCHLIST)
        self.assertEqual(self.session.choose(remove, self.confirm), 'pending')
        self.assertEqual(self.session.check(), 'unchanged')
        self.assertEqual(self.session.request_retry(lambda _: False), 'cancelled')
        self.record.assert_called_once_with(remove)
        self.assertEqual(self.session.request_retry(self.confirm), 'pending')
        self.assertEqual(self.session.request_retry(self.confirm), 'confirmed')
        # One check, one declined retry and two approved retries with
        # separate membership reads on either side of their dialogs.
        self.assertEqual(self.read.call_count, 6)
        self.assertEqual(self.confirm.call_count, 3)
        self.assertEqual(self.session.check(), 'idle')

    def test_account_replaced_during_recording_or_read_cannot_reconcile(self):
        def switch(_):
            self.account += 1
            return OK

        self.record.side_effect = switch
        self.assertEqual(self.session.choose(ADD, self.confirm), 'pending')
        self.assertEqual(self.session.check(), 'stale')
        self.read.assert_not_called()

        self.account = 3
        session = ListRecovery(lambda: self.account, lambda _: LOST, switch)
        self.assertEqual(session.choose(replace(ADD, generation=3), self.confirm), 'pending')
        self.assertEqual(session.request_retry(self.confirm), 'stale')

    def test_nested_commands_cannot_overlap_one_confirmation(self):
        nested = []
        def prompt(change):
            nested.append(self.session.choose(change, self.confirm))
            nested.append(self.session.check())
            return True
        self.assertEqual(self.session.choose(ADD, prompt), 'confirmed')
        self.assertEqual(nested, ['busy', 'busy'])
        self.record.assert_called_once_with(ADD)
