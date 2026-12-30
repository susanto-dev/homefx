"""Whole-show list actions on synthetic Video routes, isolated from playback."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call

from widget_fixtures import WidgetDirectoryFixture
from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import source
from tools.list_origin import ListOrigin, ShowOrigin
from tools.list_recovery import ListChange, ListRef, Membership, WATCHLIST
from tools.native_playback import PlaybackResult
from tools.native_session import RecordingSession
from tools.widget_history import WidgetHistory
from tools.widget_lists import WidgetLists
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget
from resources.lib.trakt_actions import ActionResult


OWN = ListRef(9, 'me', 'Saved', True)
ABSENT = Membership(4, OWN, 10, False, True, 'show')


class WidgetShowTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.ref = self.library.widget_sources()['items'][0]['ref']
        # A title and number collision must never turn one kind into another.
        self.items[1]['show'] = dict(self.items[0]['movie'])
        self.lists = Mock(return_value=[ListRef(1, 'creator', 'Liked', False), OWN])
        self.read = Mock(return_value=ABSENT)
        self.record = Mock(return_value=ActionResult('confirmed', 'added'))
        self.pick = Mock(return_value=1)
        self.confirm = Mock(return_value=True)
        self.open_selection()

    def open_selection(self, *, paged=False, kind=ShowOrigin, index=1):
        library = self.reopen()
        self.view = library.widget_list_page(self.ref, 1) if paged else library.widget_list(self.ref)
        self.origin = kind(self.ref, self.view, index)
        self.menu = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-a')
        self.target = WidgetTarget(self.menu, self.origin)
        self.actions = WidgetLists(self.folder, self.target, read_lists=self.lists,
                                   read_membership=self.read, record=self.record)
        self.calls.clear()

    def prompt(self, operation='add'):
        return self.actions.prompt(operation, pick=self.pick, confirm=self.confirm)

    def test_whole_show_add_requires_explicit_kind_and_independent_destination(self):
        self.assertEqual((self.target.kind, self.target.trakt_id), ('show', 10))
        self.assertEqual(self.prompt(), 'confirmed')
        self.pick.assert_called_once_with('Add show #10 to', ('Watchlist', 'Owned list #9 — Saved'))
        self.confirm.assert_called_once_with('Add show #10 to Owned list #9 — Saved?')
        change = ListChange(4, OWN, 10, 'add', 'show')
        key = replace(change, destination=ListRef(9, 'me', '', False))
        self.assertEqual(self.read.call_args_list, [call('synthetic-a', key)] * 2)
        self.record.assert_called_once_with('synthetic-a', change)
        self.assertEqual(self.calls, [])

    def test_paged_watchlist_removal_rejects_movie_membership(self):
        self.open_selection(paged=True)
        self.pick.return_value = 0
        present = replace(ABSENT, destination=WATCHLIST, present=True)
        self.read.return_value = replace(present, kind='movie')
        self.assertEqual(self.prompt('remove'), 'blocked')
        self.confirm.assert_not_called()
        self.record.assert_not_called()
        self.read.return_value = present
        self.record.return_value = ActionResult('confirmed', 'removed')
        self.assertEqual(self.prompt('remove'), 'confirmed')
        self.record.assert_called_once_with('synthetic-a', ListChange(4, WATCHLIST, 10, 'remove', 'show'))

    def test_restart_never_reconciles_or_retries_show_from_same_numbered_movie(self):
        self.record.side_effect = TimeoutError('private')
        self.assertEqual(self.prompt(), 'pending')
        self.read.reset_mock()
        self.confirm.reset_mock()
        self.open_selection(kind=ListOrigin, index=0)
        self.assertEqual(self.actions.check(), 'pending')
        self.assertEqual(self.actions.retry(self.confirm), 'pending')
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.items.reverse()
        self.open_selection(paged=True, index=0)
        self.assertEqual(self.actions.check(), 'unchanged')
        self.read.return_value = replace(ABSENT, present=True)
        self.assertEqual(self.actions.check(), 'observed')
        self.assertEqual(self.actions.check(), 'idle')
        self.record.assert_called_once()

    def test_restart_cannot_apply_movie_change_to_whole_show(self):
        self.open_selection(kind=ListOrigin, index=0)
        self.read.return_value = replace(ABSENT, kind='movie')
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(), 'pending')
        self.read.reset_mock()
        self.open_selection(paged=True)
        self.assertEqual(self.actions.check(), 'pending')
        self.assertEqual(self.actions.retry(self.fail), 'pending')
        self.read.assert_not_called()
        self.record.assert_called_once()

    def test_focus_tracks_show_ref_and_page_without_falling_back_to_movie(self):
        with self.assertRaises(ValueError):
            ShowOrigin(self.ref, self.view, 0)
        with self.assertRaises(ValueError):
            ListOrigin(self.ref, self.view, 1)
        self.items.reverse()
        self.assertEqual(self.origin.locate(self.ref, self.reopen().widget_list(self.ref)), 0)
        self.assertIsNone(self.origin.locate(self.ref, self.reopen().widget_list_page(self.ref, 1)))
        self.items.pop(0)
        self.assertIsNone(self.origin.locate(self.ref, self.reopen().widget_list(self.ref)))

    def test_withdrawn_selection_during_confirmation_blocks_show_recording(self):
        def remove(*_):
            self.reopen().select_lists([])
            return True

        self.confirm.side_effect = remove
        self.assertNotEqual(self.prompt(), 'confirmed')
        self.confirm.assert_called_once()
        self.record.assert_not_called()
        self.assertEqual(self.actions.check(), 'stale')

    def test_show_is_never_a_history_or_playback_target(self):
        with self.assertRaisesRegex(ValueError, 'invalid_history_target'):
            WidgetHistory(self.folder, self.target, sole_reporter=self.fail, read=self.fail, record=self.fail)
        self.assertEqual(self.menu.discover(self.origin, requested=True, local=self.read,
                         supplied=self.read, cloud=self.read, picker=self.pick), 'invalid')
        player = RecordingPlayer()
        session = RecordingSession(player, 4, lambda: False, lambda: 4)
        self.assertEqual(session.choose(MOVIE, [source()], self.pick, origin=self.origin),
                         PlaybackResult.INVALID_INPUT)
        self.assertEqual(player.items, [])
        self.assertEqual(self.menu.recorded, ())
        self.assertEqual(self.menu.media_recorded, ())
        self.pick.assert_not_called()
        self.read.assert_not_called()
        self.record.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])
