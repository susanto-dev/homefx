"""Find known titles among validated, aired synthetic episodes on Search."""
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_compact_episodes as compact
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE, FILE, local
from tools.skin_episodes import SeriesSnapshot, trakt_views
from tools.skin_playlists import Title
from tools.skin_search_remote import SearchRemote


class EpisodeFindTests(TestCase):
    def setUp(self):
        case = self.case = compact.CompactEpisodeTests()
        case.setUp()
        self.remote = SearchRemote(case.rows)
        self.remote.edit(403, 'Moon')
        self.card = self.remote.flush()
        self.action = self.remote.press('down')
        self.lookup = Mock(return_value=(Title('show', 9, 'Moonrise'), case.show))
        self.remote.search_trakt(read=self.lookup, cancelled=lambda: False)
        self.result = self.remote.press('right')
        self.panel = self.remote.press('select').panel
        self.picker = Mock(return_value=0)
        self.range = Mock(return_value=0)
        self.season = Mock(return_value=0)
        self.source = case.source
        self.local = Mock(side_effect=lambda title: [local(title)])

    def choose(self, query, **changes):
        args = dict(read=self.case.series, picker=self.picker, title_query=query,
                    season_picker=self.season, range_picker=self.range, compact=True)
        return self.remote.choose_episode(self.panel, **dict(args, **changes))

    def request(self, picker=lambda *_: 0):
        return self.remote.request_sources(self.panel, self.source, requested=True, scope='local',
                                           local=self.local, picker=picker)

    def test_named_finale_of_5000_needs_one_explicit_menu_then_independent_source_and_exact_return(self):
        rows = [dict(aired(2, i), title=f'Chapter {i}') for i in range(5000, 0, -1)]
        rows[0].update(title='Finale [Part $2]')
        menus = []

        def last(labels):
            menus.append(len(labels))
            return len(labels) - 1

        with patch.object(trakt_views, '_regular_progress', wraps=trakt_views._regular_progress) as scan:
            self.assertTrue(self.case.index.publish(SeriesSnapshot(*self.case.scope, NOW, rows)))
            self.assertTrue(self.choose(None, picker=last, range_picker=last))
            self.assertEqual((menus, self.case.series.call_count), ([5, 10, 10, 10], 5))
            self.case.series.reset_mock()
            rows[0].clear()  # Publication detached the names along with the options.
            self.assertTrue(self.choose('  FINALE '))
            self.picker.assert_called_once_with(('S2E5000 · Unwatched · Finale (Part ＄2)',))
            self.range.assert_not_called()
            self.season.assert_not_called()
            self.assertEqual(self.case.series.call_count, 2)
            self.assertEqual(self.source.recorded, ())
            self.assertEqual(self.request(), 'accepted')
            self.local.assert_called_once_with(dict(EPISODE, episode=5000))
            self.assertEqual(self.source.recorded, (FILE,))
            scan.assert_called_once()
        handle = self.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.remote.take_focus(handle), self.result)
        self.assertEqual(self.remote.press('back'), self.action)
        self.assertEqual(self.remote.press('up'), self.card)
        self.lookup.assert_called_once_with('Moon', 403)

    def test_matching_seasons_ranges_and_labels_use_real_numbers_and_watch_state(self):
        rows = [dict(aired(1, 3), title='Orbit'), dict(aired(3, 6), title='Launch')]
        rows.extend(dict(aired(3, i, True), title='Orbit') for i in range(33, 0, -2))
        self.season.return_value = self.range.return_value = 1
        self.assertTrue(self.choose('orbit', read=lambda: SeriesSnapshot(*self.case.scope, NOW, rows)))
        self.season.assert_called_once_with(('Season 1', 'Season 3'))
        self.range.assert_called_once_with(('S3E1–S3E19', 'S3E21–S3E33'))
        self.assertEqual(self.picker.call_args.args[0][0], 'S3E21 · Watched · Orbit')
        self.assertEqual(self.request(), 'accepted')
        self.local.assert_called_once_with(dict(EPISODE, season=3, episode=21))

    def test_miss_or_back_cannot_reuse_a_previous_episode(self):
        rows = [dict(aired(0, 1), title='Hidden'), dict(aired(1, 1), title='Hidden', title_unknown=True),
                dict(aired(1, 2), title='Hidden\n'), dict(aired(1, 3), title='Visible'), aired(1, 4),
                dict(aired(1, 5), title='Hidden', release_status='upcoming', aired_unwatched=False,
                     release_at=NOW + timedelta(days=1))]
        self.assertTrue(self.case.index.publish(SeriesSnapshot(*self.case.scope, NOW, rows)))
        self.assertTrue(self.choose('Visible'))
        self.picker.reset_mock()
        self.assertFalse(self.choose('Hidden'))
        self.picker.assert_not_called()
        self.assertNotEqual(self.request(), 'accepted')
        self.case.series.reset_mock()
        self.assertFalse(self.choose('Visible', picker=lambda _: None))
        self.case.series.assert_called_once()
        self.assertNotEqual(self.request(), 'accepted')
        self.local.assert_not_called()
        self.assertEqual(self.remote.press('back'), self.result)

    def test_invalid_query_needs_no_read_and_hidden_duplicate_blocks_even_a_unique_hit(self):
        for value in ('', ' ', 'x' * 129, True, 'x\n'):
            self.assertFalse(self.choose(value))
        self.case.series.assert_not_called()
        rows = [dict(aired(1, 1), title='Visible'), aired(1, 1)]
        self.assertFalse(self.choose('Visible', read=lambda: SeriesSnapshot(*self.case.scope, NOW, rows)))
        self.picker.assert_not_called()

    def test_renamed_match_during_picker_or_recording_choice_withdraws_permission(self):
        rows = [dict(aired(1, 1), title='Orbit A')]
        snapshot = SeriesSnapshot(*self.case.scope, NOW, rows)

        def rename(*_):
            rows[0]['title'] = 'Orbit B'
            return 0

        self.assertFalse(self.choose('Orbit', read=lambda: snapshot, picker=rename))
        rows[0]['title'] = 'Orbit A'
        self.assertTrue(self.case.index.publish(snapshot))
        self.assertTrue(self.choose('Orbit'))

        def change(*_):
            rename()
            self.assertTrue(self.case.index.publish(snapshot))
            return 0

        self.assertNotEqual(self.request(change), 'accepted')
        self.assertEqual(self.source.recorded, ())
