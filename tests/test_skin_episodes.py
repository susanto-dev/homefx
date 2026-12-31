"""Explicit show card to episode selection, with synthetic account and series state."""
from copy import copy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock

from test_native_next import NEXT
from test_native_playback import EPISODE
from test_native_series import row
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import home_window


class EpisodeChoiceTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        self.show = EPISODE['show_trakt_id']
        items = (Title('show', self.show, 'Private show'), Title('movie', self.show, 'Same ID'))
        self.catalogue = PlaylistCatalogue(*self.scope, [Playlist(7, 'Private', 'viewer', True, items)],
                                           lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(7)
        self.window = home_window(self.rows, 201)
        self.details = self.card('show')
        self.now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.earlier = row(EPISODE, True, 31)
        self.following = row(NEXT, False, 32)
        self.future = dict(self.following, episode=2, trakt_id=33, release_status='upcoming',
                           release_at=self.now + timedelta(days=1), aired_unwatched=False)
        self.view = SeriesSnapshot(*self.scope, self.now, [self.future, self.following, self.earlier])
        self.read = Mock(return_value=self.view)

    def card(self, kind):
        return open_details(self.rows, self.window, 7, kind, self.show)

    def choose(self, picker):
        return choose_episode(self.rows, self.details, self.read, picker)

    def test_requires_explicit_choice_of_aired_episode_in_story_order(self):
        picker = Mock(return_value=1)
        choice = self.choose(picker)
        picker.assert_called_once_with(('S2E3 · Watched', 'S3E1 · Unwatched'))
        self.assertEqual(self.read.call_count, 2)
        self.assertNotIn('Private', repr(choice))
        identity = choice.identity(self.rows, self.details)
        self.assertEqual(identity, NEXT)
        identity.clear()
        self.assertEqual(choice.identity(self.rows, self.details), NEXT)
        with self.assertRaises(TypeError):
            copy(choice)
        self.assertEqual(self.choose(lambda _: 0).identity(self.rows, self.details), EPISODE)

    def test_back_invalid_index_or_dialog_failure_never_select_an_episode(self):
        for answer in (-1, True, 0.0, 2, None, RuntimeError('private')):
            self.read.reset_mock()
            self.assertIsNone(self.choose(Mock(side_effect=[answer])))
            self.read.assert_called_once_with()

    def test_wrong_card_or_account_never_opens_the_picker(self):
        picker = Mock()
        self.assertIsNone(choose_episode(self.rows, self.card('movie'), self.read, picker))
        self.read.assert_not_called()
        for change in (dict(account='other'), dict(generation=2), dict(generation=True), dict(as_of=None)):
            self.read.return_value = replace(self.view, **change)
            self.assertIsNone(self.choose(picker))
        picker.assert_not_called()

    def test_mixed_show_ambiguity_invalid_status_or_future_only_cannot_prompt(self):
        picker = Mock()
        for change in (dict(show_id=999), dict(show_trakt_id=2), dict(trakt_id=31), dict(trakt_id=True),
                       dict(id='trakt:episode:31'), dict(season=2, episode=3), dict(watched=None),
                       dict(episode=True), dict(aired_unwatched=False), dict(release_at=self.future['release_at']),
                       dict(playable=True), dict(last_played=self.now + timedelta(seconds=1), progress=12)):
            self.read.return_value = replace(self.view, series=[self.earlier, dict(self.following, **change)])
            self.assertIsNone(self.choose(picker))
        for series in ([], [self.future], [dict(self.following, season=0)], [self.earlier] * 5001):
            self.read.return_value = replace(self.view, series=series)
            self.assertIsNone(self.choose(picker))
        picker.assert_not_called()

    def test_changed_episode_during_picker_cannot_substitute_another_identity(self):
        for change in (dict(trakt_id=37), dict(watched=True, aired_unwatched=False),
                       dict(episode=4), dict(release_status='upcoming', aired_unwatched=False,
                                             release_at=self.future['release_at'])):
            self.read.side_effect = [self.view, replace(self.view, series=[dict(self.following, **change)])]
            self.assertIsNone(self.choose(lambda _: 1))

    def test_lost_series_access_permanently_retires_the_selection(self):
        choice = self.choose(lambda _: 0)
        self.assertIsNone(choice.identity(self.rows, self.card('show')))
        self.read.side_effect = RuntimeError('private')
        self.assertIsNone(choice.identity(self.rows, self.details))
        self.read.side_effect = None
        self.assertIsNone(choice.identity(self.rows, self.details))

    def test_withdrawal_during_final_read_discards_choice(self):
        def withdraw():
            self.catalogue.revoke(7)
            return self.view

        self.read.side_effect = lambda: withdraw() if self.read.call_count == 2 else self.view
        self.assertIsNone(self.choose(lambda _: 0))

    def test_changed_profile_after_choice_never_reads_the_series_again(self):
        choice = self.choose(lambda _: 1)
        self.scope = ('other', 1)
        self.read.reset_mock()
        self.assertIsNone(choice.identity(self.rows, self.details))
        self.read.assert_not_called()


class RemotePrivacyTests(TestCase):
    def test_first_picker_cancel_after_profile_change_retires_private_panel(self):
        from tools.skin_remote import HomeRemote
        from tools.skin_search_remote import SearchRemote

        for controller in (HomeRemote, SearchRemote):
            with self.subTest(controller=controller):
                case = EpisodeChoiceTests()
                case.setUp()
                remote = controller(case.rows)
                if controller is HomeRemote:
                    remote.press('down')
                else:
                    remote.edit(403, 'Private show')
                    remote.flush()
                panel = remote.press('select').panel
                self.assertEqual(panel.title, 'Private show')

                def cancel(_):
                    case.scope = ('other', 2)
                    return -1

                self.assertFalse(remote.choose_episode(panel, case.read, cancel))
                case.read.assert_called_once()
                self.assertIsNone(remote.panel)
