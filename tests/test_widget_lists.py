"""Offline saved Video movie changes and recovery without a skin dependency."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call

import test_trakt_episode_filter as episodes
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin, ShowOrigin
from tools.list_recovery import ListChange, ListRef, Membership, WATCHLIST
from tools.widget_lists import WidgetLists, check_owned_list, check_saved_list, check_watchlist
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget
from resources.lib.trakt_actions import ActionResult
from resources.lib.trakt_client import Response


OWN = ListRef(9, 'me', 'My $INFO[fixture]', True)
LIKED = ListRef(2, 'creator', 'Liked', False)
ABSENT = Membership(4, OWN, 10, False, True, 'movie')


class WidgetListTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.lists = Mock(return_value=[LIKED, OWN])
        self.read = Mock(return_value=ABSENT)
        self.record = Mock(return_value=ActionResult('confirmed', 'added'))
        self.pick = Mock(return_value=1)
        self.confirm = Mock(return_value=True)
        self.generation = 4
        self.actions = self.open_movie()

    def bind(self, target):
        return WidgetLists(self.folder, target, read_lists=self.lists, read_membership=self.read,
                           record=self.record)

    def open_movie(self, *, paged=False, index=0):
        library = self.reopen()
        result = library.widget_list_page(self.ref, 1) if paged else library.widget_list(self.ref)
        self.origin = ListOrigin(self.ref, result, index)
        self.source = WidgetSource(self.generation, lambda: self.abort, lambda: self.generation,
                                   account='synthetic-a')
        self.calls.clear()
        return self.bind(WidgetTarget(self.source, self.origin))

    def prompt(self, operation='add'):
        return self.actions.prompt(operation, pick=self.pick, confirm=self.confirm)

    def lose_removal(self):
        self.generation = self.store.snapshot().generation
        self.actions = self.open_movie(paged=True)
        [destination] = self.reopen().lists()
        self.lists.return_value = [destination]
        self.read.return_value = Membership(self.generation, destination, 10, True, True, 'movie')
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt('remove'), 'pending')
        self.calls.clear()

    def check_folder(self, ref=None):
        source = WidgetSource(self.generation, lambda: self.abort, lambda: self.generation,
                              account='synthetic-a')
        return check_saved_list(self.folder, source, ref or self.ref,
                                session=self.reopen()._session, preferences=self.preferences)

    def check_owned(self, list_id):
        source = WidgetSource(self.generation, lambda: self.abort, lambda: self.generation,
                              account='synthetic-a')
        return check_owned_list(self.folder, source, list_id, session=self.reopen()._session)

    def check_watchlist(self):
        source = WidgetSource(self.generation, lambda: self.abort, lambda: self.generation,
                              account='synthetic-a')
        return check_watchlist(self.folder, source, session=self.reopen()._session,
                               read_membership=self.read)

    def lose_watchlist_removal(self):
        self.generation = self.store.snapshot().generation
        self.actions = self.open_movie(paged=True)
        self.pick.return_value = 0
        self.read.return_value = Membership(self.generation, WATCHLIST, 10, True, True, 'movie')
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt('remove'), 'pending')
        self.preferences.save('synthetic-a', [])
        self.items.clear()
        self.calls.clear()
        self.read.reset_mock()

    def test_watchlist_removal_after_unpinning_needs_complete_movie_evidence(self):
        self.lose_watchlist_removal()
        absent = replace(self.read.return_value, present=False)
        self.assertEqual(self.check_owned(9), 'pending')
        self.read.assert_not_called()
        self.assertEqual(self.calls, [])
        self.read.side_effect = [TimeoutError(), replace(absent, complete=False),
                                 replace(absent, destination=OWN), self.read.return_value, absent]
        for expected in ('pending', 'pending', 'pending', 'unchanged', 'observed', 'idle'):
            self.assertEqual(self.check_watchlist(), expected)
        change = ListChange(self.generation, WATCHLIST, 10, 'remove', 'movie')
        self.assertEqual(self.read.call_args_list, [call('synthetic-a', change)] * 5)
        self.assertEqual(self.calls, ['/users/settings'] * 5)
        self.confirm.assert_called_once()
        self.record.assert_called_once()

    def test_watchlist_add_after_restart_requires_the_whole_show(self):
        self.generation = self.store.snapshot().generation
        origin = ShowOrigin(self.ref, self.reopen().widget_list(self.ref), 1)
        source = WidgetSource(self.generation, lambda: self.abort, lambda: self.generation,
                              account='synthetic-a')
        self.actions = self.bind(WidgetTarget(source, origin))
        self.pick.return_value = 0
        self.read.return_value = Membership(self.generation, WATCHLIST, 20, False, True, 'show')
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(), 'pending')
        self.items.clear()
        present = replace(self.read.return_value, present=True)
        self.read.side_effect = [replace(present, kind='movie'), replace(present, trakt_id=21), present]
        self.assertEqual(self.check_watchlist(), 'pending')
        self.assertEqual(self.check_watchlist(), 'pending')
        self.assertEqual(self.check_watchlist(), 'observed')
        self.record.assert_called_once()

    def test_watchlist_requires_the_same_account_through_readback(self):
        self.lose_watchlist_removal()
        self.intercept = lambda _: Response(200, body={'user': {'ids': {'uuid': 'synthetic-b'}}})
        self.assertEqual(self.check_watchlist(), 'pending')
        self.read.assert_not_called()
        self.intercept = lambda _: None

        def switch(*_):
            self.generation += 1
            return replace(self.read.return_value, present=False)

        self.read.side_effect = switch
        self.assertEqual(self.check_watchlist(), 'stale')
        self.generation = self.store.snapshot().generation
        self.read.side_effect = None
        self.read.return_value = replace(self.read.return_value, present=False)
        self.assertEqual(self.check_watchlist(), 'observed')
        self.record.assert_called_once()

    def test_lost_removal_from_an_unsaved_destination_with_no_remaining_tiles(self):
        self.generation = self.store.snapshot().generation
        self.actions = self.open_movie(paged=True)
        self.read.return_value = replace(ABSENT, generation=self.generation, present=True)
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt('remove'), 'pending')
        self.items.clear()
        saved = self.preferences.widget_snapshot('synthetic-a')

        def renamed(path):
            if path.startswith('/users/me/lists?'):
                return Response(200, body=[dict(ids=dict(trakt=1), name='Source'),
                                           dict(ids=dict(trakt=9), name='Renamed destination')])

        self.intercept = renamed
        self.read.reset_mock()
        self.assertEqual(self.check_watchlist(), 'pending')
        self.read.assert_not_called()
        self.assertEqual(self.check_folder(), 'pending')
        self.assertEqual(self.check_owned(1), 'pending')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.check_owned(9), 'observed')
        self.assertEqual(len(self.calls), 4)
        self.assertTrue(self.calls[-1].startswith('/users/me/lists/9/items?'))
        self.assertEqual(self.check_owned(9), 'idle')
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.preferences.widget_snapshot('synthetic-a'), saved)
        self.confirm.assert_called_once()
        self.record.assert_called_once()

    def test_check_show_add_after_unpinning_requires_ownership_and_matching_kind(self):
        self.generation = self.store.snapshot().generation
        self.items[1]['show']['ids']['trakt'] = 10
        origin = ShowOrigin(self.ref, self.reopen().widget_list(self.ref), 1)
        source = WidgetSource(self.generation, lambda: self.abort, lambda: self.generation,
                              account='synthetic-a')
        self.actions = self.bind(WidgetTarget(source, origin))
        self.read.return_value = replace(ABSENT, generation=self.generation, kind='show')
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(), 'pending')
        self.preferences.save('synthetic-a', [])
        self.calls.clear()
        movie, show = self.items
        owned, members = [], [movie]

        def destination(path):
            if path.startswith('/users/me/lists?'):
                return Response(200, body=owned)
            if path.startswith('/users/likes/lists?'):
                return Response(200, body=[dict(list=dict(ids=dict(trakt=9), name='Liked',
                                                          user=dict(ids=dict(slug='creator'))))])
            if '/items?' in path:
                return Response(200, body=members)

        self.intercept = destination
        self.assertEqual(self.check_owned(9), 'pending')
        self.assertFalse(any('/items?' in path for path in self.calls))
        owned.append(dict(ids=dict(trakt=9), name='Owned'))
        self.assertEqual(self.check_owned(9), 'unchanged')
        members.append(show)
        self.assertEqual(self.check_owned(9), 'observed')
        self.assertEqual(self.preferences.widget_snapshot('synthetic-a')[1], [])
        self.record.assert_called_once()

    def test_folder_can_reconcile_removal_when_no_tile_survives_restart(self):
        self.items.pop()  # Removing the only movie leaves no selectable title.
        self.lose_removal()
        self.items.clear()
        self.assertEqual(self.check_folder(), 'observed')
        self.assertEqual(len(self.calls), 4)
        self.calls.clear()
        self.assertEqual(self.check_folder(), 'idle')
        self.assertEqual(self.calls, [])
        self.confirm.assert_called_once()
        self.record.assert_called_once()

    def test_readback_exhausts_pages_and_distinguishes_a_show_with_the_movie_id(self):
        self.lose_removal()
        movie, show = self.items
        show['show']['ids']['trakt'] = 10
        last = Response(503)

        def pages(path):
            if '/items?' in path:
                if 'page=1&' in path:
                    return Response(200, {'X-Pagination-Page-Count': '2'}, [show])
                return last

        self.intercept = pages
        self.assertEqual(self.check_folder(), 'pending')
        last = Response(200, {'X-Pagination-Page-Count': '2'}, [movie])
        self.assertEqual(self.check_folder(), 'unchanged')
        last = Response(200, {'X-Pagination-Page-Count': '2'}, [show])
        self.assertEqual(self.check_folder(), 'pending')  # Duplicate show invalidates the read.
        last = Response(200, {'X-Pagination-Page-Count': '2'},
                        [dict(type='movie', movie=dict(ids=dict(trakt=11), title='Other'))])
        self.assertEqual(self.check_folder(), 'observed')
        self.assertEqual(len(self.calls), 4 * 5)
        self.record.assert_called_once()

    def test_folder_readback_needs_the_saved_destination_and_current_ownership(self):
        self.lose_removal()
        self.items.clear()
        self.assertEqual(self.check_folder('0' * 64), 'pending')
        self.assertEqual(self.calls, [])
        self.intercept = lambda _: Response(200, body={'user': {'ids': {'uuid': 'synthetic-b'}}})
        self.assertEqual(self.check_folder(), 'pending')
        self.assertEqual(self.calls, ['/users/settings'])

        def liked_only(path):
            if path.startswith('/users/me/lists?'):
                return Response(200, body=[])
            if path.startswith('/users/likes/lists?'):
                return Response(200, body=[dict(list=dict(ids=dict(trakt=1), name='Other',
                                                          user=dict(ids=dict(slug='owner'))))])

        self.intercept = liked_only
        self.assertEqual(self.check_folder(), 'pending')
        self.assertEqual(len(self.calls), 4)
        self.assertFalse(any('/items?' in path for path in self.calls))
        self.intercept = lambda _: None
        self.assertEqual(self.check_folder(), 'observed')
        self.record.assert_called_once()

    def test_deselection_during_readback_preserves_the_journal_until_reselected(self):
        self.lose_removal()
        self.items.clear()

        def withdraw(path):
            if '/items?' in path:
                self.preferences.save('synthetic-a', [])

        self.intercept = withdraw
        self.assertEqual(self.check_folder(), 'stale')
        self.calls.clear()
        self.assertEqual(self.check_folder(), 'pending')
        self.assertEqual(self.calls, [])
        self.intercept = lambda _: None
        self.reopen().select_lists(['trakt-list:1'])
        self.assertEqual(self.check_folder(), 'observed')
        self.record.assert_called_once()

    def test_selected_list_never_grants_write_access_or_appears_as_an_implicit_destination(self):
        self.assertEqual(self.prompt(), 'confirmed')
        self.pick.assert_called_once_with('Add movie #10 to', ('Watchlist', 'Owned list #9 — My ＄INFO(fixture)'))
        self.confirm.assert_called_once_with('Add movie #10 to Owned list #9 — My ＄INFO(fixture)?')
        self.lists.assert_called_once_with('synthetic-a', 4)
        change = ListChange(4, OWN, 10, 'add', 'movie')
        key = replace(change, destination=ListRef(9, 'me', '', False))
        self.assertEqual(self.read.call_args_list, [call('synthetic-a', key)] * 2)
        self.record.assert_called_once_with('synthetic-a', change)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.source.recorded, ())

    def test_watchlist_removal_from_directory_rechecks_membership_after_consent(self):
        self.actions = self.open_movie(paged=True)
        self.pick.return_value = 0
        present = replace(ABSENT, destination=WATCHLIST, present=True)
        self.read.side_effect = [present, replace(present, present=False), present, present]
        self.assertEqual(self.prompt('remove'), 'blocked')
        self.record.assert_not_called()
        self.record.return_value = ActionResult('confirmed', 'removed')
        self.assertEqual(self.prompt('remove'), 'confirmed')
        self.confirm.assert_called_with('Remove movie #10 from Watchlist?')
        self.record.assert_called_once_with('synthetic-a', ListChange(4, WATCHLIST, 10, 'remove', 'movie'))

    def test_lost_reply_survives_restart_and_reorder_without_replay_or_cross_title_read(self):
        self.record.side_effect = TimeoutError('private')
        self.assertEqual(self.prompt(), 'pending')
        checkpoint = (self.folder / 'simulated-list-change.json').read_text()
        self.assertNotRegex(checkpoint, 'synthetic|fixture|INFO|private|movie #|plugin://')
        self.read.reset_mock()
        self.confirm.reset_mock()
        self.items.insert(0, dict(type='movie', movie=dict(ids=dict(trakt=11), title='Other')))
        self.actions = self.open_movie()
        self.assertEqual(self.actions.check(), 'pending')
        self.assertEqual(self.actions.retry(self.confirm), 'pending')
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.actions = self.open_movie(paged=True, index=1)
        self.assertEqual(self.actions.check(), 'unchanged')
        self.assertEqual(self.prompt(), 'pending')
        self.read.return_value = replace(ABSENT, present=True)
        self.assertEqual(self.actions.check(), 'observed')
        self.assertEqual(self.actions.check(), 'idle')
        self.record.assert_called_once()

    def test_unusable_retry_field_keeps_ambiguous_add_pending_across_reopen(self):
        class MalformedDelay:
            def __eq__(self, other):
                raise ValueError('unusable delay')

        self.record.return_value = ActionResult('confirmed', 'added', MalformedDelay())
        self.assertEqual(self.prompt(), 'pending')
        self.actions = self.open_movie(paged=True)
        self.assertEqual(self.prompt(), 'pending')
        self.assertEqual(self.actions.check(), 'unchanged')
        self.read.return_value = replace(ABSENT, present=True)
        self.assertEqual(self.actions.check(), 'observed')
        self.assertEqual(self.actions.check(), 'idle')
        self.record.assert_called_once()
        self.confirm.assert_called_once()

    def test_failed_readback_after_account_change_requires_a_new_selection(self):
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(), 'pending')
        self.actions = self.open_movie()

        def switch_and_fail(*_):
            self.source._account = 'synthetic-b'
            raise TimeoutError()

        self.read.side_effect = switch_and_fail
        self.assertEqual(self.actions.check(), 'pending')
        self.source._account = 'synthetic-a'
        self.read.reset_mock(side_effect=True)
        self.confirm.reset_mock()
        self.record.side_effect = None
        self.assertEqual(self.actions.retry(self.confirm), 'stale')
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.record.assert_called_once()
        self.read.return_value = replace(ABSENT, present=True)
        self.assertEqual(self.open_movie().check(), 'observed')
        self.record.assert_called_once()

    def test_retry_is_explicit_and_requires_current_ownership_and_escaped_renamed_destination(self):
        self.record.side_effect = [TimeoutError(), ActionResult('confirmed', 'added')]
        self.assertEqual(self.prompt(), 'pending')
        self.actions = self.open_movie()
        self.read.return_value = replace(ABSENT, destination=replace(OWN, writable=False))
        self.confirm.reset_mock()
        self.assertEqual(self.actions.retry(self.confirm), 'pending')
        self.confirm.assert_not_called()
        renamed = replace(OWN, name='New $VAR[name]')
        self.read.return_value = replace(ABSENT, destination=renamed)
        self.confirm.return_value = False
        self.assertEqual(self.actions.retry(self.confirm), 'cancelled')
        self.assertIn('New ＄VAR(name)', self.confirm.call_args.args[0])
        self.record.assert_called_once()
        self.confirm.return_value = True
        self.assertEqual(self.actions.retry(self.confirm), 'confirmed')
        self.assertEqual(self.record.call_count, 2)
        self.record.assert_called_with('synthetic-a', ListChange(4, renamed, 10, 'add', 'movie'))

    def test_withdrawn_origin_during_confirmation_cannot_record(self):
        def withdraw(_):
            self.preferences.save('synthetic-a', [])
            return True

        self.confirm.side_effect = withdraw
        self.assertNotEqual(self.prompt(), 'confirmed')
        self.record.assert_not_called()
        self.assertEqual(self.actions.check(), 'stale')

    def test_reentrant_actions_and_lost_generation_during_recording_keep_checkpoint(self):
        nested = []

        def switch(*_):
            nested.extend([self.actions.check(), self.actions.retry(self.confirm), self.prompt()])
            self.generation += 1
            return ActionResult('confirmed', 'added')

        self.record.side_effect = switch
        self.assertEqual(self.prompt(), 'pending')
        self.assertEqual(nested, ['busy'] * 3)
        self.read.reset_mock()
        self.assertEqual(self.open_movie().check(), 'stale')
        self.read.assert_not_called()
        self.record.assert_called_once()

    def test_episode_selection_cannot_be_converted_to_a_whole_show_edit(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        scope = data.ref, data.item, 1, 'all'
        origin = EpisodeOrigin(scope, data.library.widget_episodes(*scope), 0)
        source = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-account')
        target = WidgetTarget(source, origin)
        with self.assertRaisesRegex(ValueError, 'invalid_list_target'):
            self.bind(target)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.lists.assert_not_called()
        self.record.assert_not_called()

    def test_account_swap_in_picker_stops_before_membership_even_with_same_generation(self):
        def switch(*_):
            self.source._account = 'synthetic-b'
            return 1

        self.pick.side_effect = switch
        self.assertNotEqual(self.prompt(), 'confirmed')
        self.source._account = 'synthetic-a'
        self.assertEqual(self.actions.check(), 'stale')
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.record.assert_not_called()

    def test_final_saved_view_generation_change_keeps_list_reservation_without_dispatch(self):
        guard = self.origin._guard
        entered = []

        def switch():
            guard()
            if entered and probe.call_count == entered[0]:
                self.generation += 1

        self.origin._guard = probe = Mock(side_effect=switch)
        self.record.side_effect = lambda *_: entered.append(probe.call_count) or ActionResult('confirmed', 'added')
        self.assertEqual(self.prompt(), 'confirmed')
        probe.reset_mock()
        self.record.reset_mock()
        self.assertEqual(self.prompt(), 'pending')
        self.record.assert_not_called()
        self.generation = 4
        self.assertEqual(self.actions.check(), 'stale')
        self.assertEqual(self.open_movie().check(), 'unchanged')
        self.record.assert_not_called()

    def test_last_generation_check_cannot_send_a_withdrawn_list_change(self):
        self.check_withdrawal('_current', 4)

    def test_last_cancellation_check_cannot_share_a_withdrawn_title(self):
        self.check_withdrawal('_cancelled', False)

    def check_withdrawal(self, field, answer):
        calls = []
        entered = []

        def run(limit):
            calls.clear()

            def probe():
                calls.append(None)
                if len(calls) == limit:
                    self.preferences.save('synthetic-a', [])
                return answer

            setattr(self.source, field, probe)
            return self.prompt()

        self.record.side_effect = lambda *_: entered.append(len(calls)) or ActionResult('confirmed', 'added')
        self.assertEqual(run(None), 'confirmed')
        self.record.reset_mock()
        self.assertNotEqual(run(entered[0]), 'confirmed')
        self.record.assert_not_called()
        self.assertEqual(self.actions.check(), 'stale')
        # Reopening the right title can reconcile a reservation, never replay it.
        self.reopen().select_lists(['trakt-list:1'])
        reopened = self.open_movie(paged=True)
        self.assertEqual(reopened.check(), 'unchanged')
        self.assertEqual(reopened.prompt('add', pick=self.pick, confirm=self.confirm), 'pending')
        self.record.assert_not_called()
