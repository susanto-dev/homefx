"""Synthetic list mutations survive interruption without automatic replay."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import ANY, Mock, patch

from tools import private_checkpoint
from tools.list_restart import RestartRecovery
from tools.list_recovery import ListChange, ListRef, Membership, WATCHLIST
from resources.lib.trakt_actions import ActionResult


LIST = ListRef(42, 'me', 'Private synthetic name', True)
ADD = ListChange(3, LIST, 12, 'add', 'movie')
SAVED = Membership(3, LIST, 12, True, True, 'movie')


class RestartTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.profile = Path(folder.name)
        self.account = ('example_account', 3)
        self.read = Mock(return_value=SAVED)
        self.record = Mock(side_effect=TimeoutError())
        self.confirm = Mock(return_value=True)

    def start(self):
        return RestartRecovery(self.profile, lambda: self.account, self.record, self.read)

    def test_inconsistent_replies_cannot_release_a_saved_action_for_replay(self):
        self.record.side_effect = None
        for reply in (ActionResult('failed', 'added'), ActionResult('not_found', 'invalid_response'),
                      ActionResult('failed', 'rate_limit', True), ActionResult('failed', 'forbidden', 17)):
            with self.subTest(reply=reply):
                self.record.return_value = reply
                self.record.reset_mock()
                self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
                self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
                self.record.assert_called_once_with(ADD)
                self.assertEqual(self.start().check(), 'observed')

    def test_only_exact_success_releases_the_saved_choice(self):
        self.record.side_effect = None
        for operation, outcome, reason in (('add', 'confirmed', 'added'),
                                           ('add', 'already_present', 'already_in_list'),
                                           ('remove', 'confirmed', 'removed')):
            with self.subTest(operation=operation, outcome=outcome):
                change = replace(ADD, operation=operation)
                self.record.reset_mock()
                # A recorder placeholder can compare equal to None. It is
                # still an unexpected retry field, so require readback.
                self.record.return_value = ActionResult(outcome, reason, ANY)
                self.assertEqual(self.start().choose(change, self.confirm), 'pending')
                self.assertEqual(self.start().choose(change, self.confirm), 'pending')
                self.record.assert_called_once_with(change)
                self.read.return_value = replace(SAVED, present=operation == 'add')
                self.assertEqual(self.start().check(), 'observed')
                self.record.return_value = ActionResult(outcome, reason)
                self.assertEqual(self.start().choose(change, self.confirm), outcome)
                self.assertEqual(self.start().check(), 'idle')

    def test_definitive_rejections_release_only_the_new_reservation(self):
        self.record.side_effect = None
        for reply in (ActionResult('failed', 'rate_limit', 17), ActionResult('failed', 'forbidden'),
                      ActionResult('not_found', 'item_not_found')):
            with self.subTest(reply=reply):
                self.record.return_value = reply
                self.assertEqual(self.start().choose(ADD, self.confirm), reply.outcome)
                self.assertEqual(self.start().check(), 'idle')

    def test_process_interrupted_inside_recorder_requires_read_only_reconciliation(self):
        self.record.side_effect = SystemExit()
        with self.assertRaises(SystemExit):
            self.start().choose(ADD, self.confirm)
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        self.read.assert_not_called()
        self.assertEqual(self.start().check(), 'observed')
        self.assertEqual(self.start().check(), 'idle')
        self.record.assert_called_once_with(ADD)
        self.confirm.assert_called_once_with(ADD)

    def test_restart_preserves_unknown_outcomes_and_rechecks_renamed_list(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        renamed = replace(LIST, name='Now renamed')
        fresh = replace(SAVED, present=False, destination=renamed)
        self.read.side_effect = [TimeoutError(), replace(SAVED, complete=False),
                                 replace(SAVED, present=False), fresh, fresh]
        for result in ('pending', 'pending', 'unchanged'):
            self.assertEqual(self.start().check(), result)
        self.record.assert_called_once_with(ADD)
        self.record.side_effect = [ActionResult('confirmed', 'added')]
        self.assertEqual(self.start().request_retry(self.confirm), 'confirmed')
        self.confirm.assert_called_with(replace(ADD, destination=renamed))
        self.assertEqual(self.start().check(), 'idle')

    def test_echoed_checkpoint_destination_neither_confirms_nor_authorizes_retry(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        self.confirm.reset_mock()
        self.record.side_effect = [ActionResult('confirmed', 'added')]

        def echo(change):
            return replace(SAVED, destination=change.destination, present=present)

        self.read.side_effect = echo
        present = True
        self.assertEqual(self.start().check(), 'pending')
        present = False
        self.assertEqual(self.start().prompt_retry(self.confirm), 'pending')
        self.confirm.assert_not_called()
        self.record.assert_called_once_with(ADD)
        self.read.side_effect = None
        self.assertEqual(self.start().check(), 'observed')

    def test_post_consent_membership_must_supply_its_own_writable_list(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        absent = replace(SAVED, present=False)
        self.record.side_effect = [ActionResult('confirmed', 'added')]

        def echo_second(change):
            if self.read.call_count == 1:
                return absent
            return replace(absent, destination=change.destination)

        self.read.side_effect = echo_second
        self.assertEqual(self.start().request_retry(self.confirm), 'blocked')
        self.confirm.assert_called_with(ADD)
        self.record.assert_called_once_with(ADD)
        self.read.side_effect = None
        self.read.return_value = absent
        self.assertEqual(self.start().request_retry(self.confirm), 'confirmed')
        self.record.assert_called_with(ADD)
        self.assertEqual(self.start().check(), 'idle')

    def test_restarted_retry_never_replays_when_pending_add_lands_during_consent(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        self.read.return_value = replace(SAVED, present=False)

        def approve(_):
            self.read.return_value = SAVED
            return True

        self.assertEqual(self.start().request_retry(approve), 'blocked')
        self.record.assert_called_once_with(ADD)
        self.assertEqual(self.start().check(), 'observed')
        self.assertEqual(self.start().check(), 'idle')

    def test_watchlist_removal_needs_fresh_consent_after_restart(self):
        remove = ListChange(3, WATCHLIST, 12, 'remove', 'movie')
        self.assertEqual(self.start().choose(remove, self.confirm), 'pending')
        self.read.return_value = replace(SAVED, destination=WATCHLIST)
        self.assertEqual(self.start().request_retry(lambda _: False), 'cancelled')
        self.record.assert_called_once_with(remove)
        self.read.return_value = replace(self.read.return_value, present=False)
        self.assertEqual(self.start().check(), 'observed')

    def test_show_removal_survives_restart_and_reconfirms_the_renamed_owned_list(self):
        remove = replace(ADD, kind='show', operation='remove')
        self.assertEqual(self.start().choose(remove, self.confirm), 'pending')
        renamed = replace(LIST, name='Fresh title')
        self.read.return_value = replace(SAVED, present=False)
        self.assertEqual(self.start().check(), 'pending')
        self.assertEqual(self.read.call_args.args[0].kind, 'show')
        self.read.return_value = replace(SAVED, destination=renamed, kind='show')
        self.assertEqual(self.start().request_retry(lambda _: False), 'cancelled')
        self.record.assert_called_once_with(remove)
        self.record.side_effect = [ActionResult('confirmed', 'removed')]
        self.assertEqual(self.start().request_retry(self.confirm), 'confirmed')
        current = replace(remove, destination=renamed)
        self.confirm.assert_called_with(current)
        self.record.assert_called_with(current)
        self.assertEqual(self.start().check(), 'idle')

    def test_watchlist_show_add_cannot_be_recovered_from_a_movie_with_the_same_id(self):
        show = replace(ADD, kind='show', destination=WATCHLIST)
        self.assertEqual(self.start().choose(show, self.confirm), 'pending')
        self.read.return_value = replace(SAVED, destination=WATCHLIST, present=False)
        self.assertEqual(self.start().request_retry(self.confirm), 'pending')
        self.read.return_value = replace(SAVED, destination=WATCHLIST, kind='show')
        self.assertEqual(self.start().check(), 'observed')
        self.record.assert_called_once_with(show)
        self.confirm.assert_called_once_with(show)

    def test_corrupted_pending_fields_block_reads_retries_and_replacement(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        path = self.start()._path
        pending = json.loads(path.read_text())
        for index, value in ((3, 43), (4, 'show'), (5, 13), (6, 'remove'), (7, '')):
            with self.subTest(index=index):
                damaged = pending.copy()
                damaged[index] = value
                raw = json.dumps(damaged)
                path.write_text(raw)
                self.assertEqual(self.start().check(), 'unavailable')
                self.assertEqual(self.start().request_retry(self.confirm), 'unavailable')
                self.assertEqual(self.start().choose(ADD, self.confirm), 'unavailable')
                self.assertEqual(path.read_text(), raw)
        self.read.assert_not_called()
        self.record.assert_called_once_with(ADD)
        self.confirm.assert_called_once_with(ADD)

    def test_v2_show_reconciles_without_replay_or_inference_from_movie(self):
        self.assertEqual(self.start().choose(replace(ADD, kind='show'), self.confirm), 'pending')
        path = self.start()._path
        path.write_text(json.dumps(['v2', *json.loads(path.read_text())[1:-1]]))
        self.assertEqual(self.start().check(), 'pending')
        self.read.return_value = replace(SAVED, kind='show')
        self.assertEqual(self.start().check(), 'observed')
        self.record.assert_called_once_with(replace(ADD, kind='show'))

    def test_legacy_checkpoint_is_movie_only_and_malformed_new_kind_never_defaults(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        path = self.start()._path
        _, key, generation, destination, kind, title, action, _ = json.loads(path.read_text())
        self.assertEqual(kind, 'movie')
        for fields in ([], ['episode'], [True]):
            path.write_text(json.dumps(['v2', key, generation, destination, *fields, title, action]))
            self.assertEqual(self.start().request_retry(self.confirm), 'unavailable')
        self.read.assert_not_called()
        path.write_text(json.dumps(['v1', key, generation, destination, title, action]))
        self.read.return_value = replace(SAVED, kind='show')
        self.assertEqual(self.start().check(), 'pending')
        self.read.return_value = SAVED
        self.assertEqual(self.start().check(), 'observed')
        self.record.assert_called_once_with(ADD)

    def test_account_switch_and_generation_change_cannot_resume(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        for account in [('other', 3), ('example_account', 4), ('', 3)]:
            self.account = account
            self.assertEqual(self.start().request_retry(self.confirm), 'stale')
            self.assertEqual(self.start().choose(ADD, self.confirm), 'stale')
        self.record.assert_called_once_with(ADD)
        self.read.assert_not_called()

    def test_store_is_private_and_profile_bound(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        path = self.start()._path
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        for value in (LIST.name, self.account[0]):
            self.assertNotIn(value, path.read_text())
        with TemporaryDirectory() as profile:
            self.profile = Path(profile)
            self.start()._path.touch(mode=0o600)
            self.start()._path.write_bytes(path.read_bytes())
            self.assertEqual(self.start().check(), 'stale')
        self.read.assert_not_called()

    def test_delayed_first_opener_cannot_replace_a_lost_pending_journal(self):
        session = self.start()
        locked = private_checkpoint._locked

        def after_other_writer(path):
            # The original opener saw no lock. A second process finished
            # its transaction before the first acquired SQLite ownership.
            with patch.object(private_checkpoint, '_locked', locked), ThreadPoolExecutor(1) as pool:
                result = pool.submit(self.start().choose, ADD, self.confirm).result()
            self.assertEqual(result, 'pending')
            path.unlink()
            return locked(path)

        with patch.object(private_checkpoint, '_locked', after_other_writer):
            self.assertEqual(session.choose(ADD, self.confirm), 'unavailable')
        self.assertFalse(session._path.exists())
        self.assertEqual(self.start().check(), 'unavailable')
        self.confirm.assert_called_once_with(ADD)
        self.record.assert_called_once_with(ADD)

    def test_prior_journal_without_marker_still_requires_readback(self):
        session = self.start()
        self.assertEqual(session.choose(ADD, self.confirm), 'pending')
        marker = session._path.with_name(session._path.name + '.initialized')
        self.assertEqual(marker.stat().st_mode & 0o777, 0o600)
        self.assertEqual(marker.read_bytes(), b'')
        marker.unlink()  # Earlier fixtures used only the SQLite lock and journal.
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        self.assertEqual(self.start().check(), 'observed')
        self.record.assert_called_once_with(ADD)

    def test_missing_or_invalid_journal_blocks_new_changes(self):
        self.assertEqual(self.start().choose(ADD, self.confirm), 'pending')
        path = self.start()._path
        for corrupt in ('[]', 'null', 'x' * 513, '[1,'):
            path.write_text(corrupt)
            self.assertEqual(self.start().choose(ADD, self.confirm), 'unavailable')
        path.unlink()
        self.assertEqual(self.start().choose(ADD, self.confirm), 'unavailable')
        self.record.assert_called_once_with(ADD)

    def test_not_sent_when_checkpoint_fails_or_account_changes_during_save(self):
        self.assertEqual(self.start().check(), 'idle')
        session = self.start()
        with patch.object(session, '_save', side_effect=OSError()):
            self.assertEqual(session.choose(ADD, self.confirm), 'unavailable')

        def switch(row):
            self.start()._save(row)
            self.account = ('other', 3)

        with patch.object(session, '_save', side_effect=switch):
            self.assertEqual(session.choose(ADD, self.confirm), 'pending')
        self.record.assert_not_called()
        self.assertEqual(self.start().check(), 'stale')

    def test_dialog_reentry_refuses_another_session_before_sqlite(self):
        attempts = []

        def confirm(change):
            attempts.append(self.start().choose(change, self.confirm))
            return True

        with patch.object(private_checkpoint, '_locked', wraps=private_checkpoint._locked) as lock:
            self.assertEqual(self.start().choose(ADD, confirm), 'pending')
            self.assertEqual(lock.call_count, 1)
        self.assertEqual(attempts, ['unavailable'])
        self.confirm.assert_not_called()
        self.record.assert_called_once_with(ADD)
        self.assertEqual(self.start().check(), 'observed')

    def test_distinct_profiles_can_nest_and_keep_outer_journal_reserved(self):
        with TemporaryDirectory() as directory:
            second = RestartRecovery(directory, lambda: self.account, self.record, self.read)
            observations = []

            def inner(_):
                observations.append(self.start().check())
                return False

            def outer(change):
                observations.append(second.choose(change, inner))
                observations.append(self.start().check())
                return False

            self.assertEqual(self.start().choose(ADD, outer), 'cancelled')
            self.assertEqual(observations, ['unavailable', 'cancelled', 'unavailable'])
            self.assertEqual(self.start().check(), 'idle')
            self.assertEqual(second.check(), 'idle')
            self.record.assert_not_called()

    def test_other_thread_still_uses_the_database_lock(self):
        observations = []
        with ThreadPoolExecutor(max_workers=1) as pool:
            def confirm(_):
                observations.append(pool.submit(self.start().check).result(timeout=5))
                return False

            with patch.object(private_checkpoint, '_locked', wraps=private_checkpoint._locked) as lock:
                self.assertEqual(self.start().choose(ADD, confirm), 'cancelled')
                self.assertEqual(lock.call_count, 2)
        self.assertEqual(observations, ['unavailable'])
        self.assertEqual(self.start().check(), 'idle')
        self.record.assert_not_called()
