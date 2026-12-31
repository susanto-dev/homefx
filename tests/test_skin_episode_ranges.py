"""Bounded story-order navigation on fabricated Home and Search shows."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE, local
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote
from tools.skin_search_remote import SearchRemote
from tools.skin_source import SkinSource
from tools.skin_unified_search import local_search


class EpisodeRangeTests(TestCase):
    def setUp(self):
        scope = ('viewer', 4)
        listing = Playlist(3, 'Private', 'viewer', True, (Title('show', 8, 'Moon'),))
        self.catalogue = PlaylistCatalogue(*scope, [listing], lambda: scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(3)
        self.show = local_search(self.rows, 401, 'Moon').select(self.rows, 'show', 8)
        self.view = SeriesSnapshot(*scope, NOW, [aired(2, i, i == 52) for i in range(52, 0, -2)])
        self.read = Mock(return_value=self.view)
        self.ranges = Mock(return_value=1)
        self.episode = Mock(return_value=0)

    def choose(self):
        return choose_episode(self.rows, self.show, self.read, self.episode, range_picker=self.ranges)

    def test_home_and_search_preserve_separate_season_episode_and_source_actions(self):
        self.view.series.append(aired(1, 1))
        home = HomeRemote(self.rows)
        home.press('down')
        search = SearchRemote(self.rows)
        search.edit(401, 'Moon')
        search.flush()
        for remote in (home, search):
            with self.subTest(remote=type(remote).__name__):
                panel = remote.press('select').panel
                season = Mock(return_value=1)
                source = SkinSource(self.rows, lambda: False)
                reader = Mock(side_effect=lambda identity: [local(identity)])
                self.ranges.reset_mock()
                self.episode.reset_mock()
                self.read.reset_mock()
                self.assertTrue(remote.choose_episode(panel, self.read, self.episode,
                                                      season_picker=season, range_picker=self.ranges))
                season.assert_called_once_with(('Season 1', 'Season 2'))
                self.ranges.assert_called_once_with(('S2E2–S2E50', 'S2E52'))
                self.episode.assert_called_once_with(('S2E52 · Watched',))
                self.assertEqual(self.read.call_count, 4)
                self.assertEqual(source.recorded, ())
                self.assertEqual(remote.request_sources(panel, source, requested=True, scope='local',
                                                        local=reader, picker=lambda *_: -1), 'cancelled')
                reader.assert_called_once_with(dict(EPISODE, episode=52))
                self.assertEqual(source.recorded, ())
                self.assertFalse(remote.choose_episode(panel, self.read, self.episode,
                                                       range_picker=lambda _: -1))
                self.assertEqual(remote.request_sources(panel, source, requested=True, scope='local',
                                                        local=reader, picker=lambda *_: 0), 'invalid')
                self.assertEqual(source.recorded, ())

    def test_maximum_snapshot_reaches_last_episode_with_three_bounded_ranges(self):
        self.view.series[:] = [aired(2, i) for i in range(5000, 0, -1)]
        self.ranges.side_effect = [1, 9, 9]
        self.episode.return_value = 24
        choice = self.choose()
        self.assertEqual(self.read.call_count, 5)
        self.assertEqual([len(call.args[0]) for call in self.ranges.call_args_list], [2, 10, 10])
        self.assertEqual(self.ranges.call_args_list[0].args[0], ('S2E1–S2E2500', 'S2E2501–S2E5000'))
        self.episode.assert_called_once_with(tuple(f'S2E{i} · Unwatched' for i in range(4976, 5001)))
        self.assertEqual(choice.identity(self.rows, self.show), dict(EPISODE, episode=5000))

    def test_legacy_and_short_filtered_lists_need_no_extra_read(self):
        choice = choose_episode(self.rows, self.show, self.read, self.episode)
        self.assertIsNotNone(choice)
        self.assertEqual(len(self.episode.call_args.args[0]), 26)
        self.assertEqual(self.read.call_count, 2)
        self.view.series[0].update(release_at=NOW + timedelta(days=1), release_status='upcoming')
        self.view.series.append(aired(0, 3))
        self.read.reset_mock()
        self.assertIsNotNone(self.choose())
        self.ranges.assert_not_called()
        self.assertEqual(len(self.episode.call_args.args[0]), 25)
        self.assertEqual(self.read.call_count, 2)

    def test_invalid_range_and_back_never_choose_even_a_single_episode(self):
        for answer in (-1, True, None, 2, 0.0, RuntimeError('private')):
            self.ranges.side_effect = [answer]
            self.assertIsNone(self.choose())
            self.episode.assert_not_called()
        self.ranges.side_effect = None
        self.episode.return_value = -1
        self.assertIsNone(self.choose())
        self.episode.assert_called_once_with(('S2E52 · Watched',))

    def test_intermediate_range_checks_order_access_and_stable_membership(self):
        self.view.series[:] = [aired(2, i) for i in range(1, 501)]
        for fresh in (replace(self.view, as_of=NOW - timedelta(seconds=1)),
                      replace(self.view, generation=5),
                      replace(self.view, series=self.view.series[1:]),
                      replace(self.view, series=[*self.view.series[:-1], dict(aired(2, 500), trakt_id=900)])):
            self.read.side_effect = [self.view, self.view, fresh]
            self.assertIsNone(self.choose())
            self.episode.assert_not_called()

        def withdraw(_):
            self.catalogue.revoke(3)
            return 1

        self.ranges.side_effect = withdraw
        self.read.side_effect = None
        self.read.reset_mock()
        self.assertIsNone(self.choose())
        self.read.assert_called_once_with()
        self.episode.assert_not_called()

    def test_rollback_after_explicit_choice_retires_target(self):
        choice = self.choose()
        self.read.return_value = replace(self.view, as_of=NOW - timedelta(seconds=1))
        self.assertIsNone(choice.identity(self.rows, self.show))
        self.read.return_value = self.view
        self.assertIsNone(choice.identity(self.rows, self.show))
