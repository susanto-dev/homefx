"""Season navigation from a fabricated Search result to a recording player."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

from test_native_series import row
from test_skin_resume import NOW
from test_skin_source import EPISODE, FILE, local
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote
from tools.skin_search_details import request_sources, search_panel
from tools.skin_source import SkinSource
from tools.skin_unified_search import local_search


def aired(season, episode, watched=False):
    return row(dict(EPISODE, season=season, episode=episode), watched, season * 100 + episode)


class SeasonPickerTests(TestCase):
    def test_remote_home_and_search_can_share_season_navigation(self):
        self.rows.pin(3)
        remote = HomeRemote(self.rows)
        remote.press('down')
        panel = remote.press('select').panel
        self.assertTrue(remote.choose_episode(panel, self.read, self.episode, season_picker=self.season))
        self.episode.assert_called_once_with(('S2E3 · Watched',))
        self.assertEqual(self.source.recorded, ())

    def setUp(self):
        self.scope = ('viewer', 4)
        listing = Playlist(3, 'Private', 'viewer', True, (Title('show', 8, 'Moon series'),))
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.page = local_search(self.rows, 401, 'Moon')
        self.show = self.page.select(self.rows, 'show', 8)
        self.view = SeriesSnapshot(*self.scope, NOW, [aired(2, 3, True), aired(1, 1)])
        self.read = Mock(return_value=self.view)
        self.season = Mock(return_value=1)
        self.episode = Mock(return_value=0)
        self.source = SkinSource(self.rows, lambda: False)
        self.local = Mock(side_effect=lambda identity: [local(identity)])

    def choose(self):
        return choose_episode(self.rows, self.show, self.read, self.episode, season_picker=self.season)

    def request(self, choice, picker, requested=True):
        return request_sources(self.source, self.show, episode=choice, requested=requested,
                               local=self.local, supplied=None, cloud=None, scope='local', picker=picker)

    def test_large_show_limits_second_dialog_to_one_season_in_story_order(self):
        self.view.series[:] = [aired(s, e) for s in range(50, 0, -1) for e in range(24, 0, -1)]
        self.season.return_value = 49
        self.episode.return_value = 23
        choice = self.choose()
        self.season.assert_called_once_with(tuple(f'Season {s}' for s in range(1, 51)))
        self.episode.assert_called_once_with(tuple(f'S50E{e} · Unwatched' for e in range(1, 25)))
        self.assertEqual(search_panel(self.rows, self.show, episode=choice).episode, 'S50E24')
        self.assertEqual(self.request(choice, None, requested=False), 'ignored')
        self.local.assert_not_called()
        self.assertEqual(self.request(choice, lambda *_: -1), 'cancelled')
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.request(choice, lambda *_: 0), 'accepted')
        self.local.assert_called_with(dict(EPISODE, season=50, episode=24))
        self.assertEqual(self.source.recorded, (FILE,))

    def test_skip_empty_seasons_and_still_require_explicit_replay(self):
        future = dict(aired(7, 1), release_at=NOW + timedelta(days=1),
                      release_status='upcoming', aired_unwatched=False)
        self.view.series[1:] = [aired(0, 1), future]
        self.episode.return_value = -1
        self.assertIsNone(self.choose())
        self.season.assert_not_called()
        self.episode.assert_called_once_with(('S2E3 · Watched',))
        self.assertEqual(self.read.call_count, 1)

    def test_cancel_invalid_answer_or_failure_ends_each_dialog_without_fallback(self):
        for answer in (-1, None, True, 2, 0.0, RuntimeError('private')):
            self.season.side_effect = [answer]
            self.read.reset_mock()
            self.assertIsNone(self.choose())
            self.read.assert_called_once_with()
            self.episode.assert_not_called()
            self.season.side_effect = [1]
            self.episode.side_effect = [answer]
            self.assertIsNone(self.choose())
            self.episode.assert_called_once_with(('S2E3 · Watched',))
            self.episode.reset_mock()

    def test_inserting_an_earlier_season_cannot_redirect_a_selection(self):
        self.view.series[1] = aired(3, 4)
        self.season.return_value = 0
        fresh = replace(self.view, series=[aired(1, 1), *self.view.series])
        self.read.side_effect = [self.view, fresh, fresh, fresh]
        choice = self.choose()
        self.episode.assert_called_once_with(('S2E3 · Watched',))
        self.assertEqual(choice.identity(self.rows, self.show), EPISODE)

    def test_changed_season_or_profile_never_opens_second_dialog(self):
        for fresh in (replace(self.view, generation=5), replace(self.view, as_of=NOW - timedelta(seconds=1)),
                      replace(self.view, series=[aired(2, 3)]),
                      replace(self.view, series=[dict(aired(2, 3, True), trakt_id=700)]),
                      replace(self.view, series=[aired(1, 1)])):
            self.read.side_effect = [self.view, fresh]
            self.assertIsNone(self.choose())
            self.episode.assert_not_called()

        def withdraw(_):
            self.catalogue.revoke(3)
            return 1

        self.season.side_effect = withdraw
        self.read.side_effect = None
        self.read.reset_mock()
        self.assertIsNone(self.choose())
        self.read.assert_called_once_with()
        self.episode.assert_not_called()

    def test_replaced_episode_during_episode_or_source_prompt_blocks_recording(self):
        def correct(*_):
            self.view.series[0]['trakt_id'] += 1
            return 0

        self.episode.side_effect = correct
        self.assertIsNone(self.choose())
        self.episode.side_effect = None
        choice = self.choose()
        self.assertIsNotNone(choice)
        self.assertNotEqual(self.request(choice, correct), 'accepted')
        self.assertEqual(self.source.recorded, ())

    def test_older_snapshot_after_choice_permanently_retires_target(self):
        choice = self.choose()
        self.assertIsNotNone(choice)
        self.read.return_value = replace(self.view, as_of=NOW - timedelta(seconds=1))
        self.assertIsNone(choice.identity(self.rows, self.show))
        self.read.return_value = self.view
        self.assertIsNone(choice.identity(self.rows, self.show))
