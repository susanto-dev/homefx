"""Bound season and episode menus on an explicitly opened show."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE, FILE, local
from tools.skin_episodes import EpisodeIndex, SeriesSnapshot, trakt_views
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote
from tools.skin_search_remote import SearchRemote
from tools.skin_source import SkinSource


class CompactEpisodeTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.show = Title('show', 8, 'Moon series')
        listing = Playlist(3, 'Favorites', 'viewer', True, (self.show,))
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(3)
        self.source = SkinSource(self.rows, lambda: False)
        self.index = EpisodeIndex(*self.scope, 8)
        self.series = Mock(side_effect=self.index)
        self.home = HomeRemote(self.rows)
        self.card = self.home.press('down')
        self.panel = self.home.press('select').panel

    def test_explicit_trakt_result_to_last_episode_and_recording_return(self):
        search = SearchRemote(self.rows)
        search.edit(403, 'Moon')
        local_card = search.flush()
        action = search.press('down')
        lookup = Mock(return_value=(Title('show', 9, 'Moonrise'), self.show))
        search.search_trakt(read=lookup, cancelled=lambda: False)
        result = search.press('right')
        panel = search.press('select').panel
        snapshot = SeriesSnapshot(*self.scope, NOW, [aired(s, e) for s in range(50, 0, -1)
                                                    for e in range(24, 0, -1)])
        menus = []

        def last(labels):
            menus.append(labels)
            return len(labels) - 1

        with patch.object(trakt_views, '_regular_progress', wraps=trakt_views._regular_progress) as scan:
            self.assertTrue(self.index.publish(snapshot))
            for compact, sizes, reads in ((False, [50, 24], 3), (True, [5, 10, 3, 4], 5)):
                self.series.reset_mock()
                menus.clear()
                self.assertTrue(search.choose_episode(panel, self.series, last, season_picker=last,
                                                      range_picker=last, compact=compact))
                self.assertEqual([len(menu) for menu in menus], sizes)
                self.assertEqual(menus[-1][-1], 'S50E24 · Unwatched')
                self.assertEqual(self.series.call_count, reads)
                self.assertEqual(self.source.recorded, ())
            self.assertEqual(menus[0][-1], 'Seasons 41–50')
            self.assertEqual(menus[2][-1], 'S50E21–S50E24')
            expected = dict(EPISODE, season=50, episode=24)
            reader = Mock(return_value=[local(expected)])
            self.assertEqual(search.request_sources(panel, self.source, requested=True, scope='local',
                                                    local=reader, picker=lambda *_: 0), 'accepted')
            reader.assert_called_once_with(expected)
            scan.assert_called_once()
        self.assertEqual(self.source.recorded, (FILE,))
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(search.take_focus(handle), result)
        self.assertEqual(search.press('back'), action)
        self.assertEqual(search.press('up'), local_card)
        lookup.assert_called_once_with('Moon', 403)

    def test_home_can_find_a_named_episode_and_decline_before_confirming_it(self):
        rows = [dict(aired(2, i), title=f'Part {i}', title_unknown=False) for i in range(1, 5001)]
        rows[-1]['title'] = 'Last Light'
        self.assertTrue(self.index.publish(SeriesSnapshot(*self.scope, NOW, rows)))
        ranges = Mock(side_effect=AssertionError)
        for answer in (-1, 0):
            choose = Mock(return_value=answer)
            self.series.reset_mock()
            self.assertEqual(self.home.choose_episode(self.panel, self.series, choose, range_picker=ranges,
                                                      compact=True, title_query='last light'), answer == 0)
            choose.assert_called_once_with(('S2E5000 · Unwatched · Last Light',))
            self.assertEqual(self.series.call_count, 1 if answer == -1 else 2)
            self.assertEqual(self.source.recorded, ())
        ranges.assert_not_called()
        self.assertEqual(self.home.refresh_details(self.panel).episode, 'S2E5000')
        self.assertEqual(self.home.press('back'), self.card)

    def test_maximum_season_navigation_is_bounded_and_preserves_watch_state(self):
        snapshot = SeriesSnapshot(*self.scope, NOW, [aired(i, 2, True) for i in range(999, 0, -1)])
        self.assertTrue(self.index.publish(snapshot))
        choices = Mock(side_effect=[9, 9, 8, 0])
        self.assertTrue(self.home.choose_episode(self.panel, self.series, choices, season_picker=choices,
                                                 range_picker=choices, compact=True))
        menus = [call.args[0] for call in choices.call_args_list]
        self.assertEqual([len(menu) for menu in menus], [10, 10, 9, 1])
        self.assertEqual([menu[-1] for menu in menus],
                         ['Seasons 901–999', 'Seasons 991–999', 'Season 999', 'S999E2 · Watched'])
        self.assertEqual(self.home.refresh_details(self.panel).episode, 'S999E2')
        self.assertEqual(self.source.recorded, ())

    def test_five_thousand_episodes_need_no_additional_reads_to_shrink_the_last_menu(self):
        snapshot = SeriesSnapshot(*self.scope, NOW, [aired(2, e) for e in range(5000, 0, -1)])
        self.assertTrue(self.index.publish(snapshot))
        for compact, sizes in ((False, [2, 10, 10, 25]), (True, [5, 10, 10, 10])):
            remote = HomeRemote(self.rows)
            remote.press('down')
            panel = remote.press('select').panel
            self.series.reset_mock()
            last = Mock(side_effect=lambda labels: len(labels) - 1)
            self.assertTrue(remote.choose_episode(panel, self.series, last, range_picker=last, compact=compact))
            self.assertEqual(self.series.call_count, 5)
            self.assertEqual([len(call.args[0]) for call in last.call_args_list], sizes)
            self.assertEqual(remote.refresh_details(panel).episode, 'S2E5000')

    def test_last_single_season_skips_duplicate_prompt_but_episode_still_requires_choice(self):
        snapshot = SeriesSnapshot(*self.scope, NOW, [aired(s, 4) for s in range(2, 23, 2)])
        season = Mock()
        ranges = Mock(return_value=1)
        episode = Mock(return_value=-1)
        read = Mock(return_value=snapshot)
        self.assertFalse(self.home.choose_episode(self.panel, read, episode, season_picker=season,
                                                  range_picker=ranges, compact=True))
        ranges.assert_called_once_with(('Seasons 2–20', 'Season 22'))
        season.assert_not_called()
        episode.assert_called_once_with(('S22E4 · Unwatched',))
        self.assertEqual(read.call_count, 2)
        self.assertEqual(self.home.press('back'), self.card)

    def test_correction_or_cancel_during_season_range_blocks_all_later_prompts(self):
        snapshot = SeriesSnapshot(*self.scope, NOW, [aired(s, 1) for s in range(1, 103)])
        for change in ('withdraw', 'renumber', 'rollback', 'cancel', 'invalid'):
            with self.subTest(change=change):
                self.assertTrue(self.index.publish(snapshot))
                self.series.reset_mock()
                season = Mock(return_value=0)
                episode = Mock(return_value=0)

                def pick(_):
                    if change == 'withdraw':
                        self.index.withdraw()
                    elif change == 'renumber':
                        self.index.publish(replace(snapshot, series=snapshot.series[1:]))
                    elif change == 'rollback':
                        self.index.publish(replace(snapshot, as_of=NOW - timedelta(seconds=1)))
                    elif change == 'cancel':
                        return -1
                    elif change == 'invalid':
                        return True
                    return 0

                ranges = Mock(side_effect=pick)
                self.assertFalse(self.home.choose_episode(self.panel, self.series, episode, season_picker=season,
                                                          range_picker=ranges, compact=True))
                self.assertEqual(self.series.call_count, 1 if change in ('cancel', 'invalid') else 2)
                ranges.assert_called_once()
                season.assert_not_called()
                episode.assert_not_called()

    def test_compact_mode_cannot_fall_back_to_an_unbounded_dialog(self):
        prompt = Mock()
        for flag, ranges in ((True, None), (1, prompt), ('yes', prompt)):
            self.assertFalse(self.home.choose_episode(self.panel, self.series, prompt, season_picker=prompt,
                                                      range_picker=ranges, compact=flag))
        self.series.assert_not_called()
        prompt.assert_not_called()
